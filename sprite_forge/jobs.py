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

import json
import re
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

def _imagens_recentes(pasta: Path, desde: float) -> list[Path]:
    if not pasta.is_dir():
        return []
    achados = []
    for p in pasta.iterdir():
        try:
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS and p.stat().st_mtime >= desde:
                achados.append(p)
        except OSError:
            continue
    return sorted(achados, key=lambda p: p.stat().st_mtime)


def find_downloaded_images(desde: float, quantidade: int = 1, espera_max: float = 90.0) -> list[Path]:
    """
    As `quantidade` imagens mais novas salvas na pasta de downloads depois de
    `desde` (timestamp), em ordem cronologica. Espera ate' `espera_max`
    segundos por downloads que ainda estejam terminando.
    """
    pasta = config.downloads_dir()
    limite = time.time() + espera_max
    while True:
        achados = _imagens_recentes(pasta, desde - 2)
        if len(achados) >= quantidade or time.time() >= limite:
            break
        time.sleep(1.0)
    if len(achados) < quantidade:
        raise ForgeError(
            f"Esperava {quantidade} imagem(ns) nova(s) em {pasta} depois da preparacao, "
            f"mas achei {len(achados)}. Confirme que o download do Gemini terminou "
            "(botao de baixar a imagem em tamanho original) ou informe os caminhos "
            "dos arquivos no parametro `paths`. Se o navegador salva em outra pasta, "
            "defina a variavel de ambiente SPRITE_FORGE_DOWNLOADS."
        )
    # Arquivo ainda sendo gravado? Espera o tamanho estabilizar.
    escolhidos = achados[-quantidade:]
    for p in escolhidos:
        anterior = -1
        for _ in range(10):
            tamanho = p.stat().st_size
            if tamanho > 0 and tamanho == anterior:
                break
            anterior = tamanho
            time.sleep(0.3)
    return escolhidos
