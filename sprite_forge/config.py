"""
Pastas usadas pela ferramenta.

Tudo e' lido de variaveis de ambiente NA HORA da chamada (e nao na importacao
do modulo), para que testes e clientes MCP possam redirecionar as pastas sem
reiniciar o processo.

  SPRITE_FORGE_DATA       indice do site + sprites baixados   (padrao: <projeto>/data)
  SPRITE_FORGE_OUTPUT     trabalhos (jobs) e resultados       (padrao: <projeto>/output)
  SPRITE_FORGE_DOWNLOADS  pasta onde o NAVEGADOR salva os
                          downloads (imagens geradas no
                          Gemini)                             (padrao: Downloads do usuario)
  SPRITE_FORGE_PENDING_DIRS  pastas onde o navegador do app do
                          Claude guarda o download enquanto a
                          janela "Salvar como" espera, separadas
                          por os.pathsep                      (padrao: <dados do app>/downloads-under-way)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent


def _env_path(name: str, default: Path) -> Path:
    value = (os.environ.get(name) or "").strip()
    return Path(value).expanduser().resolve() if value else default


def data_dir() -> Path:
    return _env_path("SPRITE_FORGE_DATA", PROJECT_DIR / "data")


def output_dir() -> Path:
    return _env_path("SPRITE_FORGE_OUTPUT", PROJECT_DIR / "output")


def downloads_dir() -> Path:
    return _env_path("SPRITE_FORGE_DOWNLOADS", _default_downloads())


def _default_downloads() -> Path:
    """
    Pasta de Downloads do usuario.

    No Windows ela pode ter sido movida (ex.: para D:\\Downloads); o caminho
    real fica no registro, em "User Shell Folders". Se nada der certo, usa
    ~/Downloads.
    """
    if sys.platform == "win32":
        try:
            import winreg

            chave = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chave) as k:
                valor, _ = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")
            caminho = Path(os.path.expandvars(valor))
            if caminho.is_dir():
                return caminho
        except OSError:
            pass
    return Path.home() / "Downloads"


def pending_download_dirs() -> list[Path]:
    """
    Onde o navegador embutido do app do Claude grava um download enquanto a
    janela "Salvar como" esta aberta. Em 2026-12-17 (Windows) era
    %APPDATA%\\Claude\\downloads-under-way\\<n>\\<guid>, sem extensao.
    """
    valor = (os.environ.get("SPRITE_FORGE_PENDING_DIRS") or "").strip()
    if valor:
        return [Path(v).expanduser() for v in valor.split(os.pathsep) if v.strip()]
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return [base / "Claude" / "downloads-under-way"]
