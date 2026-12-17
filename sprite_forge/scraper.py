"""
Busca e download de sprites no Spriters Resource (Ragnarok Online).

O site fica atras do Cloudflare, que bloqueia clientes HTTP simples. Por isso
o acesso tenta, em ordem:

  1. `requests` com cabecalhos de navegador (rapido; quase sempre barrado);
  2. `cloudscraper` (resolve alguns desafios sem navegador);
  3. Playwright (Chromium real, sem janela);
  4. Wayback Machine (copia publica arquivada, sem Cloudflare).

Se tudo falhar, quem chama recebe um erro com o caminho manual: abrir a pagina
no navegador da IA (o usuario resolve a verificacao humana, se aparecer),
baixar a imagem e importa-la com `import_sprite`.

O mapeamento vira um indice local em JSON, para que as buscas seguintes sejam
instantaneas e o site nao seja consultado a toa.

ESTRUTURA DO SITE (desde a reformulacao de 2025):
  pagina do jogo:  /pc_computer/ragnarokonline/
  cada sprite:     /pc_computer/ragnarokonline/asset/<id>/
  miniatura:       /media/asset_icons/<pasta>/<id>.png
  imagem inteira:  /media/assets/<pasta>/<id>.png
  secoes:          <div class="section ..."> ... Nome da secao </div>
"""

from __future__ import annotations

import difflib
import json
import os
import re
import time
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, NavigableString

from . import config
from .keywords import SECTION_TERMS, normalize, translate_query

BASE_URL = "https://www.spriters-resource.com"
GAME_PATH = "/pc_computer/ragnarokonline/"
GAME_URL = BASE_URL + GAME_PATH

INDEX_VERSION = 2
INDEX_MAX_AGE_DAYS = 30

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8",
    # Sem "zstd"/"br": nem toda instalacao do urllib3 sabe descompactar.
    "Accept-Encoding": "gzip, deflate",
    "Referer": BASE_URL + "/",
}

_ASSET_RE = re.compile(r"/(?:asset|sheet)/(\d+)/?")


class SiteBlocked(RuntimeError):
    """O site recusou o acesso automatico (Cloudflare) por todas as rotas."""


@dataclass
class AssetEntry:
    """Um sprite (asset) disponivel no site."""

    asset_id: str
    name: str
    url: str
    section: str = ""
    thumbnail: str = ""

    @property
    def image_url_guess(self) -> str:
        """
        URL provavel da imagem inteira, deduzida da miniatura:
        /media/asset_icons/123/126302.png -> /media/assets/123/126302.png
        """
        if "/media/asset_icons/" not in self.thumbnail:
            return ""
        return self.thumbnail.split("?", 1)[0].replace("/media/asset_icons/", "/media/assets/")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["image_url_guess"] = self.image_url_guess
        return d


# ---------------------------------------------------------------------------
# Utilitarios
# ---------------------------------------------------------------------------

def is_image_bytes(data: bytes) -> bool:
    """Reconhece PNG, GIF, JPEG, WEBP e BMP pela assinatura dos primeiros bytes."""
    if not data or len(data) < 12:
        return False
    return (
        data.startswith(b"\x89PNG")
        or data[:3] == b"GIF"
        or data[:2] == b"\xff\xd8"
        or data[:2] == b"BM"
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


def _decode_html(resp: requests.Response) -> str:
    """
    Texto de uma resposta HTTP, tratando o caso de corpo em zstd.

    O Wayback Machine as vezes devolve a pagina arquivada exatamente como o
    site a enviou — compactada em zstd — e o `requests` nao a descompacta
    sem bibliotecas extras. Sem isto, o HTML chegava como lixo binario.
    """
    body = resp.content
    if body[:4] == b"\x28\xb5\x2f\xfd":  # assinatura do zstd
        try:
            from compression import zstd  # Python 3.14+

            body = zstd.decompress(body)
        except ImportError:
            try:
                import zstandard

                body = zstandard.ZstdDecompressor().decompressobj().decompress(body)
            except ImportError:
                return ""
    return body.decode(resp.encoding or "utf-8", errors="replace")


ALLOWED_HOSTS = {"spriters-resource.com", "www.spriters-resource.com", "cdn.spriters-resource.com"}


def url_permitida(url: str) -> bool:
    """
    So' permite baixar do Spriters Resource.

    As URLs candidatas vem do HTML de um site de terceiros: sem esta barreira,
    um link para outro dominio faria a ferramenta requisitar um host
    arbitrario (SSRF), inclusive enderecos internos da rede.
    """
    try:
        partes = urlparse(url)
    except ValueError:
        return False
    return partes.scheme in ("http", "https") and partes.hostname in ALLOWED_HOSTS


def _precisa_desligar_sandbox() -> bool:
    """O sandbox do Chromium nao roda como root (container). Fora disso, fica ligado."""
    return hasattr(os, "geteuid") and os.geteuid() == 0


def _looks_blocked(html: str) -> bool:
    lower = html[:20000].lower()
    return any(
        m in lower
        for m in (
            "just a moment", "um momento", "attention required", "cf-challenge",
            "challenge-platform", "verify you are human", "confirme que",
        )
    )


# ---------------------------------------------------------------------------
# Cliente HTTP com rotas alternativas
# ---------------------------------------------------------------------------

class SpritersClient:
    """Tenta requests -> cloudscraper -> Playwright -> Wayback Machine."""

    WAYBACK_API = "https://archive.org/wayback/available"

    def __init__(self, headless: bool = True):
        self.headless = headless
        self._session = requests.Session()
        self._session.headers.update(BROWSER_HEADERS)
        self._cloudscraper = None
        self._playwright = self._browser = self._context = self._page = None
        self.last_route = ""

    # -- requests -----------------------------------------------------------

    def _try_requests(self, url: str) -> str | None:
        try:
            resp = self._session.get(url, timeout=30)
            html = _decode_html(resp)
            if resp.status_code == 200 and not _looks_blocked(html):
                return html
        except requests.RequestException:
            pass
        return None

    def _try_requests_bytes(self, url: str) -> bytes | None:
        try:
            resp = self._session.get(url, timeout=60)
            if resp.status_code == 200 and is_image_bytes(resp.content):
                return resp.content
        except requests.RequestException:
            pass
        return None

    # -- cloudscraper -------------------------------------------------------

    def _get_cloudscraper(self):
        if self._cloudscraper is None:
            try:
                import cloudscraper

                self._cloudscraper = cloudscraper.create_scraper(
                    browser={"browser": "chrome", "platform": "windows", "desktop": True}
                )
            except Exception:
                self._cloudscraper = False  # indisponivel
        return self._cloudscraper or None

    def _try_cloudscraper(self, url: str) -> str | None:
        sessao = self._get_cloudscraper()
        if sessao is None:
            return None
        try:
            resp = sessao.get(url, timeout=45)
            if resp.status_code == 200 and not _looks_blocked(resp.text):
                return resp.text
        except Exception:
            pass
        return None

    def _try_cloudscraper_bytes(self, url: str) -> bytes | None:
        sessao = self._get_cloudscraper()
        if sessao is None:
            return None
        try:
            resp = sessao.get(url, timeout=60)
            if resp.status_code == 200 and is_image_bytes(resp.content):
                return resp.content
        except Exception:
            pass
        return None

    # -- Wayback Machine ----------------------------------------------------

    def _wayback_url(self, url: str) -> str | None:
        try:
            resp = requests.get(
                self.WAYBACK_API,
                params={"url": url},
                headers={"User-Agent": BROWSER_HEADERS["User-Agent"]},
                timeout=25,
            )
            snap = resp.json().get("archived_snapshots", {}).get("closest", {})
        except (requests.RequestException, ValueError):
            return None
        if not snap.get("available") or not snap.get("url"):
            return None
        # O sufixo "id_" devolve o conteudo ORIGINAL, sem a barra do arquivo
        # nem reescrita de links.
        return re.sub(r"/web/(\d+)/", r"/web/\1id_/", snap["url"], count=1)

    def _try_wayback(self, url: str) -> str | None:
        arquivada = self._wayback_url(url)
        if not arquivada:
            return None
        try:
            resp = requests.get(arquivada, headers=BROWSER_HEADERS, timeout=60)
            html = _decode_html(resp)
            if resp.status_code == 200 and "/asset/" in html:
                return html
        except requests.RequestException:
            pass
        return None

    def _try_wayback_bytes(self, url: str) -> bytes | None:
        arquivada = self._wayback_url(url)
        if not arquivada:
            return None
        try:
            resp = requests.get(arquivada, headers=BROWSER_HEADERS, timeout=60)
            if resp.status_code == 200 and is_image_bytes(resp.content):
                return resp.content
        except requests.RequestException:
            pass
        return None

    # -- Playwright ---------------------------------------------------------

    def _ensure_browser(self) -> None:
        if self._page is not None:
            return
        from playwright.sync_api import sync_playwright

        self._playwright = sync_playwright().start()
        args = ["--disable-blink-features=AutomationControlled"]
        if _precisa_desligar_sandbox():
            args.append("--no-sandbox")
        self._browser = self._playwright.chromium.launch(headless=self.headless, args=args)
        self._context = self._browser.new_context(
            user_agent=BROWSER_HEADERS["User-Agent"],
            locale="en-US",
            viewport={"width": 1366, "height": 900},
        )
        self._page = self._context.new_page()

    def _try_playwright(self, url: str) -> str | None:
        try:
            self._ensure_browser()
            self._page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            # Da' tempo a um desafio automatico ("Just a moment...") terminar.
            for _ in range(20):
                if not _looks_blocked(self._page.content()):
                    return self._page.content()
                time.sleep(1)
        except Exception:
            pass
        return None

    def _try_playwright_bytes(self, url: str) -> bytes | None:
        try:
            self._ensure_browser()
            resp = self._context.request.get(url, timeout=60_000)
            body = resp.body() if resp.ok else b""
            return body if is_image_bytes(body) else None
        except Exception:
            return None

    # -- API publica --------------------------------------------------------

    def get_html(self, url: str) -> str:
        rotas = (
            ("direta", self._try_requests),
            ("cloudscraper", self._try_cloudscraper),
            ("navegador", self._try_playwright),
            ("wayback", self._try_wayback),
        )
        for nome, rota in rotas:
            html = rota(url)
            if html:
                self.last_route = nome
                return html
        raise SiteBlocked(
            "O Spriters Resource recusou o acesso automatico por todas as rotas "
            "(direta, cloudscraper, navegador sem janela e copia do Wayback Machine)."
        )

    def get_bytes(self, url: str) -> bytes:
        rotas = (
            ("direta", self._try_requests_bytes),
            ("cloudscraper", self._try_cloudscraper_bytes),
            ("navegador", self._try_playwright_bytes),
            ("wayback", self._try_wayback_bytes),
        )
        for nome, rota in rotas:
            data = rota(url)
            if data:
                self.last_route = nome
                return data
        raise SiteBlocked(f"Nao consegui baixar {url} por nenhuma rota.")

    def close(self) -> None:
        for obj in (self._cloudscraper, self._session):
            try:
                if obj:
                    obj.close()
            except Exception:
                pass
        for obj in (self._context, self._browser):
            try:
                if obj:
                    obj.close()
            except Exception:
                pass
        try:
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
        self._cloudscraper = None
        self._playwright = self._browser = self._context = self._page = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# ---------------------------------------------------------------------------
# Leitura da pagina do jogo
# ---------------------------------------------------------------------------

def _section_name(div) -> str:
    """
    Nome da secao: so' o texto direto do <div class="section">, ignorando os
    <span> internos (icone de seta e contador "[74]").
    """
    partes = [str(t).strip() for t in div.children if isinstance(t, NavigableString)]
    return " ".join(p for p in partes if p)


def parse_game_page(html: str) -> list[AssetEntry]:
    """
    Extrai todos os sprites da pagina do jogo, cada um com a secao a que
    pertence ("Classes (Male)", "Enemies"...). Aceita tambem o layout antigo
    do site (/sheet/<id>/), para indices arquivados.
    """
    soup = BeautifulSoup(html, "html.parser")
    entries: list[AssetEntry] = []
    seen: set[str] = set()
    section = ""

    for el in soup.find_all(["div", "h2", "h3", "a"]):
        classes = el.get("class") or []
        if el.name == "div" and "section" in classes:
            section = _section_name(el) or section
            continue
        if el.name in ("h2", "h3") or "sect-name" in classes:  # layout antigo
            section = el.get_text(strip=True) or section
            continue
        if el.name != "a":
            continue

        href = el.get("href") or ""
        match = _ASSET_RE.search(href)
        if not match or "/ragnarokonline/" not in href:
            continue
        asset_id = match.group(1)
        if asset_id in seen:
            continue

        header = el.find(class_="iconheader")
        name = (header.get("title") or header.get_text(strip=True)) if header else ""
        img = el.find("img")
        if not name:
            name = el.get_text(" ", strip=True) or el.get("title", "")
        if not name and img is not None:
            name = re.sub(r"\s+-\s+Ragnarok Online$", "", img.get("alt", ""))
        if not name:
            continue

        thumb = (img.get("src") or "") if img is not None else ""
        seen.add(asset_id)
        entries.append(
            AssetEntry(
                asset_id=asset_id,
                name=name.strip(),
                url=f"{BASE_URL}{GAME_PATH}asset/{asset_id}/",
                section=section,
                thumbnail=urljoin(BASE_URL, thumb) if thumb else "",
            )
        )
    return entries


# ---------------------------------------------------------------------------
# Indice local
# ---------------------------------------------------------------------------

def _index_file() -> Path:
    return config.data_dir() / "sprite_index.json"


def load_index() -> tuple[list[AssetEntry], dict]:
    """
    Le o indice do disco. Devolve ([], {}) se nao existir, estiver corrompido
    ou for de uma versao antiga (os links /sheet/ antigos nao funcionam mais).
    """
    try:
        raw = json.loads(_index_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], {}
    if not isinstance(raw, dict) or raw.get("version") != INDEX_VERSION:
        return [], {}
    campos = {f.name for f in fields(AssetEntry)}
    entries = []
    for item in raw.get("entries", []):
        if isinstance(item, dict) and {"asset_id", "name", "url"} <= item.keys():
            entries.append(AssetEntry(**{k: v for k, v in item.items() if k in campos}))
    meta = {k: v for k, v in raw.items() if k != "entries"}
    return entries, meta


def save_index(entries: list[AssetEntry], source: str) -> None:
    """Grava de forma atomica: um processo interrompido nao corrompe o indice."""
    arquivo = _index_file()
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    conteudo = {
        "version": INDEX_VERSION,
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source,
        "entries": [asdict(e) for e in entries],
    }
    tmp = arquivo.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(conteudo, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(arquivo)


def _index_is_fresh(meta: dict) -> bool:
    try:
        built = datetime.fromisoformat(meta["built_at"])
    except (KeyError, ValueError, TypeError):
        return False
    return (datetime.now(timezone.utc) - built).days < INDEX_MAX_AGE_DAYS


_MEMORY_CACHE: dict[str, list[AssetEntry]] = {}


def build_index(force: bool = False, client: SpritersClient | None = None) -> list[AssetEntry]:
    """
    Carrega o indice (memoria -> disco) ou o reconstroi a partir do site.

    Um indice velho continua sendo usado se o site estiver inacessivel: um
    resultado de semanas atras e' muito melhor que nenhum.
    """
    chave = str(_index_file())
    if not force and chave in _MEMORY_CACHE:
        return _MEMORY_CACHE[chave]

    entries, meta = load_index()
    if entries and not force and _index_is_fresh(meta):
        _MEMORY_CACHE[chave] = entries
        return entries

    own = client is None
    client = client or SpritersClient()
    try:
        html = client.get_html(GAME_URL)
        novos = parse_game_page(html)
        if not novos:
            raise SiteBlocked(
                "A pagina do jogo veio sem nenhum sprite — o layout do site pode "
                "ter mudado ou o acesso foi barrado."
            )
        save_index(novos, client.last_route)
        _MEMORY_CACHE[chave] = novos
        return novos
    except SiteBlocked:
        if entries:  # indice antigo ainda serve
            _MEMORY_CACHE[chave] = entries
            return entries
        raise
    finally:
        if own:
            client.close()


# ---------------------------------------------------------------------------
# Busca
# ---------------------------------------------------------------------------

_MAIN_SECTIONS = ("classes", "enemies", "non playable", "homunculus")


def search(query: str, entries: list[AssetEntry], limit: int = 10) -> list[AssetEntry]:
    """
    Busca por relevancia: traduz PT->EN e pontua cada sprite por casamento
    exato, por palavra, parcial e aproximado. Termos de secao ("female",
    "enemies"...) pontuam pouco, so' para desempatar.
    """
    terms = translate_query(query)
    if not terms:
        return []
    nome_terms = [t for t in terms if t not in SECTION_TERMS] or terms
    secao_terms = [t for t in terms if t in SECTION_TERMS]

    scored: list[tuple[float, int, AssetEntry]] = []
    for ordem, entry in enumerate(entries):
        name = normalize(entry.name)
        section = normalize(entry.section)
        score = 0.0
        for i, term in enumerate(nome_terms):
            peso = 1.0 / (1 + i * 0.3)  # termos iniciais valem mais
            if term == name:
                score += 10 * peso
            elif re.search(rf"\b{re.escape(term)}\b", name):
                # Nome mais curto = casamento mais "puro" ("Knight" > "Knight Axes");
                # nome que COMECA pelo termo tambem ganha um pouco.
                score += (6 + len(term) / max(len(name), 1) + 0.5 * name.startswith(term)) * peso
            elif term in name:
                score += 3 * peso
            elif len(term) >= 4:
                fuzzy = difflib.SequenceMatcher(None, term, name).ratio()
                if fuzzy > 0.75:
                    score += 2 * fuzzy * peso
        if score <= 0 and nome_terms is not terms:
            continue
        for term in secao_terms:
            if re.search(rf"\b{re.escape(term)}\b", section):
                score += 1.5
        if score > 0 and section.startswith(_MAIN_SECTIONS):
            score += 0.4  # desempate: folhas de personagem/monstro antes de chapeus e armas
        if score > 0:
            scored.append((score, ordem, entry))

    scored.sort(key=lambda t: (-t[0], t[1]))
    return [e for _, _, e in scored[:limit]]


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def _download_dir() -> Path:
    return config.data_dir() / "downloads"


def cached_sheet_path(entry: AssetEntry) -> Path:
    safe = re.sub(r"[^\w\-]+", "_", normalize(entry.name)).strip("_")[:60] or "sprite"
    return _download_dir() / f"{entry.asset_id}_{safe}.png"


def download_asset(entry: AssetEntry, client: SpritersClient | None = None) -> Path:
    """
    Baixa a imagem inteira de um sprite (com cache em disco).

    Candidatos, em ordem: URL deduzida da miniatura; imagens e links
    /media/assets/ da pagina do sprite; formatos antigos do site.
    """
    alvo = cached_sheet_path(entry)
    if alvo.exists() and alvo.stat().st_size > 0:
        return alvo
    alvo.parent.mkdir(parents=True, exist_ok=True)

    own = client is None
    client = client or SpritersClient()
    try:
        candidatos: list[str] = []
        if entry.image_url_guess:
            candidatos.append(entry.image_url_guess)

        tentados: set[str] = set()

        def tentar(urls: list[str]) -> Path | None:
            for url in urls:
                url = urljoin(BASE_URL, url)
                if url in tentados or not url_permitida(url):
                    continue
                tentados.add(url)
                try:
                    data = client.get_bytes(url)
                except SiteBlocked:
                    continue
                if is_image_bytes(data):
                    alvo.write_bytes(data)
                    return alvo
            return None

        achado = tentar(candidatos)
        if achado:
            return achado

        # Plano B: abrir a pagina do sprite e procurar a imagem grande.
        html = client.get_html(entry.url)
        soup = BeautifulSoup(html, "html.parser")
        da_pagina: list[str] = []
        for tag, attr in (("img", "src"), ("a", "href")):
            for el in soup.find_all(tag):
                v = el.get(attr) or ""
                if "/media/assets/" in v or "/resources/sheets/" in v or "/download/" in v:
                    da_pagina.append(v)
        achado = tentar(da_pagina)
        if achado:
            return achado
        raise SiteBlocked(f"Nao consegui baixar a imagem de '{entry.name}'.")
    finally:
        if own:
            client.close()


def find_entry(asset_id: str, entries: list[AssetEntry]) -> AssetEntry | None:
    asset_id = str(asset_id).strip()
    return next((e for e in entries if e.asset_id == asset_id), None)
