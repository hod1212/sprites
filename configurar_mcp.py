"""
Gera a configuracao para conectar uma IA a esta ferramenta via MCP.

  - Grava .mcp.json nesta pasta: o Claude Code oferece o servidor sozinho ao
    abrir o projeto aqui.
  - Mostra o comando para registrar no Claude Code em qualquer pasta e o
    trecho para o Claude Desktop (ou outro cliente MCP).

Nao altera nenhuma configuracao global: isso fica a seu criterio.
Rode com o Python do ambiente da ferramenta:  .venv/Scripts/python configurar_mcp.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
NOME = "ro-sprite-forge"


def main() -> None:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    python = Path(sys.executable).resolve()
    server = RAIZ / "server.py"
    entrada = {"command": str(python), "args": [str(server)]}
    config = {"mcpServers": {NOME: entrada}}

    (RAIZ / ".mcp.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    if sys.platform == "win32":
        desktop = r"%APPDATA%\Claude\claude_desktop_config.json"
    elif sys.platform == "darwin":
        desktop = "~/Library/Application Support/Claude/claude_desktop_config.json"
    else:
        desktop = "~/.config/Claude/claude_desktop_config.json"

    print(f"""
==============================================================
 Conexao MCP pronta: {NOME}
==============================================================

1) Claude Code NESTA pasta: ja foi criado o arquivo .mcp.json.
   Abra o Claude Code aqui e aprove o servidor "{NOME}".

2) Claude Code em QUALQUER pasta: rode uma vez

   claude mcp add --scope user {NOME} -- "{python}" "{server}"

3) Claude Desktop ou outro cliente MCP: acrescente em
   {desktop}
   dentro de "mcpServers":

   "{NOME}": {json.dumps(entrada, indent=2).replace(chr(10), chr(10) + "   ")}

Depois, peca a IA (com o navegador conectado e o Gemini logado):
  "Use o ro-sprite-forge: busque o Cavaleiro, estilize em Dark Fantasy
   grau 7 no Gemini e anime um ataque de corte com 6 quadros."
""")


if __name__ == "__main__":
    main()
