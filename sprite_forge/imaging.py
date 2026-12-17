"""
Processamento de imagem (Pillow + NumPy + SciPy).

  - Remocao de fundo: magenta/verde "magicos" dos rips de RO (removidos em
    toda a imagem) e fundo branco das imagens do Gemini (removido so' onde
    toca a borda, mais os vaos grandes entre bracos e pernas — assim o branco
    DO personagem, como olhos e tecidos, nao vira buraco).
  - Limpeza de fragmentos soltos longe do personagem (ruido, marcas).
  - Fatiamento de folhas em quadros.
  - Preparo das imagens que vao para o Gemini: referencia unica e "prancha de
    poses" (o personagem repetido em grade, com layout conhecido — o que
    torna o fatiamento do resultado exato).
  - Montagem de saida: folha em grade, GIF de previa.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

NEAREST = Image.Resampling.NEAREST
LANCZOS = Image.Resampling.LANCZOS

# Cores de fundo "magicas" dos rips de Ragnarok: nunca aparecem na arte, entao
# podem ser removidas na imagem inteira.
MAGIC_BG_COLORS = [(255, 0, 255), (255, 0, 128), (0, 255, 0)]
BG_TOLERANCE = 32      # distancia maxima por canal para "mesma cor do fundo"
TIGHT_TOLERANCE = 8    # para vaos internos: so' branco quase puro
ALPHA_REAL_MIN_FRACAO = 0.02

# Proporcoes de imagem que o gerador do Gemini respeita. A prancha de poses e'
# sempre montada numa delas, para o modelo nao cortar nem esticar o layout.
SUPPORTED_RATIOS: dict[str, float] = {
    "1:1": 1.0, "5:4": 5 / 4, "4:5": 4 / 5, "4:3": 4 / 3, "3:4": 3 / 4,
    "3:2": 3 / 2, "2:3": 2 / 3, "16:9": 16 / 9, "9:16": 9 / 16, "21:9": 21 / 9,
}


@dataclass
class Frame:
    """Um quadro extraido de uma folha de sprites."""

    image: Image.Image                 # RGBA, fundo transparente
    bbox: tuple[int, int, int, int]    # (esq, topo, dir, base) na folha original


def _rgba_array(img: Image.Image) -> np.ndarray:
    return np.array(img.convert("RGBA"))


def _from_array(arr: np.ndarray) -> Image.Image:
    return Image.fromarray(np.ascontiguousarray(arr, dtype=np.uint8))


# ---------------------------------------------------------------------------
# Remocao de fundo
# ---------------------------------------------------------------------------

def _corner_colors(rgba: np.ndarray, k: int = 4) -> list[tuple[int, int, int]]:
    """Mediana de um pequeno quadrado em cada canto (resiste a ruido de JPEG)."""
    h, w = rgba.shape[:2]
    k = max(1, min(k, h // 4 or 1, w // 4 or 1))
    cores = []
    for patch in (rgba[:k, :k], rgba[:k, -k:], rgba[-k:, :k], rgba[-k:, -k:]):
        px = patch.reshape(-1, 4)
        if np.median(px[:, 3]) > 0:
            cores.append(tuple(int(v) for v in np.median(px[:, :3], axis=0)))
    return cores


def _close(a, b, tol: int = BG_TOLERANCE) -> bool:
    return all(abs(int(a[i]) - int(b[i])) <= tol for i in range(3))


def detect_background_color(rgba: np.ndarray) -> tuple[int, int, int] | None:
    """Cor de fundo pelos cantos: cor magica, ou cor repetida em 3+ cantos."""
    cantos = _corner_colors(rgba)
    if not cantos:
        return None
    for magica in MAGIC_BG_COLORS:
        for c in cantos:
            if _close(c, magica):
                return c
    melhor, votos = None, 0
    for c in cantos:
        n = sum(_close(c, o) for o in cantos)
        if n > votos:
            melhor, votos = c, n
    return melhor if votos >= 3 else None


def _is_magic(color) -> bool:
    return any(_close(color, m) for m in MAGIC_BG_COLORS)


def _border_connected(mask: np.ndarray) -> np.ndarray:
    labels, n = ndimage.label(mask)
    if n == 0:
        return mask
    borda = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    ids = np.unique(borda[borda > 0])
    return np.isin(labels, ids)


def _components_at_least(mask: np.ndarray, min_area: int) -> np.ndarray:
    labels, n = ndimage.label(mask)
    if n == 0:
        return mask
    sizes = np.bincount(labels.ravel())
    grandes = np.flatnonzero(sizes >= min_area)
    grandes = grandes[grandes > 0]
    return np.isin(labels, grandes)


def remove_background(img: Image.Image, enclosed_holes: bool = True) -> Image.Image:
    """
    Devolve RGBA com o fundo transparente.

    - Imagem que ja usa transparencia de verdade: devolvida intacta.
    - Fundo magico (magenta/verde): removido na imagem toda.
    - Outro fundo solido (ex.: branco do Gemini): removido so' onde se conecta
      a borda; vaos internos so' saem se forem grandes e de cor quase pura
      (`enclosed_holes`). Antes, todo pixel branco sumia — inclusive o brilho
      dos olhos e roupas brancas do personagem.
    """
    rgba_img = img.convert("RGBA")
    a = np.array(rgba_img)
    if float((a[:, :, 3] < 250).mean()) >= ALPHA_REAL_MIN_FRACAO:
        return rgba_img

    bg = detect_background_color(a)
    if bg is None:
        return rgba_img

    diff = np.abs(a[:, :, :3].astype(np.int16) - np.array(bg, dtype=np.int16)).max(axis=2)
    loose = diff <= BG_TOLERANCE
    if _is_magic(bg):
        mask = loose
    else:
        mask = _border_connected(loose)
        if enclosed_holes:
            interno = (diff <= TIGHT_TOLERANCE) & ~mask
            # ~40x40 px numa imagem 1024x1024: vaos entre membros passam disso,
            # brilhos de olho e detalhes brancos pequenos nao.
            area_min = max(64, int(loose.size * 0.0015))
            mask |= _components_at_least(interno, area_min)
    a[mask, 3] = 0
    return _from_array(a)


def remove_stray_fragments(
    img: Image.Image,
    near_ratio: float = 0.06,
    major_ratio: float = 0.10,
    min_pixels: int = 4,
) -> Image.Image:
    """
    Apaga pedacos soltos LONGE do personagem (ruido, marcas, sujeira).

    "Principal" = componente com pelo menos `major_ratio` da area do maior.
    Um fragmento menor so' fica se estiver a ate' `near_ratio` (fracao do maior
    lado da imagem) de algum principal — particulas de magia, rastros e
    flechas perto do corpo sao preservadas.
    """
    a = _rgba_array(img)
    opaco = a[:, :, 3] > 16
    labels, n = ndimage.label(opaco, structure=np.ones((3, 3), bool))
    if n <= 1:
        return _from_array(a)

    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    maior = sizes.max()
    objs = ndimage.find_objects(labels)
    caixas = {
        i: (objs[i - 1][1].start, objs[i - 1][0].start, objs[i - 1][1].stop, objs[i - 1][0].stop)
        for i in range(1, n + 1)
        if objs[i - 1] is not None
    }
    principais = [i for i in caixas if sizes[i] >= maior * major_ratio]
    margem = max(2, int(max(a.shape[:2]) * near_ratio))

    def distancia(b1, b2) -> int:
        dx = max(0, b1[0] - b2[2], b2[0] - b1[2])
        dy = max(0, b1[1] - b2[3], b2[1] - b1[3])
        return max(dx, dy)

    descartar = [
        i
        for i, caixa in caixas.items()
        if i not in principais
        and (
            sizes[i] < min_pixels
            or all(distancia(caixa, caixas[p]) > margem for p in principais)
        )
    ]
    if descartar:
        a[np.isin(labels, descartar), 3] = 0
    return _from_array(a)


def clean_generated(img: Image.Image, enclosed_holes: bool = True) -> Image.Image:
    """Pipeline completo para uma imagem vinda do Gemini: fundo + fragmentos + recorte."""
    return crop_to_content(remove_stray_fragments(remove_background(img, enclosed_holes)))


# ---------------------------------------------------------------------------
# Fatiamento de folhas
# ---------------------------------------------------------------------------

def _split_ranges(profile: np.ndarray, min_size: int, min_gap: int) -> list[tuple[int, int]]:
    """
    Perfil 1D (pixels opacos por coluna ou linha) -> intervalos [ini, fim) com
    conteudo, ignorando vaos menores que `min_gap` e blocos menores que
    `min_size`.
    """
    ocupado = profile > 0
    ranges: list[tuple[int, int]] = []
    inicio, vao = None, 0
    for i, cheio in enumerate(ocupado):
        if cheio:
            if inicio is None:
                inicio = i
            vao = 0
        elif inicio is not None:
            vao += 1
            if vao >= min_gap:
                fim = i - vao + 1
                if fim - inicio >= min_size:
                    ranges.append((inicio, fim))
                inicio, vao = None, 0
    if inicio is not None:
        fim = len(ocupado)
        while fim > inicio and not ocupado[fim - 1]:
            fim -= 1
        if fim - inicio >= min_size:
            ranges.append((inicio, fim))
    return ranges


def slice_frames(sheet: Image.Image, min_size: int = 12, min_gap: int = 2, max_frames: int = 400) -> list[Frame]:
    """
    Fatia uma folha (ja sem fundo) em quadros: projeta o alpha nas colunas
    para achar faixas verticais; dentro de cada faixa, projeta nas linhas; o
    retangulo resultante e' refinado para o recorte exato do sprite.
    """
    rgba_img = sheet.convert("RGBA")
    alpha = (np.array(rgba_img)[:, :, 3] > 16).astype(np.uint32)
    frames: list[Frame] = []
    for x0, x1 in _split_ranges(alpha.sum(axis=0), min_size, min_gap):
        faixa = alpha[:, x0:x1]
        for y0, y1 in _split_ranges(faixa.sum(axis=1), min_size, min_gap):
            bloco = alpha[y0:y1, x0:x1]
            cols = np.flatnonzero(bloco.sum(axis=0))
            rows = np.flatnonzero(bloco.sum(axis=1))
            if cols.size == 0 or rows.size == 0:
                continue
            box = (x0 + int(cols[0]), y0 + int(rows[0]), x0 + int(cols[-1]) + 1, y0 + int(rows[-1]) + 1)
            frames.append(Frame(rgba_img.crop(box), box))
            if len(frames) >= max_frames:
                return frames
    return frames


# ---------------------------------------------------------------------------
# Imagens que vao para o Gemini
# ---------------------------------------------------------------------------

def crop_to_content(img: Image.Image) -> Image.Image:
    img = img.convert("RGBA")
    bbox = img.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox()
    return img.crop(bbox) if bbox else img


def _flatten(img: Image.Image, color=(255, 255, 255)) -> Image.Image:
    plano = Image.new("RGBA", img.size, color + (255,))
    plano.alpha_composite(img.convert("RGBA"))
    return plano.convert("RGB")


def _integer_upscale(img: Image.Image, target_long_side: int) -> Image.Image:
    escala = max(1, target_long_side // max(img.size))
    if escala > 1:
        img = img.resize((img.width * escala, img.height * escala), NEAREST)
    return img


MAX_GEMINI_SIDE = 2048


def _fit_for_gemini(img: Image.Image, target_long_side: int) -> Image.Image:
    """
    Sprite pequeno: amplia em escala inteira (NEAREST, pixel art nitida).
    Imagem grande (ex.: personagem ja gerado pelo Gemini): reduz para no
    maximo MAX_GEMINI_SIDE, mantendo o upload leve.
    """
    if max(img.size) > MAX_GEMINI_SIDE:
        f = MAX_GEMINI_SIDE / max(img.size)
        return img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))), LANCZOS)
    return _integer_upscale(img, target_long_side)


def prepare_reference(img: Image.Image, target_size: int = 1024, margin_ratio: float = 0.08) -> Image.Image:
    """
    Sprite -> referencia quadrada para o Gemini: centralizado com margem,
    ampliado em escala inteira com NEAREST (pixel art continua nitida) e sobre
    fundo branco solido (a transparencia e' recuperada depois).
    """
    img = crop_to_content(img)
    w, h = img.size
    lado = max(w, h)
    lado_canvas = lado + 2 * int(lado * margin_ratio)
    canvas = Image.new("RGBA", (lado_canvas, lado_canvas), (0, 0, 0, 0))
    canvas.paste(img, ((lado_canvas - w) // 2, (lado_canvas - h) // 2), img)
    return _flatten(_fit_for_gemini(canvas, target_size))


def choose_grid(n_frames: int, cell_ratio: float) -> tuple[int, int, str]:
    """
    Escolhe linhas x colunas para N quadros de modo que a prancha fique perto
    de uma proporcao suportada pelo Gemini (preferindo uma linha so').
    """
    melhor = None
    for rows in range(1, min(3, n_frames) + 1):
        cols = math.ceil(n_frames / rows)
        if (rows - 1) * cols >= n_frames:  # linha inteira vazia
            continue
        ratio = cols * cell_ratio / rows
        nome, alvo = min(SUPPORTED_RATIOS.items(), key=lambda kv: abs(math.log(ratio / kv[1])))
        custo = abs(math.log(ratio / alvo)) + 0.04 * (rows - 1) + 0.05 * (rows * cols - n_frames)
        if melhor is None or custo < melhor[0]:
            melhor = (custo, rows, cols, nome)
    _, rows, cols, nome = melhor
    return rows, cols, nome


def build_pose_board(
    character: Image.Image,
    n_frames: int,
    target_long_side: int = 1536,
) -> tuple[Image.Image, dict]:
    """
    Monta a "prancha de poses": o MESMO personagem repetido N vezes em grade,
    com os pes na mesma altura e folga para bracos, armas e saltos.

    Por que isto funciona melhor que pedir "gere uma tira com N quadros":
      - identidade, escala e alinhamento ja vem prontos na imagem; o Gemini
        so' precisa mudar a POSE de cada copia;
      - a proporcao da prancha e' uma das que o Gemini respeita, entao ele
        devolve o mesmo layout;
      - como o layout e' conhecido, o fatiamento do resultado e' exato.

    Devolve (imagem RGB, layout) — `layout["cells"]` tem as celulas em
    coordenadas normalizadas (0..1), na ordem de leitura.
    """
    if n_frames < 1:
        raise ValueError("n_frames precisa ser pelo menos 1.")
    char = crop_to_content(character)
    cw, ch = char.size
    cell_w = int(cw * 1.6) + 2
    cell_h = int(ch * 1.35) + 2
    rows, cols, nome_ratio = choose_grid(n_frames, cell_w / cell_h)
    ratio = SUPPORTED_RATIOS[nome_ratio]

    grid_w, grid_h = cols * cell_w, rows * cell_h
    if grid_w / grid_h < ratio:
        largura, altura = round(grid_h * ratio), grid_h
    else:
        largura, altura = grid_w, round(grid_w / ratio)
    off_x, off_y = (largura - grid_w) // 2, (altura - grid_h) // 2

    canvas = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    base = int(ch * 0.08)
    celulas = []
    for i in range(n_frames):
        r, c = divmod(i, cols)
        x, y = off_x + c * cell_w, off_y + r * cell_h
        canvas.paste(char, (x + (cell_w - cw) // 2, y + cell_h - ch - base), char)
        celulas.append([x / largura, y / altura, (x + cell_w) / largura, (y + cell_h) / altura])

    board = _flatten(_fit_for_gemini(canvas, target_long_side))
    layout = {"rows": rows, "cols": cols, "n_frames": n_frames, "aspect": nome_ratio, "cells": celulas}
    return board, layout


# ---------------------------------------------------------------------------
# Resultado do Gemini -> quadros
# ---------------------------------------------------------------------------

def common_crop(frames: list[Image.Image]) -> list[Image.Image]:
    """
    Recorta TODOS os quadros (do mesmo tamanho) pela uniao dos seus conteudos.
    Preserva o deslocamento relativo entre quadros — um salto continua no ar.
    """
    caixas = [f.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox() for f in frames]
    caixas = [c for c in caixas if c]
    if not caixas:
        return frames
    uniao = (min(c[0] for c in caixas), min(c[1] for c in caixas), max(c[2] for c in caixas), max(c[3] for c in caixas))
    return [f.crop(uniao) for f in frames]


def split_by_layout(img: Image.Image, layout: dict, enclosed_holes: bool = True) -> list[Image.Image]:
    """
    Fatia o resultado de uma prancha de poses usando o layout conhecido.
    Levanta ValueError se alguma celula vier vazia (o Gemini mudou o layout).
    """
    limpo = remove_background(img, enclosed_holes)
    w, h = limpo.size
    quadros = []
    for i, (x0, y0, x1, y1) in enumerate(layout["cells"]):
        caixa = (round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h))
        celula = remove_stray_fragments(limpo.crop(caixa))
        if celula.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox() is None:
            raise ValueError(f"A celula {i + 1} veio vazia — o layout da imagem mudou.")
        quadros.append(celula)
    # As celulas podem diferir 1 px por arredondamento: iguala antes do recorte comum.
    lw = max(q.width for q in quadros)
    lh = max(q.height for q in quadros)
    iguais = []
    for q in quadros:
        tela = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        tela.paste(q, (0, lh - q.height))
        iguais.append(tela)
    return common_crop(iguais)


def split_by_content(img: Image.Image, n_frames: int, enclosed_holes: bool = True) -> tuple[list[Image.Image], str]:
    """
    Fatia uma tira horizontal SEM layout conhecido.

    Detecta as colunas com conteudo; se vierem blocos demais (arma separada do
    corpo, por exemplo), junta os vizinhos mais proximos; se vierem de menos
    (quadros encostados), divide a largura em partes iguais. Devolve
    (quadros, metodo_usado).
    """
    if n_frames < 1:
        raise ValueError("n_frames precisa ser pelo menos 1.")
    limpo = remove_stray_fragments(remove_background(img, enclosed_holes))
    w, h = limpo.size
    alpha = (np.array(limpo)[:, :, 3] > 16).astype(np.uint32)
    ranges = _split_ranges(alpha.sum(axis=0), max(2, w // (n_frames * 12)), max(2, w // 200))
    while len(ranges) > n_frames:
        vaos = [ranges[i + 1][0] - ranges[i][1] for i in range(len(ranges) - 1)]
        i = int(np.argmin(vaos))
        ranges[i : i + 2] = [(ranges[i][0], ranges[i + 1][1])]

    if len(ranges) == n_frames:
        larg = max(x1 - x0 for x0, x1 in ranges)
        quadros = []
        for x0, x1 in ranges:
            tela = Image.new("RGBA", (larg, h), (0, 0, 0, 0))
            tela.paste(limpo.crop((x0, 0, x1, h)), ((larg - (x1 - x0)) // 2, 0))
            quadros.append(tela)
        return common_crop(quadros), "conteudo"

    passo = w / n_frames
    quadros = [limpo.crop((round(i * passo), 0, round((i + 1) * passo), h)) for i in range(n_frames)]
    larg = max(q.width for q in quadros)
    iguais = []
    for q in quadros:
        tela = Image.new("RGBA", (larg, h), (0, 0, 0, 0))
        tela.paste(q, (0, 0))
        iguais.append(tela)
    return common_crop(iguais), "colunas-iguais"


# ---------------------------------------------------------------------------
# Saida para motores de jogo
# ---------------------------------------------------------------------------

def _place(sprite: Image.Image, cell: tuple[int, int], anchor: str = "bottom") -> Image.Image:
    """
    Posiciona o sprite numa celula SEM redimensionar. (A versao antiga
    ampliava quadros menores para encher a celula: um agachamento ficava
    maior que o quadro em pe e o personagem "pulsava" na animacao.)
    """
    sprite = sprite.convert("RGBA")
    if sprite.width > cell[0] or sprite.height > cell[1]:
        escala = min(cell[0] / sprite.width, cell[1] / sprite.height)
        sprite = sprite.resize((max(1, int(sprite.width * escala)), max(1, int(sprite.height * escala))), LANCZOS)
    tela = Image.new("RGBA", cell, (0, 0, 0, 0))
    x = (cell[0] - sprite.width) // 2
    y = cell[1] - sprite.height if anchor == "bottom" else (cell[1] - sprite.height) // 2
    tela.paste(sprite, (x, y), sprite)
    return tela


def build_grid_sheet(sprites: list[Image.Image], columns: int = 0, padding: int = 0) -> tuple[Image.Image, tuple[int, int]]:
    """
    Folha em grade uniforme ("sprite sheet by cell size" no Unity, Godot,
    GameMaker). Devolve (folha, (largura_celula, altura_celula)).
    """
    if not sprites:
        raise ValueError("Nenhum sprite para montar a grade.")
    cell = (max(s.width for s in sprites), max(s.height for s in sprites))
    columns = max(1, min(columns or min(len(sprites), 8), len(sprites)))
    rows = math.ceil(len(sprites) / columns)
    sw, sh = cell[0] + padding, cell[1] + padding
    folha = Image.new("RGBA", (columns * sw - padding, rows * sh - padding), (0, 0, 0, 0))
    for i, s in enumerate(sprites):
        folha.alpha_composite(_place(s, cell), (i % columns * sw, i // columns * sh))
    return folha, cell


def build_gif(sprites: list[Image.Image], ms_per_frame: int = 140, background=(255, 255, 255)) -> bytes:
    """GIF de previa com todos os quadros na mesma celula, alinhados pelos pes."""
    if not sprites:
        raise ValueError("Nenhum quadro para montar o GIF.")
    cell = (max(s.width for s in sprites), max(s.height for s in sprites))
    quadros = [_flatten(_place(s, cell), background) for s in sprites]
    buf = io.BytesIO()
    quadros[0].save(
        buf, format="GIF", save_all=True, append_images=quadros[1:],
        duration=max(20, int(ms_per_frame)), loop=0, disposal=2,
    )
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Previas e mapa numerado
# ---------------------------------------------------------------------------

def _checkerboard(size: tuple[int, int], square: int = 8) -> Image.Image:
    w, h = size
    ys, xs = np.indices((h, w))
    xadrez = ((xs // square + ys // square) % 2).astype(bool)
    px = np.empty((h, w, 4), dtype=np.uint8)
    px[...] = (255, 255, 255, 255)
    px[xadrez] = (228, 228, 234, 255)
    return _from_array(px)


def annotate_frames(sheet: Image.Image, frames: list[Frame], max_labels: int = 300) -> Image.Image:
    """Folha com cada quadro contornado e numerado — o "mapa" para escolher um quadro."""
    base = sheet.convert("RGBA")
    escala = max(1, min(4, 900 // max(1, base.width)))
    if escala > 1:
        base = base.resize((base.width * escala, base.height * escala), NEAREST)
    fundo = _checkerboard(base.size, 8 * escala)
    fundo.alpha_composite(base)
    d = ImageDraw.Draw(fundo)
    fonte = ImageFont.load_default(size=11 * escala)
    for i, frame in enumerate(frames[:max_labels]):
        x0, y0, x1, y1 = (v * escala for v in frame.bbox)
        d.rectangle([x0, y0, x1 - 1, y1 - 1], outline=(255, 60, 60, 255), width=max(1, escala))
        rotulo = str(i)
        d.rectangle([x0, y0, x0 + (7 * len(rotulo) + 4) * escala, y0 + 13 * escala], fill=(255, 60, 60, 255))
        d.text((x0 + 2 * escala, y0 + escala), rotulo, fill=(255, 255, 255, 255), font=fonte)
    return fundo


def preview_png(img: Image.Image, max_side: int = 768) -> bytes:
    """PNG pequeno para a IA "ver" o resultado (transparencia sobre xadrez)."""
    img = img.convert("RGBA")
    if max(img.size) > max_side:
        f = max_side / max(img.size)
        metodo = NEAREST if f >= 0.5 else LANCZOS
        img = img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))), metodo)
    elif max(img.size) < 256:  # sprites minusculos: amplia para ficar legivel
        img = _integer_upscale(img, 256)
    fundo = _checkerboard(img.size)
    fundo.alpha_composite(img)
    buf = io.BytesIO()
    fundo.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Entrada e saida de arquivos
# ---------------------------------------------------------------------------

# Cada copia RGBA custa 4 bytes por pixel e o pipeline mantem varias vivas.
MAX_PIXELS_ENTRADA = 16_000_000


class ImagemInvalida(ValueError):
    """Arquivo nao e' uma imagem utilizavel."""


def load_image_safely(origem, max_pixels: int = MAX_PIXELS_ENTRADA) -> tuple[Image.Image, str]:
    """
    Abre uma imagem de forma defensiva. Rejeita nao-imagens com mensagem
    clara e reduz imagens gigantes. Devolve (imagem, aviso).
    """
    try:
        img = Image.open(origem)
        img.load()
    except Exception as exc:
        raise ImagemInvalida(
            "Nao consegui ler este arquivo como imagem (use PNG, JPG, GIF, BMP ou WEBP)."
        ) from exc
    aviso = ""
    pixels = img.width * img.height
    if pixels > max_pixels:
        f = (max_pixels / pixels) ** 0.5
        novo = (max(1, int(img.width * f)), max(1, int(img.height * f)))
        aviso = f"Imagem muito grande ({img.width}x{img.height}); reduzida para {novo[0]}x{novo[1]}."
        img = img.resize(novo, LANCZOS)
    return img, aviso


def save_png(img: Image.Image, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PNG")
    return path
