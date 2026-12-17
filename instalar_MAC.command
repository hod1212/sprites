#!/bin/bash
# RO Sprite Forge - instalador (Mac/Linux): prepara o ambiente e gera a
# configuracao MCP para a sua IA.
cd "$(dirname "$0")" || exit 1

echo "=============================================================="
echo "  RO SPRITE FORGE - instalador (Mac/Linux)"
echo "=============================================================="

PYCMD=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    PYCMD="$c"; break
  fi
done
if [ -z "$PYCMD" ]; then
  echo "Python 3.10+ nao encontrado. Instale em https://www.python.org/downloads/"
  open "https://www.python.org/downloads/" 2>/dev/null
  read -r -p "Pressione Enter para sair..."
  exit 1
fi

set -e
if [ ! -x ".venv/bin/python" ]; then
  echo "[1/4] Criando o ambiente isolado (.venv)..."
  "$PYCMD" -m venv .venv
fi
echo "[2/4] Instalando dependencias..."
.venv/bin/python -m pip install --disable-pip-version-check -q --upgrade pip
.venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
echo "[3/4] Instalando o Chromium do Playwright (opcional)..."
.venv/bin/python -m playwright install chromium || echo "     Aviso: falhou, mas a ferramenta funciona sem ele."
echo "[4/4] Gerando a configuracao MCP..."
.venv/bin/python configurar_mcp.py
read -r -p "Pressione Enter para sair..."
