"""
Servidor MCP (Model Context Protocol): e' por aqui que a IA se conecta.

Funciona com o SDK `mcp` 1.x (FastMCP) e 2.x (MCPServer). Todo o trabalho
pesado roda numa thread separada: alem de nao travar o servidor, isso e'
obrigatorio para o Playwright, cuja API sincrona nao roda dentro do loop
asyncio.
"""

from __future__ import annotations

import functools

import anyio

try:  # mcp >= 2.0
    from mcp.server.mcpserver import Image as _Image
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp import Image as _Image
    from mcp.server.fastmcp.exceptions import ToolError

from . import workflow
from .gemini_web import GUIDE
from .jobs import ForgeError

mcp = _Server("ro-sprite-forge", instructions=GUIDE)


async def _run(fn, *args, **kwargs):
    try:
        resultado = await anyio.to_thread.run_sync(functools.partial(fn, *args, **kwargs))
    except ForgeError as exc:
        raise ToolError(str(exc)) from exc
    except Exception as exc:
        # Ferramenta local e sem segredos: a mensagem real ajuda a IA a se corrigir.
        raise ToolError(f"{type(exc).__name__}: {exc}") from exc
    dados, previa = resultado if isinstance(resultado, tuple) else (resultado, None)
    saida: list = [workflow.to_json(dados)]
    if previa:
        saida.append(_Image(data=previa, format="png"))
    return saida


@mcp.tool()
async def search_sprites(query: str, limit: int = 10, refresh_index: bool = False):
    """
    Busca sprites de Ragnarok Online. Aceita portugues (nomes do bRO:
    "cavaleiro", "algoz", "arquimago", "cavaleiro feminino", "poring") ou
    ingles. Fontes: RagnaPlace (asset_id "rp:<id>", preferivel: quadros
    separados, fundo transparente, sem verificacao humana) e Spriters
    Resource (asset_id numerico, folhas inteiras, indice em cache).
    """
    return await _run(workflow.search_sprites, query, limit, refresh_index)


@mcp.tool()
async def get_sprite(asset_id: str, direction: str = "SW", motions: list[str] | None = None):
    """
    Baixa o sprite e cria um job. Devolve job_id e o MAPA NUMERADO dos quadros
    (imagem) para escolher `frame` nas etapas seguintes.
    RagnaPlace ("rp:7" = Knight; "rp:7:f" = versao feminina; qualquer ID de
    ragnaplace.com/pt/ro/sprite/<id>): monta uma folha com uma linha por
    movimento. direction: S, SW, W, NW, N, NE, E ou SE. motions (opcional):
    parado, andar, sentado, pegar, prontidao, ataque, dano, morto, ataque2,
    ataque3, conjurar (monstros: parado, andar, ataque, dano, morto).
    Spriters Resource (ID numerico): se o site barrar, o erro traz o passo a
    passo para baixar pelo navegador e usar import_sprite.
    """
    return await _run(workflow.get_sprite, asset_id, direction, motions)


@mcp.tool()
async def import_sprite(path: str | None = None, name: str = ""):
    """
    Cria um job a partir de uma imagem local (PNG/JPG/GIF/BMP/WEBP). Sem `path`,
    usa a imagem mais recente da pasta Downloads (ultimos 30 min) — util depois
    de baixar um sprite manualmente pelo navegador.
    """
    return await _run(workflow.import_sprite, path, name)


@mcp.tool()
async def prepare_restyle(
    job_id: str,
    style: str = "Dark Fantasy",
    intensity: int = 7,
    frame: int | None = None,
    custom_style: str = "",
    extra_instructions: str = "",
):
    """
    ETAPA 1. Prepara a reestilizacao no Gemini: grava a imagem de entrada e
    devolve o PROMPT e os passos para executar no gemini.google.com pelo seu
    navegador. style: um dos estilos de list_options (ou custom_style livre).
    intensity: 1 (quase identico) a 10 (personagem novo, so' a pose fica).
    frame: numero do mapa para usar um quadro so'; omita para a folha inteira.
    Depois de baixar a imagem gerada, chame import_gemini_result(job_id).
    """
    return await _run(
        workflow.prepare_restyle, job_id, style, intensity, frame, custom_style, extra_instructions
    )


@mcp.tool()
async def prepare_animation(
    job_id: str | None = None,
    action: str = "Parado (idle)",
    n_frames: int | None = None,
    method: str = "prancha",
    custom_action: str = "",
    extra_instructions: str = "",
    image_path: str | None = None,
    frame: int | None = None,
):
    """
    ETAPA 2. Prepara uma animacao do personagem do job (o da Etapa 1), de um
    quadro do sprite original (frame) ou de uma imagem pronta (image_path).
    action: uma das 16 acoes de list_options (ou custom_action livre).
    n_frames: 1-8 (padrao: o ideal da acao).
    method: "prancha" (recomendado: UMA geracao com o personagem repetido em
    grade, fatiamento exato) ou "quadros" (um prompt por pose, N downloads).
    Devolve arquivo + prompt(s) + passos no Gemini; depois chame
    import_gemini_result(job_id).
    """
    return await _run(
        workflow.prepare_animation, job_id, action, n_frames, method,
        custom_action, extra_instructions, image_path, frame,
    )


@mcp.tool()
async def import_gemini_result(
    job_id: str,
    paths: list[str] | None = None,
    ms_per_frame: int = 140,
    columns: int = 0,
    keep_enclosed_white: bool = False,
):
    """
    Importa a(s) imagem(ns) baixada(s) do Gemini para a etapa pendente do job.
    Sem `paths`, pega automaticamente os downloads feitos depois da preparacao.
    Etapa 1 -> character.png limpo (sem fundo). Etapa 2 -> quadros, folha de
    sprites em grade, GIF e ZIP. Devolve uma previa para voce conferir.
    keep_enclosed_white=True preserva areas brancas fechadas do personagem.
    """
    return await _run(
        workflow.import_gemini_result, job_id, paths, ms_per_frame, columns, keep_enclosed_white
    )


@mcp.tool()
async def job_status(job_id: str | None = None):
    """Estado de um job (arquivos, etapa pendente, animacoes). Sem job_id, lista os recentes."""
    return await _run(workflow.job_status, job_id)


@mcp.tool()
async def list_options():
    """Estilos (13), graus de alteracao (1-10) e acoes de animacao (16) disponiveis."""
    return await _run(workflow.list_options)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
