"""O servidor MCP registra as ferramentas e responde como um cliente veria."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import anyio

from sprite_forge.mcp_server import ToolError, mcp

ESPERADAS = {
    "search_sprites", "get_sprite", "import_sprite", "prepare_restyle",
    "prepare_animation", "import_gemini_result", "job_status", "list_options",
}
RAIZ = Path(__file__).resolve().parent.parent


class McpTest(unittest.TestCase):
    def test_ferramentas_registradas_com_descricao(self):
        tools = anyio.run(mcp.list_tools)
        self.assertEqual({t.name for t in tools}, ESPERADAS)
        for t in tools:
            self.assertTrue((t.description or "").strip(), t.name)

    def test_chamada_ok(self):
        ok = anyio.run(mcp.call_tool, "list_options", {})
        blocos = getattr(ok, "content", ok)
        if isinstance(blocos, tuple):  # mcp 1.x devolve (conteudo, estruturado)
            blocos = blocos[0]
        dados = json.loads(blocos[0].text)
        self.assertEqual(len(dados["acoes"]), 16)

    def test_erro_chega_com_a_explicacao(self):
        with self.assertRaises(ToolError) as ctx:
            anyio.run(mcp.call_tool, "job_status", {"job_id": "../x"})
        self.assertIn("job_id invalido", str(ctx.exception))

    def test_servidor_stdio_responde_initialize(self):
        """Sobe o server.py de verdade e faz o aperto de mao do protocolo."""
        req = {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "teste", "version": "0"}},
        }
        proc = subprocess.run(
            [sys.executable, str(RAIZ / "server.py")],
            input=json.dumps(req) + "\n", capture_output=True, text=True,
            encoding="utf-8", timeout=60,
        )
        primeira = proc.stdout.strip().splitlines()[0]
        resp = json.loads(primeira)
        self.assertEqual(resp["id"], 1)
        self.assertIn("RO Sprite Forge", resp["result"].get("instructions", ""))


if __name__ == "__main__":
    unittest.main()
