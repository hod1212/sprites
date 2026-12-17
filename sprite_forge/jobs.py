"""
Trabalhos ("jobs"): cada sprite processado ganha uma pasta propria em
output/<job_id>/ com um meta.json que guarda o estado entre as chamadas da IA.

  output/<job_id>/
    meta.json            estado: origem, etapa pendente, resultados
    sprite.png           sprite original sem fundo
    frame_map.png        mapa numerado dos quadros
    gemini/              imagens e prompts preparados para o Gemini
    raw/                 copias das imagens baixadas do Gemini
    character.png        personagem reestilizado (Etapa 1)
    animations/NN_acao/  quadros, folha, GIF e ZIP (Etapa 2)
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import config
from .keywords import normalize

JOB_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,90}$")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


class ForgeError(RuntimeError):
    """Erro com mensagem pronta para a IA (diz o que fazer a seguir)."""


@dataclass
class Job:
    id: str
    dir: Path
    meta: dict

    def path(self, *partes: str) -> Path:
        return self.dir.joinpath(*partes)

    def save(self) -> None:
        self.meta["updated_at"] = _agora()
        tmp = self.path("meta.json.tmp")
        tmp.write_text(json.dumps(self.meta, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path("meta.json"))


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalize(texto)).strip("-")[:30] or "sprite"


def new_job(name: str, source: dict) -> Job:
    base = f"{datetime.now():%Y%m%d-%H%M%S}-{_slug(name)}"
    raiz = config.output_dir()
    job_id, n = base, 2
    while (raiz / job_id).exists():
        job_id, n = f"{base}-{n}", n + 1
    pasta = raiz / job_id
    pasta.mkdir(parents=True)
    job = Job(job_id, pasta, {
        "id": job_id,
        "name": name,
        "created_at": _agora(),
        "source": source,
        "pending": None,
        "character": None,
        "animations": [],
    })
    job.save()
    return job


def load_job(job_id: str) -> Job:
    job_id = (job_id or "").strip()
    if not JOB_ID_RE.match(job_id):
        raise ForgeError(f"job_id invalido: {job_id!r}.")
    pasta = config.output_dir() / job_id
    try:
        meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ForgeError(
            f"Trabalho {job_id!r} nao encontrado. Use job_status() sem argumentos para listar os recentes."
        ) from None
    return Job(job_id, pasta, meta)


def list_jobs(limit: int = 15) -> list[dict]:
    raiz = config.output_dir()
    if not raiz.is_dir():
        return []
    itens = []
    for meta_file in sorted(raiz.glob("*/meta.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        try:
            m = json.loads(meta_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        itens.append({
            "job_id": m.get("id"),
            "nome": m.get("name"),
            "atualizado": m.get("updated_at"),
            "aguardando_gemini": (m.get("pending") or {}).get("kind"),
            "tem_personagem": bool(m.get("character")),
            "animacoes": len(m.get("animations") or []),
        })
    return itens


# ---------------------------------------------------------------------------
# Pasta de downloads do navegador
# ---------------------------------------------------------------------------
#
# O navegador embutido do app do Claude abre a janela "Salvar como" a cada
# download — e a IA nao enxerga essa janela. Mas, enquanto ela espera, o
# arquivo INTEIRO ja esta gravado numa pasta temporaria; ao fechar a janela
# (salvando ou cancelando), ele some. O vigia abaixo copia cada arquivo novo
# a cada 0,2 s para a pasta do job, e a importacao usa essa copia: a IA nao
# precisa pedir ao usuario para salvar. Tecnica aprendida na skill de
# Blender/VFX do projeto DefixioTilt (docs/DOWNLOADS-E-IA.md, item 7), que a
# registrou em Downloads\<guid>.tmp; em 2026-12-17 o app ja usava
# %APPDATA%\Claude\downloads-under-way\<n>\<guid> (sem extensao). O vigia
# olha os dois lugares (config.pending_download_dirs).
# O Chrome com a extensao Claude in Chrome costuma baixar direto, sem janela:
# o arquivo final em Downloads continua sendo aceito.

PARTIAL_EXTS = {".tmp", ".crdownload"}
_ASSINATURAS = (b"\x89PNG", b"\xff\xd8", b"GIF8", b"RIFF", b"BM")


def _parece_imagem(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            cabeca = f.read(12)
    except OSError:
        return False
    return cabeca.startswith(_ASSINATURAS) and (cabeca[:4] != b"RIFF" or cabeca[8:12] == b"WEBP")


def _imagem_completa(path: Path) -> bool:
    """Decodifica a imagem inteira: um .tmp copiado no meio da gravacao falha aqui."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            im.load()
        return True
    except Exception:
        return False


class DownloadWatcher(threading.Thread):
    """Copia para `destino` cada imagem que surgir como download pendente."""

    def __init__(self, destino: Path, desde: float, duracao: float = 900.0, intervalo: float = 0.2):
        super().__init__(daemon=True, name=f"vigia-{destino.parent.parent.name}")
        self.destino, self.desde, self.intervalo = destino, desde, intervalo
        self.pasta = config.downloads_dir()  # fixas na partida
        self.pendentes = config.pending_download_dirs()
        self.limite = time.time() + duracao
        self._parar = threading.Event()
        self._tamanhos: dict[str, int] = {}

    def stop(self) -> None:
        self._parar.set()

    def _fontes(self):
        """(arquivo, nome_unico): .tmp/.crdownload em Downloads e qualquer
        arquivo (ate' 3 niveis) nas pastas de downloads em andamento do app."""
        if self.pasta.is_dir():
            for f in self.pasta.iterdir():
                if f.suffix.lower() in PARTIAL_EXTS:
                    yield f, f.stem
        for raiz in self.pendentes:
            if not raiz.is_dir():
                continue
            for f in raiz.rglob("*"):
                rel = f.relative_to(raiz)
                if len(rel.parts) <= 3:
                    yield f, "_".join(rel.with_suffix("").parts)

    def scan_once(self) -> None:
        try:
            fontes = list(self._fontes())
        except OSError:
            return
        for f, nome in fontes:
            try:
                if not f.is_file() or f.stat().st_mtime < self.desde - 2:
                    continue
                tamanho = f.stat().st_size
                if tamanho == 0 or self._tamanhos.get(str(f)) == tamanho or not _parece_imagem(f):
                    continue
                self.destino.mkdir(parents=True, exist_ok=True)
                parcial = self.destino / f"{nome}.parcial"
                shutil.copyfile(f, parcial)
                parcial.replace(self.destino / f"{nome}.img")
                self._tamanhos[str(f)] = tamanho
            except OSError:
                continue  # sumiu ou ainda bloqueado: tenta na proxima volta

    def run(self) -> None:
        while not self._parar.is_set() and time.time() < self.limite:
            self.scan_once()
            self._parar.wait(self.intervalo)


_VIGIAS: dict[str, DownloadWatcher] = {}


def capture_dir(job: "Job") -> Path:
    return job.path("raw", "capturados")


def start_watch(job: "Job", desde: float, duracao: float = 900.0) -> DownloadWatcher:
    """Liga (ou reinicia) o vigia de downloads deste job."""
    stop_watch(job.id)
    vigia = DownloadWatcher(capture_dir(job), desde, duracao)
    vigia.start()
    _VIGIAS[job.id] = vigia
    return vigia


def stop_watch(job_id: str) -> None:
    vigia = _VIGIAS.pop(job_id, None)
    if vigia:
        vigia.stop()


def stop_all_watches() -> None:
    for job_id in list(_VIGIAS):
        stop_watch(job_id)


def _candidatos(desde: float, capturados: Path | None) -> list[Path]:
    """Imagens completas: finais em Downloads + copias capturadas pelo vigia (sem repetir conteudo)."""
    achados: list[Path] = []
    pastas = [(config.downloads_dir(), IMAGE_EXTS)]
    if capturados is not None:
        pastas.append((capturados, {".img"}))
    for pasta, exts in pastas:
        if not pasta.is_dir():
            continue
        for p in pasta.iterdir():
            try:
                if p.is_file() and p.suffix.lower() in exts and p.stat().st_mtime >= desde - 2:
                    achados.append(p)
            except OSError:
                continue
    vistos, unicos = set(), []
    for p in sorted(achados, key=lambda p: p.stat().st_mtime):
        if not _imagem_completa(p):
            continue
        digest = hashlib.sha1(p.read_bytes()).hexdigest()
        if digest not in vistos:
            vistos.add(digest)
            unicos.append(p)
    return unicos


def find_downloaded_images(
    desde: float,
    quantidade: int = 1,
    espera_max: float = 90.0,
    capturados: Path | None = None,
) -> list[Path]:
    """
    As `quantidade` imagens mais novas obtidas depois de `desde`, em ordem
    cronologica: arquivos finais na pasta de downloads e copias que o vigia
    capturou dos .tmp. Espera ate' `espera_max` segundos.
    """
    limite = time.time() + espera_max
    while True:
        achados = _candidatos(desde, capturados)
        if len(achados) >= quantidade or time.time() >= limite:
            break
        time.sleep(1.0)
    if len(achados) < quantidade:
        raise ForgeError(
            f"Esperava {quantidade} imagem(ns) nova(s) depois da preparacao, mas achei "
            f"{len(achados)} (pasta {config.downloads_dir()}). Clique em 'Baixar' na imagem "
            "do Gemini (menu '⋯'); o arquivo e' capturado mesmo com a janela 'Salvar como' "
            "aberta, desde que o vigia esteja ligado (prepare_* o liga; na linha de comando, "
            "rode `cli.py vigiar <job_id>` antes de clicar). Ou informe os caminhos em `paths`. "
            "Se o navegador salva em outra pasta, defina SPRITE_FORGE_DOWNLOADS."
        )
    return achados[-quantidade:]
