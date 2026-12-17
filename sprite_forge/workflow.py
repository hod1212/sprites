"""
Operacoes de alto nivel usadas pelo servidor MCP e pela linha de comando.

Cada funcao devolve um dicionario pronto para a IA (com caminhos absolutos,
proximos passos e, quando faz sentido, uma imagem de previa em bytes PNG).
"""

from __future__ import annotations

import json
import shutil
import time
import zipfile
from pathlib import Path

from PIL import Image

from . import gemini_web, imaging, prompts, ragnaplace, scraper
from .keywords import normalize, translate_query
from .jobs import (
    ForgeError, Job, capture_dir, find_downloaded_images, list_jobs, load_job, new_job,
    start_watch, stop_watch,
)

Result = tuple[dict, bytes | None]  # (dados, previa_png)

MIN_FRAMES, MAX_FRAMES = 1, 8
CAPTURA_MSG = (
    "Vigia de downloads ligado por 15 min: ao clicar em 'Baixar' no Gemini, a imagem e' "
    "capturada do arquivo temporario mesmo com a janela 'Salvar como' aberta. Depois de "
    "importar, avise o usuario que ele pode cancelar essa janela."
)

METODOS = {"prancha": "prancha", "board": "prancha", "strip": "prancha", "tira": "prancha",
           "quadros": "quadros", "frames": "quadros", "quadro a quadro": "quadros"}


# ---------------------------------------------------------------------------
# Busca e obtencao do sprite
# ---------------------------------------------------------------------------

def search_sprites(query: str, limit: int = 10, refresh_index: bool = False) -> dict:
    """
    Busca primeiro no catalogo do RagnaPlace (classes e monstros, sem rede) e
    depois no indice do Spriters Resource — este so' vai a rede se nao houver
    indice salvo e o RagnaPlace nao achar nada (ou com refresh_index=True).
    """
    limite = max(1, min(int(limit), 50))
    achados = scraper.search(query, ragnaplace.catalog_entries(), limit=limite)

    spriters, meta, aviso = [], {}, ""
    entries, meta = scraper.load_index()
    if refresh_index or (not entries and not achados):
        try:
            entries = scraper.build_index(force=refresh_index)
            _, meta = scraper.load_index()
        except scraper.SiteBlocked as exc:
            aviso = f"Spriters Resource indisponivel: {exc}"
    if entries:
        spriters = scraper.search(query, entries, limit=limite)

    resultados = [
        {"asset_id": e.asset_id, "nome": e.name, "secao": e.section, "fonte": "RagnaPlace", "pagina": e.url}
        for e in achados
    ] + [
        {"asset_id": e.asset_id, "nome": e.name, "secao": e.section, "fonte": "Spriters Resource", "pagina": e.url}
        for e in spriters
    ]
    dados = {
        "consulta": query,
        "termos_em_ingles": translate_query(query),
        "resultados": resultados[:limite],
        "indice_spriters": {"sprites": len(entries), "gerado_em": meta.get("built_at"), "origem": meta.get("source")},
        "proximo_passo": (
            "get_sprite(asset_id). Prefira os do RagnaPlace (rp:...): quadros separados, "
            "fundo transparente e sem verificacao humana."
            if resultados
            else "Nada encontrado: tente o nome em ingles, ou ache o ID em ragnaplace.com "
            "(URL /pt/ro/sprite/<id>) e use get_sprite('rp:<id>')."
        ),
    }
    if aviso:
        dados["aviso"] = aviso
    return dados


def _register_sprite(
    job: Job,
    img: Image.Image,
    aviso: str = "",
    caixas: list[tuple[int, int, int, int]] | None = None,
    movimentos: dict[str, list[int]] | None = None,
) -> Result:
    """Remove o fundo, fatia os quadros (ou usa `caixas` prontas) e grava sprite + mapa."""
    limpo = imaging.remove_background(img)
    imaging.save_png(limpo, job.path("sprite.png"))
    if caixas is None:
        frames = imaging.slice_frames(limpo)
    else:
        frames = [imaging.Frame(limpo.crop(c), tuple(c)) for c in caixas]
    mapa = imaging.annotate_frames(limpo, frames)
    imaging.save_png(mapa, job.path("frame_map.png"))
    job.meta["sprite"] = {
        "arquivo": "sprite.png",
        "tamanho": list(limpo.size),
        "quadros": [list(f.bbox) for f in frames],
    }
    if movimentos:
        job.meta["sprite"]["movimentos"] = movimentos
    job.save()
    dados = {
        "job_id": job.id,
        "nome": job.meta["name"],
        "sprite": str(job.path("sprite.png")),
        "mapa_dos_quadros": str(job.path("frame_map.png")),
        "tamanho": f"{limpo.width}x{limpo.height}",
        "quadros_detectados": len(frames),
        "proximo_passo": (
            "prepare_restyle(job_id, style, intensity) com a folha inteira, ou passe "
            "frame=<numero do mapa> para usar um quadro so' (mais fiel a pose)."
        ),
    }
    if movimentos:
        dados["quadros_por_movimento"] = {m: f"{q[0]}-{q[-1]}" for m, q in movimentos.items()}
    if aviso:
        dados["aviso"] = aviso
    return dados, imaging.preview_png(mapa, max_side=1024)


def get_sprite(asset_id: str, direction: str = "SW", motions: list[str] | None = None) -> Result:
    ref = ragnaplace.parse_key(asset_id)
    if ref is not None:
        return _get_ragnaplace(ref, direction, motions)
    entries = scraper.build_index()
    entry = scraper.find_entry(asset_id, entries)
    if entry is None:
        raise ForgeError(f"asset_id {asset_id!r} nao esta no indice. Use search_sprites() primeiro.")
    try:
        caminho = scraper.download_asset(entry)
    except scraper.SiteBlocked:
        passos = gemini_web.manual_sprite_steps(entry.url, entry.image_url_guess)
        raise ForgeError(
            f"O Spriters Resource barrou o download automatico de '{entry.name}'. "
            "Faca pelo navegador:\n" + "\n".join(f"{i}. {p}" for i, p in enumerate(passos, 1))
        ) from None
    img, aviso = imaging.load_image_safely(caminho)
    job = new_job(entry.name, {"tipo": "spriters-resource", "asset_id": entry.asset_id,
                               "secao": entry.section, "pagina": entry.url})
    shutil.copy2(caminho, job.path("original" + caminho.suffix))
    return _register_sprite(job, img, aviso)


def _get_ragnaplace(ref, direction: str, motions: list[str] | None) -> Result:
    try:
        folha, caixas, movimentos = ragnaplace.build_sheet(ref, direction, motions)
    except ValueError as exc:
        raise ForgeError(str(exc)) from None
    except ragnaplace.RenderError as exc:
        raise ForgeError(str(exc)) from None
    job = new_job(ref.name, {"tipo": "ragnaplace", "asset_id": ref.key, "direcao": direction.upper(),
                             "pagina": ref.page_url})
    dados, previa = _register_sprite(job, folha, caixas=caixas, movimentos=movimentos)
    dados["proximo_passo"] = (
        "prepare_restyle(job_id, style, intensity, frame=<n>) — use um quadro de 'parado' "
        "ou 'prontidao' para o personagem base (a folha inteira tambem funciona)."
    )
    return dados, previa


def import_sprite(path: str | None = None, name: str = "") -> Result:
    """Importa um sprite local; sem `path`, usa a imagem mais recente dos Downloads (ultimos 30 min)."""
    if path:
        arquivo = Path(path).expanduser()
        if not arquivo.is_file():
            raise ForgeError(f"Arquivo nao encontrado: {arquivo}")
    else:
        arquivo = find_downloaded_images(time.time() - 30 * 60, 1, espera_max=5)[0]
    try:
        img, aviso = imaging.load_image_safely(arquivo)
    except imaging.ImagemInvalida as exc:
        raise ForgeError(str(exc)) from None
    job = new_job(name or arquivo.stem, {"tipo": "arquivo", "caminho": str(arquivo)})
    shutil.copy2(arquivo, job.path("original" + arquivo.suffix.lower()))
    dados, previa = _register_sprite(job, img, aviso)
    dados["importado_de"] = str(arquivo)
    return dados, previa


# ---------------------------------------------------------------------------
# Preparacao para o Gemini
# ---------------------------------------------------------------------------

def _sprite_image(job: Job, frame: int | None) -> tuple[Image.Image, str]:
    info = job.meta.get("sprite")
    if not info:
        raise ForgeError("Este job nao tem sprite. Use get_sprite() ou import_sprite().")
    folha = Image.open(job.path(info["arquivo"])).convert("RGBA")
    if frame is None:
        return folha, "folha inteira"
    quadros = info.get("quadros") or []
    if not 0 <= int(frame) < len(quadros):
        raise ForgeError(f"frame deve estar entre 0 e {len(quadros) - 1} (veja o mapa dos quadros).")
    return folha.crop(tuple(quadros[int(frame)])), f"quadro {int(frame)}"


def _write_prompts(job: Job, nome: str, textos: list[str]) -> list[Path]:
    pasta = job.path("gemini")
    pasta.mkdir(exist_ok=True)
    arquivos = []
    for i, texto in enumerate(textos, 1):
        sufixo = f"_{i:02d}" if len(textos) > 1 else ""
        p = pasta / f"{nome}_prompt{sufixo}.txt"
        p.write_text(texto, encoding="utf-8")
        arquivos.append(p)
    return arquivos


def prepare_restyle(
    job_id: str,
    style: str = "Dark Fantasy",
    intensity: int = prompts.DEFAULT_INTENSITY,
    frame: int | None = None,
    custom_style: str = "",
    extra_instructions: str = "",
) -> dict:
    job = load_job(job_id)
    if not custom_style.strip() and prompts.resolve_style(style) is None:
        raise ForgeError(f"Estilo {style!r} desconhecido. Veja list_options() ou use custom_style.")
    base, origem = _sprite_image(job, frame)
    entrada = imaging.prepare_reference(base)
    arquivo = job.path("gemini", "restyle_input.png")
    imaging.save_png(entrada, arquivo)
    prompt = prompts.build_restyle_prompt(
        style, intensity, custom_style, extra_instructions, whole_sheet=frame is None
    )
    (prompt_file,) = _write_prompts(job, "restyle", [prompt])
    job.meta["pending"] = {
        "kind": "restyle",
        "prepared_at": time.time(),
        "n_images": 1,
        "params": {"style": prompts.resolve_style(style) or style, "intensity": int(intensity),
                   "frame": frame, "custom_style": custom_style, "extra": extra_instructions},
    }
    job.save()
    start_watch(job, job.meta["pending"]["prepared_at"])
    return {
        "job_id": job.id,
        "etapa": "reestilizar (Etapa 1)",
        "base": origem,
        "arquivo_para_anexar": str(arquivo),
        "prompt": prompt,
        "passos_no_gemini": gemini_web.steps_single(job.id, arquivo, prompt_file, nova_conversa=True),
        "captura_automatica": CAPTURA_MSG,
    }


def _character_for_animation(job_id: str | None, image_path: str | None, frame: int | None) -> tuple[Job, Image.Image, str]:
    if image_path:
        arquivo = Path(image_path).expanduser()
        if not arquivo.is_file():
            raise ForgeError(f"Arquivo nao encontrado: {arquivo}")
        img, _ = imaging.load_image_safely(arquivo)
        img = imaging.clean_generated(img)
        if job_id:
            job = load_job(job_id)
        else:
            job = new_job(arquivo.stem, {"tipo": "personagem-pronto", "caminho": str(arquivo)})
        imaging.save_png(img, job.path("character.png"))
        job.meta["character"] = "character.png"
        job.save()
        return job, img, f"arquivo {arquivo.name}"
    if not job_id:
        raise ForgeError("Informe job_id (de um personagem ja gerado) ou image_path.")
    job = load_job(job_id)
    if job.meta.get("character") and frame is None:
        return job, Image.open(job.path(job.meta["character"])).convert("RGBA"), "personagem da Etapa 1"
    if frame is not None:
        img, origem = _sprite_image(job, frame)
        return job, img, f"sprite original, {origem}"
    raise ForgeError(
        "Este job ainda nao tem personagem gerado. Faca a Etapa 1 (prepare_restyle + "
        "import_gemini_result), ou passe frame=<n> para animar um quadro do sprite original."
    )


def prepare_animation(
    job_id: str | None = None,
    action: str = "Parado (idle)",
    n_frames: int | None = None,
    method: str = "prancha",
    custom_action: str = "",
    extra_instructions: str = "",
    image_path: str | None = None,
    frame: int | None = None,
) -> dict:
    metodo = METODOS.get((method or "prancha").strip().lower())
    if metodo is None:
        raise ForgeError("method deve ser 'prancha' (recomendado) ou 'quadros'.")
    acao = prompts.resolve_action(action)
    if acao is None and custom_action.strip():
        acao = action  # so' rotulo: as poses vem de custom_action
    if acao is None:
        raise ForgeError(f"Acao {action!r} desconhecida. Veja list_options() ou use custom_action.")
    ideais = len(prompts.ACTIONS.get(acao, {}).get("poses", [])) or 4
    n = int(n_frames or ideais)
    if not MIN_FRAMES <= n <= MAX_FRAMES:
        raise ForgeError(f"n_frames deve estar entre {MIN_FRAMES} e {MAX_FRAMES}.")

    job, personagem, origem = _character_for_animation(job_id, image_path, frame)
    pasta = job.path("gemini")
    pasta.mkdir(exist_ok=True)
    pending = {
        "kind": "animation",
        "method": metodo,
        "prepared_at": time.time(),
        "params": {"action": acao, "custom_action": custom_action, "n_frames": n, "extra": extra_instructions},
    }

    if metodo == "prancha":
        board, layout = imaging.build_pose_board(personagem, n)
        arquivo = imaging.save_png(board, pasta / "animation_board.png")
        prompt = prompts.build_board_prompt(acao, layout, custom_action, extra_instructions)
        (prompt_file,) = _write_prompts(job, "animation", [prompt])
        pending.update(n_images=1, layout=layout)
        resposta = {
            "prompt": prompt,
            "layout": f"{layout['rows']} linha(s) x {layout['cols']} coluna(s), proporcao {layout['aspect']}",
            "passos_no_gemini": gemini_web.steps_single(job.id, arquivo, prompt_file, nova_conversa=False),
        }
    else:
        arquivo = imaging.save_png(imaging.prepare_reference(personagem), pasta / "animation_reference.png")
        textos = prompts.build_pose_prompts(acao, n, custom_action, extra_instructions)
        prompt_files = _write_prompts(job, "animation", textos)
        pending.update(n_images=n)
        resposta = {
            "prompts": textos,
            "passos_no_gemini": gemini_web.steps_multi(job.id, arquivo, prompt_files),
        }

    job.meta["pending"] = pending
    job.save()
    start_watch(job, pending["prepared_at"])
    return {
        "job_id": job.id,
        "etapa": "animar (Etapa 2)",
        "acao": custom_action.strip() or acao,
        "quadros": n,
        "metodo": metodo,
        "personagem": origem,
        "arquivo_para_anexar": str(arquivo),
        **resposta,
        "captura_automatica": CAPTURA_MSG,
    }


# ---------------------------------------------------------------------------
# Importacao do resultado do Gemini
# ---------------------------------------------------------------------------

def _resolve_result_files(job: Job, paths: list[str] | None, quantidade: int) -> list[Path]:
    if paths:
        arquivos = [Path(p).expanduser() for p in paths]
        faltando = [str(p) for p in arquivos if not p.is_file()]
        if faltando:
            raise ForgeError(f"Arquivo(s) nao encontrado(s): {', '.join(faltando)}")
        if len(arquivos) != quantidade:
            raise ForgeError(f"Esta etapa espera {quantidade} imagem(ns); recebi {len(arquivos)}.")
        return arquivos
    return find_downloaded_images(job.meta["pending"]["prepared_at"], quantidade, capturados=capture_dir(job))


def _archive_raw(job: Job, arquivos: list[Path], prefixo: str) -> list[Path]:
    pasta = job.path("raw")
    pasta.mkdir(exist_ok=True)
    copias = []
    for i, a in enumerate(arquivos, 1):
        ext = a.suffix.lower()
        if ext == ".img":  # copia do vigia: extensao pelo conteudo
            with Image.open(a) as im:
                ext = {"JPEG": ".jpg"}.get(im.format, f".{(im.format or 'png').lower()}")
        destino = pasta / f"{prefixo}_{int(time.time())}_{i:02d}{ext}"
        shutil.copy2(a, destino)
        copias.append(destino)
    return copias


def import_gemini_result(
    job_id: str,
    paths: list[str] | None = None,
    ms_per_frame: int = 140,
    columns: int = 0,
    keep_enclosed_white: bool = False,
) -> Result:
    """
    Importa a(s) imagem(ns) baixada(s) do Gemini para a etapa pendente do job.
    `keep_enclosed_white=True` preserva areas brancas fechadas (use se o
    personagem tiver roupas brancas que sumiram).
    """
    job = load_job(job_id)
    pending = job.meta.get("pending")
    if not pending:
        raise ForgeError("Nada aguardando o Gemini neste job. Use prepare_restyle() ou prepare_animation().")
    arquivos = _resolve_result_files(job, paths, int(pending.get("n_images", 1)))
    copias = _archive_raw(job, arquivos, pending["kind"])
    furos = not keep_enclosed_white
    imagens = []
    for c in copias:
        try:
            imagens.append(imaging.load_image_safely(c)[0])
        except imaging.ImagemInvalida as exc:
            raise ForgeError(f"{c.name}: {exc}") from None

    if pending["kind"] == "restyle":
        personagem = imaging.clean_generated(imagens[0], enclosed_holes=furos)
        imaging.save_png(personagem, job.path("character.png"))
        job.meta["character"] = "character.png"
        job.meta.setdefault("restyles", []).append({**pending["params"], "raw": copias[0].name})
        job.meta["pending"] = None
        job.save()
        stop_watch(job.id)
        return {
            "job_id": job.id,
            "personagem": str(job.path("character.png")),
            "tamanho": f"{personagem.width}x{personagem.height}",
            "importado_de": [str(a) for a in arquivos],
            "proximo_passo": "Confira a previa. Para animar: prepare_animation(job_id, action, n_frames).",
        }, imaging.preview_png(personagem)

    return _finish_animation(job, pending, imagens, arquivos, ms_per_frame, columns, furos)


def _finish_animation(job, pending, imagens, arquivos, ms_per_frame, columns, furos) -> Result:
    params = pending["params"]
    n = int(params["n_frames"])
    avisos = []
    if pending["method"] == "prancha":
        img = imagens[0]
        layout = pending["layout"]
        esperado = imaging.SUPPORTED_RATIOS.get(layout["aspect"], img.width / img.height)
        if abs(img.width / img.height - esperado) / esperado > 0.08:
            avisos.append(
                f"A imagem voltou com proporcao {img.width}x{img.height}, diferente da prancha "
                f"({layout['aspect']}); confira se os quadros sairam inteiros."
            )
        try:
            quadros = imaging.split_by_layout(img, layout, enclosed_holes=furos)
            fatiamento = "layout da prancha"
        except ValueError as exc:
            quadros, fatiamento = imaging.split_by_content(img, n, enclosed_holes=furos)
            avisos.append(f"{exc} Fatiei pelo conteudo ({fatiamento}).")
    else:
        quadros = [imaging.clean_generated(i, enclosed_holes=furos) for i in imagens]
        fatiamento = "uma imagem por quadro"

    titulo = params.get("custom_action") or params["action"]
    numero = len(job.meta.get("animations") or []) + 1
    pasta = job.path("animations", f"{numero:02d}_{normalize(titulo).replace(' ', '-')[:30] or 'acao'}")
    (pasta / "frames").mkdir(parents=True, exist_ok=True)
    for i, q in enumerate(quadros):
        imaging.save_png(q, pasta / "frames" / f"frame_{i:02d}.png")
    colunas = max(1, min(int(columns or min(len(quadros), 4)), len(quadros)))
    folha, celula = imaging.build_grid_sheet(quadros, columns=colunas)
    imaging.save_png(folha, pasta / "spritesheet.png")
    gif = imaging.build_gif(quadros, ms_per_frame=ms_per_frame)
    (pasta / "preview.gif").write_bytes(gif)
    leia = (
        "Animacao gerada com RO Sprite Forge\r\n"
        f"Movimento: {titulo}\r\nQuadros: {len(quadros)}\r\n"
        f"spritesheet.png -> grade de {colunas} coluna(s), celula {celula[0]}x{celula[1]} px\r\n"
        "frames/ -> cada pose em PNG, fundo transparente, mesmo tamanho\r\n"
        f"preview.gif -> previa a {ms_per_frame} ms por quadro\r\n"
    )
    (pasta / "LEIA-ME.txt").write_text(leia, encoding="utf-8")
    with zipfile.ZipFile(pasta / "animation.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted((pasta / "frames").iterdir()):
            zf.write(f, f"frames/{f.name}")
        for nome in ("spritesheet.png", "preview.gif", "LEIA-ME.txt"):
            zf.write(pasta / nome, nome)

    job.meta["animations"].append({
        "pasta": str(pasta.relative_to(job.dir)), "acao": titulo, "quadros": len(quadros),
        "metodo": pending["method"], "fatiamento": fatiamento, "celula": list(celula),
    })
    job.meta["pending"] = None
    job.save()
    stop_watch(job.id)
    dados = {
        "job_id": job.id,
        "acao": titulo,
        "quadros": len(quadros),
        "fatiamento": fatiamento,
        "pasta": str(pasta),
        "spritesheet": str(pasta / "spritesheet.png"),
        "celula": f"{celula[0]}x{celula[1]} px ({colunas} coluna(s))",
        "gif": str(pasta / "preview.gif"),
        "zip": str(pasta / "animation.zip"),
        "importado_de": [str(a) for a in arquivos],
        "proximo_passo": "Confira a folha. Outra acao do MESMO personagem: prepare_animation(job_id, ...).",
    }
    if avisos:
        dados["avisos"] = avisos
    return dados, imaging.preview_png(folha, max_side=1024)


# ---------------------------------------------------------------------------
# Consulta
# ---------------------------------------------------------------------------

def job_status(job_id: str | None = None) -> dict:
    if not job_id:
        return {"jobs_recentes": list_jobs(), "dica": "Passe job_id para ver os detalhes de um job."}
    job = load_job(job_id)
    m = dict(job.meta)
    if m.get("sprite"):
        m["sprite"] = {k: v for k, v in m["sprite"].items() if k != "quadros"} | {
            "quadros_detectados": len(job.meta["sprite"].get("quadros", []))
        }
    if m.get("pending"):
        m["pending"] = {k: v for k, v in m["pending"].items() if k != "layout"}
    m["pasta"] = str(job.dir)
    return m


def list_options() -> dict:
    return prompts.catalog()


def to_json(dados: dict) -> str:
    return json.dumps(dados, ensure_ascii=False, indent=2)
