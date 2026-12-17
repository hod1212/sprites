"""
Roteiro para a IA operar o Gemini pelo PROPRIO navegador (ex.: Claude in
Chrome), ja logado na conta do usuario. A ferramenta nao fala com o Gemini:
ela prepara a imagem e o prompt, e a IA faz o trabalho mecanico na pagina.

A interface do gemini.google.com muda com frequencia, entao o roteiro descreve
o QUE fazer e da' alternativas, em vez de depender de seletores fixos.
"""

from __future__ import annotations

from pathlib import Path

GEMINI_URL = "https://gemini.google.com/app"

REGRAS_GERAIS = [
    "Use o navegador que ja esta logado no Gemini do usuario. Verificacao humana "
    "(CAPTCHA, 'Confirme que e' humano' do Cloudflare), login e aceite de termos "
    "sao SEMPRE do usuario: voce nao os resolve, nem com autorizacao previa. "
    "Quando aparecerem, avise o usuario em UMA frase (qual pagina e o que "
    "clicar), espere e confira a pagina a cada ~10 s; assim que ela liberar, "
    "continue o fluxo sozinho, sem pedir nova confirmacao.",
    "Para anexar arquivos, NAO clique no botao de upload (ele abre o seletor de "
    "arquivos do sistema, que voce nao controla). O Gemini tem inputs ocultos "
    "(class 'hidden-file-input'); use o de accept=\"image/*,video/*\" (ex.: find "
    "'type=\"file\"' e escolha o do meio) com a ferramenta de upload de arquivo do "
    "seu navegador e o caminho absoluto informado. A miniatura aparece na caixa "
    "de mensagem. Se nao houver input nenhum, peca ao usuario para arrastar o "
    "arquivo para o chat.",
    "Depois de abrir uma conversa nova, espere a pagina carregar por completo "
    "(a barra lateral com a lista de conversas aparece) antes de anexar: anexo "
    "enviado antes disso se perde. A miniatura do anexo leva de 3 a 10 s para "
    "surgir na caixa de mensagem; so' digite o prompt depois dela.",
    "Cole o prompt EXATAMENTE como foi entregue, sem resumir nem traduzir.",
    "Envie com Enter e confira se a geracao comecou (o botao de enviar vira "
    "'parar'). NAO clique nesse botao depois do Enter: se a geracao ja comecou, "
    "o clique a interrompe ('Voce interrompeu a resposta').",
    "Para baixar o resultado: passe o mouse sobre a imagem gerada, abra o menu "
    "'⋯' no canto superior direito dela e clique em 'Baixar' (o Gemini avisa "
    "'Fazendo o download no tamanho original…'). Nao use captura de tela nem "
    "'Copiar': perdem resolucao ou nao chegam ao disco.",
    "Se o navegador abrir uma janela 'Salvar como' (o navegador embutido do app "
    "do Claude faz isso a cada download; o Chrome normalmente nao), NAO peca ao "
    "usuario para salvar: enquanto a janela espera, o navegador ja gravou a imagem "
    "inteira numa pasta temporaria (a downloads-under-way do app, ou "
    "Downloads\\<guid>.tmp em versoes antigas), e o vigia de downloads (ligado por "
    "prepare_restyle/prepare_animation; na linha de comando, `cli.py vigiar "
    "<job_id>` em segundo plano ANTES de clicar) copia esse arquivo. Chame "
    "import_gemini_result e, depois, avise o usuario em uma frase que ele pode "
    "cancelar a janela 'Salvar como'.",
    "Se o Gemini responder so' com texto, ou recusar, envie: 'Gere a imagem agora, "
    "sem explicacoes.' Se continuar recusando, ajuste o estilo ou as instrucoes "
    "extras e prepare de novo.",
]


def steps_single(job_id: str, arquivo: Path, prompt_file: Path, nova_conversa: bool = True) -> list[str]:
    """Passo a passo para uma geracao (reestilizar ou prancha de animacao)."""
    passos = [
        f"Abra {GEMINI_URL} " + ("em uma conversa NOVA." if nova_conversa else "(pode ser a mesma conversa do personagem)."),
        "Se o seletor de ferramentas oferecer 'Criar imagem' / 'Create image', ative-o.",
        f"Anexe o arquivo: {arquivo}",
        f"Cole o prompt (campo `prompt` desta resposta; copia em {prompt_file}) e envie.",
        "Espere a imagem aparecer (10 a 90 s).",
        "Baixe a imagem em tamanho original: menu '⋯' da imagem -> 'Baixar'.",
        f"Chame import_gemini_result(job_id=\"{job_id}\") — a imagem e' encontrada "
        "sozinha (arquivo em Downloads ou copia que o vigia fez do download "
        "pendente, mesmo com a janela 'Salvar como' aberta). Depois, avise o "
        "usuario que ele pode cancelar essa janela.",
        "Confira a previa devolvida. Se nao ficou bom, gere de novo no Gemini "
        "(ou prepare de novo com outros parametros) e importe outra vez.",
    ]
    return passos


def steps_multi(job_id: str, arquivo: Path, prompt_files: list[Path]) -> list[str]:
    """Passo a passo para o metodo quadro a quadro (um prompt por pose)."""
    n = len(prompt_files)
    return [
        f"Abra {GEMINI_URL} em uma conversa NOVA e, se houver, ative 'Criar imagem'.",
        f"Para cada um dos {n} prompts, NA ORDEM (lista `prompts`; copias em "
        f"{prompt_files[0].parent}): anexe de novo o arquivo {arquivo}, cole o "
        "prompt, envie, espere a imagem e baixe-a em tamanho original.",
        "Baixe exatamente uma imagem por prompt, na ordem — a ordem dos downloads "
        "vira a ordem dos quadros.",
        f"Depois do ultimo download, chame import_gemini_result(job_id=\"{job_id}\").",
    ]


def manual_sprite_steps(page_url: str, image_url: str = "") -> list[str]:
    """Plano B quando o Spriters Resource barra o acesso automatico."""
    passos = [
        f"Abra a pagina do sprite no navegador: {page_url}",
        "Se aparecer a verificacao do Cloudflare ('Confirme que e' humano'), peca ao "
        "usuario para concluir (voce nao a resolve), espere a pagina liberar e siga.",
        "Baixe a imagem inteira (botao de download da pagina, ou abra a imagem grande "
        "e salve).",
        "Chame import_sprite() sem argumentos — a imagem mais recente da pasta "
        "Downloads e' usada — ou passe o caminho em `path`.",
    ]
    if image_url:
        passos.insert(1, f"(Link provavel da imagem inteira: {image_url})")
    return passos


GUIDE = """\
RO Sprite Forge — busca sprites de Ragnarok Online (RagnaPlace e Spriters
Resource) e os transforma no Gemini (gemini.google.com) usando o SEU
navegador, ja logado.
Nao ha chave de API: voce faz o trabalho mecanico na pagina do Gemini.

FLUXO
 1. search_sprites(query)             -> escolha um asset_id (PT ou EN: "algoz", "knight feminino");
                                         prefira "rp:<id>" (RagnaPlace)
 2. get_sprite(asset_id, direction)    -> cria um job; devolve o mapa numerado dos quadros
    (ou import_sprite(path) para um PNG local / baixado manualmente)
 3. prepare_restyle(job_id, style, intensity, frame?)
    -> arquivo + prompt; siga os passos no Gemini e baixe a imagem gerada
 4. import_gemini_result(job_id)       -> personagem limpo, sem fundo (character.png)
 5. prepare_animation(job_id, action, n_frames, method="prancha")
    -> prancha com o personagem repetido + prompt; gere no Gemini e baixe
 6. import_gemini_result(job_id)       -> quadros, folha de sprites, GIF e ZIP
 list_options() mostra estilos, graus 1-10 e acoes; job_status() mostra os jobs.

REGRAS NO NAVEGADOR
""" + "\n".join(f" - {r}" for r in REGRAS_GERAIS) + """

AVISO: os sprites originais pertencem a Gravity Co., Ltd. Uso para estudo.
"""
