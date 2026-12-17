"""
Fonte principal de sprites: RagnaPlace (ragnaplace.com).

O site renderiza qualquer sprite do jogo, quadro a quadro, num servico de
imagens (render.ragnaplace.com) que responde direto, sem Cloudflare:

  https://render.ragnaplace.com/c/gateway-laro_job-7_action-9_frame-0_enableShadow-false_sizeEffect-true.png

  job     ID da classe (Knight = 7) ou do monstro (Poring = 1002)
  action  movimento x 8 + direcao (0=S, 1=SW, 2=W, 3=NW, 4=N, 5=NE, 6=E, 7=SE)
  frame   0, 1, 2... — o primeiro quadro inexistente devolve 404
  gender  0 = feminino (opcional; sem ele, masculino)

Vantagens sobre o Spriters Resource: PNG ja com fundo transparente, cada
quadro separado (nada de fatiar folha), qualquer direcao e acesso sem
verificacao humana. A tabela abaixo cobre as classes e monstros mais comuns;
qualquer outro ID do site (veja a URL /pt/ro/sprite/<id> em ragnaplace.com)
tambem funciona.
"""

from __future__ import annotations

import io
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import requests
from PIL import Image

from . import config

RENDER = "https://render.ragnaplace.com/c/{}.png"
GATEWAY = "laro"
USER_AGENT = "Mozilla/5.0 (RO Sprite Forge; ferramenta de estudo)"
DIRECTIONS = ["S", "SW", "W", "NW", "N", "NE", "E", "SE"]

# Movimentos de personagem (ordem do arquivo .act do jogo)
PLAYER_MOTIONS = {
    "parado": 0, "andar": 1, "sentado": 2, "pegar": 3, "prontidao": 4,
    "ataque": 5, "dano": 6, "morto": 8, "ataque2": 10, "ataque3": 11, "conjurar": 12,
}
MONSTER_MOTIONS = {"parado": 0, "andar": 1, "ataque": 2, "dano": 3, "morto": 4}
PLAYER_SHEET = ["parado", "andar", "prontidao", "ataque", "dano", "conjurar", "morto"]
MONSTER_SHEET = ["parado", "andar", "ataque", "dano", "morto"]

# (id, nome em ingles, so_feminino, so_masculino) — conferidos no render.
CLASSES: list[tuple[int, str, bool, bool]] = [
    (0, "Novice", False, False), (1, "Swordman", False, False), (2, "Mage", False, False),
    (3, "Archer", False, False), (4, "Acolyte", False, False), (5, "Merchant", False, False),
    (6, "Thief", False, False), (7, "Knight", False, False), (8, "Priest", False, False),
    (9, "Wizard", False, False), (10, "Blacksmith", False, False), (11, "Hunter", False, False),
    (12, "Assassin", False, False), (13, "Knight (Peco Peco)", False, False),
    (14, "Crusader", False, False), (15, "Monk", False, False), (16, "Sage", False, False),
    (17, "Rogue", False, False), (18, "Alchemist", False, False), (19, "Bard", False, True),
    (20, "Dancer", True, False), (23, "Super Novice", False, False),
    (24, "Gunslinger", False, False), (25, "Ninja", False, False),
    (4008, "Lord Knight", False, False), (4009, "High Priest", False, False),
    (4010, "High Wizard", False, False), (4011, "Whitesmith", False, False),
    (4012, "Sniper", False, False), (4013, "Assassin Cross", False, False),
    (4015, "Paladin", False, False), (4016, "Champion", False, False),
    (4017, "Professor", False, False), (4018, "Stalker", False, False),
    (4019, "Creator", False, False), (4020, "Clown", False, True), (4021, "Gypsy", True, False),
    (4046, "Taekwon", False, False), (4047, "Star Gladiator", False, False),
    (4049, "Soul Linker", False, False), (4054, "Rune Knight", False, False),
    (4055, "Warlock", False, False), (4056, "Ranger", False, False),
    (4057, "Arch Bishop", False, False), (4058, "Mechanic", False, False),
    (4059, "Guillotine Cross", False, False), (4066, "Royal Guard", False, False),
    (4067, "Sorcerer", False, False), (4068, "Minstrel", False, True),
    (4069, "Wanderer", True, False), (4070, "Sura", False, False),
    (4071, "Genetic", False, False), (4072, "Shadow Chaser", False, False),
    (4211, "Kagerou", False, True), (4212, "Oboro", True, False),
    (4215, "Rebellion", False, False), (4218, "Summoner (Doram)", False, False),
]
MONSTERS: list[tuple[int, str]] = [
    (1002, "Poring"), (1007, "Fabre"), (1013, "Wolf"), (1014, "Spore"), (1015, "Zombie"),
    (1019, "Peco Peco"), (1023, "Orc Warrior"), (1031, "Poporing"), (1038, "Osiris"),
    (1039, "Baphomet"), (1046, "Doppelganger"), (1052, "Rocker"), (1059, "Mistress"),
    (1063, "Lunatic"), (1086, "Golden Thief Bug"), (1087, "Orc Hero"), (1096, "Angeling"),
    (1113, "Drops"), (1115, "Eddga"), (1147, "Maya"), (1150, "Moonlight Flower"),
    (1157, "Pharaoh"), (1170, "Sohee"), (1219, "Abysmal Knight"), (1272, "Dark Lord"),
    (1373, "Lord of Death"), (1582, "Deviling"),
]


class RenderError(RuntimeError):
    pass


@dataclass(frozen=True)
class SpriteRef:
    """Um sprite do RagnaPlace: classe/monstro + genero."""

    job: int
    female: bool = False

    @property
    def key(self) -> str:
        return f"rp:{self.job}" + (":f" if self.female else "")

    @property
    def is_monster(self) -> bool:
        return 1000 <= self.job < 4000 or self.job >= 20000

    @property
    def page_url(self) -> str:
        return f"https://ragnaplace.com/pt/ro/sprite/{self.job}"

    @property
    def name(self) -> str:
        for job, nome, *_ in CLASSES:
            if job == self.job:
                return nome + (" (Female)" if self.female else "")
        for job, nome in MONSTERS:
            if job == self.job:
                return nome
        return f"Sprite {self.job}"


def parse_key(key: str) -> SpriteRef | None:
    """'rp:7' -> Knight; 'rp:7:f' -> Knight feminina. None se nao for do RagnaPlace."""
    partes = str(key).strip().lower().split(":")
    if len(partes) < 2 or partes[0] not in ("rp", "ragnaplace") or not partes[1].isdigit():
        return None
    return SpriteRef(int(partes[1]), female=len(partes) > 2 and partes[2] in ("f", "female", "feminino"))


def catalog_entries():
    """Entradas no formato do indice de busca (secoes iguais as do Spriters Resource)."""
    from .scraper import AssetEntry

    entradas = []
    for job, nome, so_fem, so_masc in CLASSES:
        if not so_fem:
            r = SpriteRef(job)
            entradas.append(AssetEntry(r.key, nome, r.page_url, "Classes (Male) — RagnaPlace"))
        if not so_masc:
            r = SpriteRef(job, female=True)
            entradas.append(AssetEntry(r.key, nome, r.page_url, "Classes (Female) — RagnaPlace"))
    for job, nome in MONSTERS:
        r = SpriteRef(job)
        entradas.append(AssetEntry(r.key, nome, r.page_url, "Enemies — RagnaPlace"))
    return entradas


# ---------------------------------------------------------------------------
# Download dos quadros
# ---------------------------------------------------------------------------

def render_url(ref: SpriteRef, action: int, frame: int) -> str:
    partes = [f"gateway-{GATEWAY}", f"job-{ref.job}"]
    if ref.female:
        partes.append("gender-0")
    partes += [f"action-{action}", f"frame-{frame}", "enableShadow-false", "sizeEffect-true"]
    return RENDER.format("_".join(partes))


def _cache_dir(ref: SpriteRef) -> Path:
    return config.data_dir() / "ragnaplace" / ref.key.replace(":", "_")


def _fetch(session: requests.Session, ref: SpriteRef, action: int, frame: int) -> bytes | None:
    """PNG de um quadro (com cache em disco); None quando o quadro nao existe (404)."""
    cache = _cache_dir(ref) / f"a{action:03d}_f{frame:02d}.png"
    if cache.exists():
        return cache.read_bytes() or None
    erro = ""
    for tentativa in range(3):
        try:
            resp = session.get(render_url(ref, action, frame), timeout=60)
        except requests.RequestException as exc:
            erro = str(exc)
            time.sleep(2 * (tentativa + 1))
            continue
        cache.parent.mkdir(parents=True, exist_ok=True)
        if resp.status_code == 404:
            cache.write_bytes(b"")  # lembra que nao existe
            return None
        if resp.status_code == 200 and resp.content.startswith(b"\x89PNG"):
            cache.write_bytes(resp.content)
            return resp.content
        erro = f"HTTP {resp.status_code}"
        time.sleep(2 * (tentativa + 1))
    raise RenderError(f"render.ragnaplace.com falhou para {ref.key} acao {action} quadro {frame}: {erro}")


def _fetch_raw(session: requests.Session, ref: SpriteRef, action: int, max_frames: int = 30) -> list[bytes]:
    """
    Bytes dos quadros de uma acao, ate' o primeiro 404. Movimentos de um
    quadro so' (ex.: morto de classe) nunca dao 404 — o render devolve a mesma
    imagem para qualquer indice —, entao 3 iguais seguidos tambem encerram.
    """
    brutos, iguais = [], 0
    for f in range(max_frames):
        dados = _fetch(session, ref, action, f)
        if dados is None:
            break
        if brutos and dados == brutos[-1]:
            iguais += 1
            if iguais >= 2:
                break
        else:
            iguais = 0
        brutos.append(dados)
    return brutos


def _cut_fallback(sequencias: list[list[bytes]]) -> list[list[bytes]]:
    """
    Para monstros, o render nao da' 404 depois do ultimo quadro: devolve uma
    sequencia "reserva" que e' IGUAL em todas as acoes (visto no Baphomet em
    2026-12-17: a partir do 9o quadro, parado, andar e morto vinham
    identicos). Corta cada acao no primeiro indice a partir do qual TODO o
    resto dela e' igual ao resto de outra acao. Quadros em comum que depois
    divergem (a morte comeca com os quadros do dano) sao preservados.
    """
    cortadas = []
    for a, seq in enumerate(sequencias):
        fim = len(seq)
        for i in range(1, len(seq) - 1):
            cauda = seq[i:]
            if any(b != a and outra[i:] == cauda for b, outra in enumerate(sequencias)):
                fim = i
                break
        cortadas.append(seq[:fim])
    return cortadas


def _decode(brutos: list[bytes]) -> list[Image.Image]:
    """O jogo repete quadros para "segurar" uma pose: repetidos seguidos viram um so'."""
    quadros, anterior = [], None
    for dados in brutos:
        if dados != anterior:
            quadros.append(Image.open(io.BytesIO(dados)).convert("RGBA"))
        anterior = dados
    return quadros


def fetch_action(session: requests.Session, ref: SpriteRef, action: int, max_frames: int = 30) -> list[Image.Image]:
    """Quadros (sem repeticoes seguidas) de uma acao isolada."""
    return _decode(_fetch_raw(session, ref, action, max_frames))


def build_sheet(
    ref: SpriteRef,
    direction: str = "SW",
    motions: list[str] | None = None,
) -> tuple[Image.Image, list[tuple[int, int, int, int]], dict[str, list[int]]]:
    """
    Baixa os movimentos pedidos e monta uma folha: uma linha por movimento,
    celulas do mesmo tamanho, quadros apoiados pelos pes.

    Devolve (folha, caixas_dos_quadros, {movimento: [indices dos quadros]}).
    """
    direcao = direction.upper().strip()
    if direcao not in DIRECTIONS:
        raise ValueError(f"direction deve ser uma de {', '.join(DIRECTIONS)}.")
    tabela = MONSTER_MOTIONS if ref.is_monster else PLAYER_MOTIONS
    nomes = motions or (MONSTER_SHEET if ref.is_monster else PLAYER_SHEET)
    desconhecidos = [m for m in nomes if m not in tabela]
    if desconhecidos:
        raise ValueError(f"Movimento(s) desconhecido(s): {desconhecidos}. Use: {', '.join(tabela)}.")

    sessao = requests.Session()
    sessao.headers["User-Agent"] = USER_AGENT
    # Com um movimento so', baixa outro como referencia para detectar a
    # sequencia "reserva" (ver _cut_fallback); ele nao entra na folha.
    extras = [m for m in tabela if m not in nomes][:1] if len(nomes) == 1 else []
    acoes = [tabela[m] * 8 + DIRECTIONS.index(direcao) for m in [*nomes, *extras]]
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            brutos = list(pool.map(lambda a: _fetch_raw(sessao, ref, a), acoes))
    finally:
        sessao.close()

    brutos = _cut_fallback(brutos)[: len(nomes)]
    linhas = [(m, _decode(b)) for m, b in zip(nomes, brutos)]
    linhas = [(m, q) for m, q in linhas if q]
    if not linhas:
        raise RenderError(
            f"Nenhum quadro encontrado para {ref.key} ({ref.name}). Confira o ID em "
            f"{ref.page_url} — classes so' femininas usam o sufixo ':f' (ex.: rp:20:f)."
        )
    cw = max(q.width for _, qs in linhas for q in qs) + 4
    ch = max(q.height for _, qs in linhas for q in qs) + 4
    cols = max(len(qs) for _, qs in linhas)
    folha = Image.new("RGBA", (cols * cw, len(linhas) * ch), (0, 0, 0, 0))
    caixas: list[tuple[int, int, int, int]] = []
    indices: dict[str, list[int]] = {}
    for r, (movimento, quadros) in enumerate(linhas):
        indices[movimento] = []
        for c, q in enumerate(quadros):
            x = c * cw + (cw - q.width) // 2
            y = r * ch + ch - 2 - q.height
            folha.alpha_composite(q, (x, y))
            indices[movimento].append(len(caixas))
            caixas.append((x, y, x + q.width, y + q.height))
    return folha, caixas, indices
