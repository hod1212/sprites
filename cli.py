"""
Linha de comando: as mesmas operacoes do servidor MCP, com saida em JSON.
Util para testar e para IAs que so' tem acesso ao terminal.

    python cli.py buscar "algoz"
    python cli.py baixar rp:7
    python cli.py estilizar <job_id> --estilo "Dark Fantasy" --grau 7 --quadro 0
    python cli.py vigiar <job_id> &          # em segundo plano, antes de clicar em Baixar
    python cli.py importar-resultado <job_id>
    python cli.py animar <job_id> --acao "Andar" --quadros 4
    python cli.py importar-resultado <job_id>
"""

from __future__ import annotations

import argparse
import sys

from sprite_forge import workflow
from sprite_forge.gemini_web import GUIDE
from sprite_forge.jobs import ForgeError


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cli.py", description="RO Sprite Forge (linha de comando)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("buscar", help="busca sprites no indice")
    s.add_argument("consulta")
    s.add_argument("--limite", type=int, default=10)
    s.add_argument("--reindexar", action="store_true")

    s = sub.add_parser("baixar", help="baixa um sprite e cria um job (rp:<id> = RagnaPlace)")
    s.add_argument("asset_id")
    s.add_argument("--direcao", default="SW")
    s.add_argument("--movimentos", nargs="*")

    s = sub.add_parser("importar-sprite", help="cria um job a partir de uma imagem local")
    s.add_argument("caminho", nargs="?")
    s.add_argument("--nome", default="")

    s = sub.add_parser("estilizar", help="prepara a Etapa 1 (reestilizar no Gemini)")
    s.add_argument("job_id")
    s.add_argument("--estilo", default="Dark Fantasy")
    s.add_argument("--grau", type=int, default=7)
    s.add_argument("--quadro", type=int)
    s.add_argument("--estilo-livre", default="")
    s.add_argument("--extra", default="")

    s = sub.add_parser("animar", help="prepara a Etapa 2 (animar no Gemini)")
    s.add_argument("job_id", nargs="?")
    s.add_argument("--acao", default="Parado (idle)")
    s.add_argument("--quadros", type=int)
    s.add_argument("--metodo", default="prancha", choices=["prancha", "quadros"])
    s.add_argument("--acao-livre", default="")
    s.add_argument("--extra", default="")
    s.add_argument("--imagem")
    s.add_argument("--quadro", type=int)

    s = sub.add_parser("importar-resultado", help="importa a imagem baixada do Gemini")
    s.add_argument("job_id")
    s.add_argument("caminhos", nargs="*")
    s.add_argument("--ms", type=int, default=140)
    s.add_argument("--colunas", type=int, default=0)
    s.add_argument("--manter-branco", action="store_true")

    s = sub.add_parser("vigiar", help="captura o .tmp do download do Gemini (rode em segundo plano antes de clicar em Baixar)")
    s.add_argument("job_id")
    s.add_argument("--segundos", type=int, default=300)

    s = sub.add_parser("status", help="estado de um job (ou lista os recentes)")
    s.add_argument("job_id", nargs="?")

    sub.add_parser("opcoes", help="estilos, graus e acoes")
    sub.add_parser("guia", help="roteiro completo para a IA")
    sub.add_parser("servidor", help="inicia o servidor MCP (stdio)")
    return p


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    a = _parser().parse_args(argv)

    if a.cmd == "servidor":
        from sprite_forge.mcp_server import main as serve

        serve()
        return 0
    if a.cmd == "vigiar":
        import time

        from sprite_forge.jobs import DownloadWatcher, capture_dir, load_job

        try:
            job = load_job(a.job_id)
        except ForgeError as exc:
            print(f"ERRO: {exc}", file=sys.stderr)
            return 1
        desde = (job.meta.get("pending") or {}).get("prepared_at") or time.time()
        vigia = DownloadWatcher(capture_dir(job), desde, duracao=a.segundos)
        print(f"Vigiando downloads por {a.segundos}s -> {capture_dir(job)}", flush=True)
        vigia.run()
        print("Fim da vigia.")
        return 0
    if a.cmd == "guia":
        print(GUIDE)
        return 0

    acoes = {
        "buscar": lambda: workflow.search_sprites(a.consulta, a.limite, a.reindexar),
        "baixar": lambda: workflow.get_sprite(a.asset_id, a.direcao, a.movimentos or None),
        "importar-sprite": lambda: workflow.import_sprite(a.caminho, a.nome),
        "estilizar": lambda: workflow.prepare_restyle(
            a.job_id, a.estilo, a.grau, a.quadro, a.estilo_livre, a.extra),
        "animar": lambda: workflow.prepare_animation(
            a.job_id, a.acao, a.quadros, a.metodo, a.acao_livre, a.extra, a.imagem, a.quadro),
        "importar-resultado": lambda: workflow.import_gemini_result(
            a.job_id, a.caminhos or None, a.ms, a.colunas, a.manter_branco),
        "status": lambda: workflow.job_status(a.job_id),
        "opcoes": workflow.list_options,
    }
    try:
        resultado = acoes[a.cmd]()
    except ForgeError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    dados = resultado[0] if isinstance(resultado, tuple) else resultado
    print(workflow.to_json(dados))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
