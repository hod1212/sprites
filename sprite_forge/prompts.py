"""
Textos enviados ao Gemini (gemini.google.com): estilos, graus de alteracao,
coreografias de animacao e os modelos de prompt.

Nao ha API: estes prompts sao COLADOS pela IA no chat do Gemini, junto com a
imagem preparada pela ferramenta. Por isso nao existe temperatura nem outro
parametro de modelo — o que controla o resultado e' o texto.
"""

from __future__ import annotations

import math

from .keywords import normalize

# ---------------------------------------------------------------------------
# Filtros / estilos pre-definidos
# ---------------------------------------------------------------------------

FILTERS: dict[str, str] = {
    "Dark Fantasy": (
        "dark fantasy sombrio: armaduras negras com detalhes gastos, couro "
        "escuro, metal fosco com arranhoes, paleta dessaturada de cinzas, "
        "roxos profundos e vermelho sangue, leve nevoa e iluminacao dramatica "
        "de baixo contraste"
    ),
    "Sci-Fi / Cyberpunk": (
        "cyberpunk futurista: trajes tecnologicos com placas de armadura "
        "sintetica, luzes de neon ciano e magenta embutidas, visores "
        "holograficos, cabos e circuitos aparentes, paleta escura com "
        "acentos neon vibrantes"
    ),
    "Cel Shading": (
        "cel shading estilo anime moderno: contornos pretos limpos e "
        "uniformes, blocos de cor chapados com no maximo dois niveis de "
        "sombra bem definidos, cores saturadas e luminosas, visual de "
        "desenho animado de alta producao"
    ),
    "Pixel Art HD": (
        "pixel art de alta definicao (estilo hi-bit moderno): resolucao de "
        "pixels maior que o original, dithering sutil, paleta rica e "
        "harmonica, sombreamento detalhado pixel a pixel, acabamento "
        "refinado como jogos indie premiados"
    ),
    "Gothic": (
        "gotico vitoriano: vestes longas escuras com rendas e brocados, "
        "detalhes em prata envelhecida, cruzes e filigranas ornamentais, "
        "paleta de pretos, bordos e cinza-perola, atmosfera melancolica"
    ),
    "Steampunk": (
        "steampunk: engrenagens de latao, tubos de cobre e vapor, couro "
        "envelhecido com fivelas, oculos de aviador, paleta de marrons, "
        "bronze e verde-petroleo"
    ),
    "Aquarela": (
        "pintura em aquarela: bordas suaves com sangramento de tinta, "
        "texturas de papel, cores translucidas em camadas, contorno fino a "
        "nanquim, estilo de ilustracao de livro de fantasia"
    ),
    "Pixel Art Retrô 16-bit": (
        "pixel art retro autentica de console 16-bit (era SNES/Mega Drive): "
        "paleta reduzida e limitada, pixels grandes e visiveis, sombreamento "
        "em poucos tons chapados, contorno escuro definido, sem anti-aliasing, "
        "estetica de JRPG classico dos anos 90"
    ),
    "Realismo Pintado": (
        "ilustracao realista pintada a oleo digital: materiais com textura "
        "convincente (metal escovado, couro trabalhado, tecido com dobras "
        "reais), volumetria e iluminacao coerente, pinceladas visiveis, "
        "acabamento de arte conceitual de RPG premium"
    ),
    "Chibi Kawaii": (
        "estilo chibi fofo japones: proporcoes exageradas com cabeca grande e "
        "corpo pequeno, tracos arredondados e macios, cores pastel vibrantes, "
        "olhos grandes e expressivos, visual adoravel de mascote"
    ),
    "Elemental Fogo": (
        "tematica elemental de fogo e magma: armadura incandescente com veios "
        "de lava brilhante, brasas e fagulhas suspensas, tecidos que parecem "
        "chama viva, paleta de laranjas, vermelhos e amarelos incandescentes "
        "sobre metal escurecido pelo calor"
    ),
    "Elemental Gelo": (
        "tematica elemental de gelo: armadura cristalina translucida com "
        "arestas de gelo, mantos brancos com detalhes prateados, cristais "
        "geometricos e vapor frio, paleta de ciano, branco e azul profundo "
        "com brilho glacial"
    ),
    "Sacro / Divino": (
        "estetica sacra e divina: armadura dourada polida com gravacoes "
        "sagradas, panos brancos imaculados, halos e ornamentos angelicais, "
        "luz radiante suave, paleta de dourado, marfim e azul celeste"
    ),
}

# Emoji + explicacao curta para a interface (ordem de exibicao no seletor).
FILTER_UI: dict[str, tuple[str, str]] = {
    "Dark Fantasy": ("🌑", "Sombrio e pesado — armaduras negras, paleta dessaturada, ar de RPG brutal."),
    "Sci-Fi / Cyberpunk": ("🤖", "Futurista — placas sintéticas, neon ciano/magenta e circuitos à vista."),
    "Cel Shading": ("🎬", "Anime moderno — contornos limpos e cores chapadas de animação."),
    "Pixel Art HD": ("🧩", "Pixel art refinada — mais detalhe e paleta rica, estilo indie premiado."),
    "Pixel Art Retrô 16-bit": ("🕹️", "Nostálgico — pixels grandes e paleta limitada de SNES/Mega Drive."),
    "Gothic": ("🕯️", "Gótico vitoriano — rendas, prata envelhecida e melancolia."),
    "Steampunk": ("⚙️", "Engrenagens de latão, vapor, couro e óculos de aviador."),
    "Aquarela": ("🎨", "Pintura suave — tinta que sangra no papel, ar de livro ilustrado."),
    "Realismo Pintado": ("🖼️", "Arte conceitual — materiais realistas e pinceladas visíveis."),
    "Chibi Kawaii": ("🧸", "Fofo — cabeça grande, traços redondos e cores pastel."),
    "Elemental Fogo": ("🔥", "Incandescente — veios de lava, brasas e metal aquecido."),
    "Elemental Gelo": ("❄️", "Glacial — cristais translúcidos, prata e azul profundo."),
    "Sacro / Divino": ("✨", "Divino — ouro polido, panos brancos e luz radiante."),
}


def resolve_style(name: str) -> str | None:
    """Acha o filtro pelo nome, ignorando maiusculas, acentos e emoji."""
    return _resolve(name, FILTERS)


def _resolve(name: str, opcoes) -> str | None:
    alvo = normalize(name or "")
    if not alvo:
        return None
    for nome in opcoes:
        if normalize(nome) == alvo:
            return nome
    for nome in opcoes:
        n = normalize(nome)
        if alvo in n or n in alvo:
            return nome
    return None


# ---------------------------------------------------------------------------
# Intensidade da alteracao (escala 1 a 10)
# ---------------------------------------------------------------------------
#
# O grau de alteracao e' controlado pela INSTRUCAO: cada nivel tem seu proprio
# texto de regra, colado no prompt.

INTENSITY_LEVELS: dict[int, dict] = {
    1: {
        "rotulo": "Praticamente idêntico",
        "descricao": "Só um leve tratamento de cor. O sprite continua o mesmo.",
        "regra": (
            "PRESERVE o design original quase por completo. Mantenha exatamente "
            "as mesmas roupas, a mesma armadura, a mesma arma, o mesmo cabelo e "
            "os mesmos acessorios. Faca APENAS um leve ajuste de paleta e de "
            "acabamento na direcao do estilo indicado — como se fosse uma "
            "correcao de cor sutil. O resultado deve ser reconhecido de imediato "
            "como o MESMO personagem da imagem original."
        ),
    },
    2: {
        "rotulo": "Retoque leve",
        "descricao": "Mesmo personagem, com acabamento e sombreamento melhores.",
        "regra": (
            "PRESERVE o design original. Mantenha as mesmas pecas de roupa, "
            "armadura, arma e cabelo, sem trocar nenhuma delas. Refine o "
            "sombreamento, o contraste e pequenos detalhes de textura na direcao "
            "do estilo indicado. O personagem deve continuar claramente o mesmo."
        ),
    },
    3: {
        "rotulo": "Ajuste sutil",
        "descricao": "Mesmas peças de equipamento, cores puxadas para o estilo.",
        "regra": (
            "Mantenha o design original claramente reconhecivel: as mesmas pecas "
            "de equipamento e a mesma arma. Ajuste as cores, os materiais e o "
            "sombreamento na direcao do estilo indicado, sem substituir nenhuma "
            "peca por outra diferente."
        ),
    },
    4: {
        "rotulo": "Reestilização branda",
        "descricao": "Mesmo equipamento, materiais e ornamentos repaginados.",
        "regra": (
            "Mantenha o tipo de cada peca de equipamento (mesma categoria de "
            "armadura, mesmo tipo de arma) e a identidade geral do personagem. "
            "Repagine os materiais, as cores e os ornamentos no estilo indicado. "
            "Alguem que conheca o sprite original deve reconhece-lo na hora."
        ),
    },
    5: {
        "rotulo": "Equilibrado",
        "descricao": "Silhueta e tipo de equipamento preservados, visual novo.",
        "regra": (
            "Mantenha a silhueta e o tipo de equipamento (se usa armadura "
            "pesada, continua com armadura pesada; se usa manto, continua com "
            "manto). Reimagine materiais, cores, texturas e detalhes no estilo "
            "indicado. O resultado deve parecer uma versao alternativa do mesmo "
            "personagem."
        ),
    },
    6: {
        "rotulo": "Reimaginação moderada",
        "descricao": "Mesma classe e silhueta, roupas e cores redesenhadas.",
        "regra": (
            "Mantenha a pose, as proporcoes, a silhueta e a classe do "
            "personagem. Redesenhe as roupas, a armadura, as cores e os detalhes "
            "no estilo indicado. O resultado deve ser um personagem novo, mas da "
            "mesma classe e com a mesma presenca visual."
        ),
    },
    7: {
        "rotulo": "Reimaginação forte",
        "descricao": "Só pose e proporções se mantêm; o resto é novo.",
        "regra": (
            "Mantenha estritamente a MESMA pose, as proporcoes e a silhueta "
            "geral. Reimagine COMPLETAMENTE as roupas, a armadura, as cores e os "
            "detalhes no estilo indicado. O design final deve ser claramente "
            "diferente do original em identidade visual, ainda que reconhecivel "
            "como a mesma pose e classe."
        ),
    },
    8: {
        "rotulo": "Personagem novo",
        "descricao": "Outro personagem, na mesma pose e silhueta.",
        "regra": (
            "Mantenha apenas a pose, as proporcoes e a silhueta. Crie um "
            "personagem NOVO e inedito no estilo indicado: outro equipamento, "
            "outra paleta, outra identidade visual. Nao deve ser possivel dizer "
            "que e' o mesmo personagem — apenas que esta na mesma pose."
        ),
    },
    9: {
        "rotulo": "Reinvenção",
        "descricao": "Design totalmente novo; a pose serve só de esqueleto.",
        "regra": (
            "Use a imagem apenas como esqueleto de pose. Crie um personagem "
            "completamente novo no estilo indicado, com equipamento, silhueta de "
            "detalhes, paleta e identidade totalmente proprios. Preserve somente "
            "a postura corporal e o enquadramento."
        ),
    },
    10: {
        "rotulo": "Completamente diferente",
        "descricao": "Personagem inédito; mantém apenas a postura corporal.",
        "regra": (
            "Use a imagem APENAS como referencia de postura corporal e "
            "enquadramento. Crie um personagem totalmente inedito e original no "
            "estilo indicado, sem qualquer relacao visual com o original alem da "
            "posicao do corpo. Seja ousado e criativo no design."
        ),
    },
}

DEFAULT_INTENSITY = 7


def intensity_info(intensity: int) -> dict:
    """Devolve rotulo, descricao e regra de um nivel 1..10."""
    nivel = max(1, min(10, int(intensity)))
    return INTENSITY_LEVELS[nivel]


# ---------------------------------------------------------------------------
# Biblioteca de acoes para animacao (Etapa 2)
# ---------------------------------------------------------------------------
#
# Cada acao descreve o arco do movimento quadro a quadro. Os textos entram no
# prompt como descricao de POSE — a identidade do personagem vem sempre da
# imagem de referencia, nunca do texto.

ACTIONS: dict[str, dict] = {
    # ---------------- LOCOMOCAO ----------------
    "Parado (idle)": {
        "emoji": "🧍",
        "resumo": "Respiração leve em posição de prontidão — o loop básico de qualquer jogo.",
        "poses": [
            "postura de prontidao: pes afastados na largura dos ombros, joelhos levemente "
            "flexionados, arma segurada em posicao de descanso, ombros relaxados, peito neutro",
            "inspirando: peito expande sutilmente, ombros sobem 1-2 pixels, cabeca ergue "
            "minimamente, arma acompanha a leve subida do corpo",
            "pico da inspiracao: peito no maximo, ombros no ponto mais alto, corpo levemente "
            "mais alongado que na pose 1",
            "expirando: ombros e peito descem de volta, corpo retorna exatamente a postura "
            "da primeira pose para fechar o loop",
        ],
    },
    "Andar": {
        "emoji": "🚶",
        "resumo": "Ciclo de caminhada completo, pronto para loop.",
        "poses": [
            "contato: perna direita estendida a frente com calcanhar tocando o chao, perna "
            "esquerda atras com dedos empurrando, braco esquerdo balanca a frente e o direito "
            "atras (oposicao), tronco ereto",
            "passagem: pernas se cruzam sob o corpo, joelho esquerdo levantado passando a "
            "frente, corpo no ponto mais ALTO do ciclo, bracos alinhados ao corpo",
            "contato espelhado: perna esquerda estendida a frente tocando o chao, perna "
            "direita atras empurrando, braco direito a frente e esquerdo atras",
            "passagem espelhada: joelho direito levantado passando a frente, corpo alto "
            "novamente, fechando o loop de volta a primeira pose",
        ],
    },
    "Correr": {
        "emoji": "🏃",
        "resumo": "Corrida com tronco inclinado e passada larga.",
        "poses": [
            "impulso: tronco inclinado ~20 graus a frente, perna direita empurrando o chao "
            "atras, joelho esquerdo erguendo a frente, bracos flexionados 90 graus em oposicao",
            "suspensao: AMBOS os pes fora do chao, passada larga no ar, perna esquerda "
            "estendida a frente e direita dobrada atras, bracos em oposicao maxima",
            "aterrissagem: pe esquerdo toca o chao sob o corpo, joelho absorvendo, perna "
            "direita vindo por tras, tronco ainda inclinado",
            "impulso espelhado: perna esquerda empurra atras, joelho direito erguendo a "
            "frente, bracos trocados",
            "suspensao espelhada: ambos os pes no ar, perna direita estendida a frente e "
            "esquerda dobrada atras",
            "aterrissagem espelhada: pe direito toca o chao sob o corpo, fechando o loop",
        ],
    },
    "Pular": {
        "emoji": "🦘",
        "resumo": "Salto vertical completo: impulso, subida, ápice e aterrissagem.",
        "poses": [
            "antecipacao: agachado profundo, joelhos bem dobrados, tronco inclinado a frente, "
            "bracos recuados atras do corpo prontos para lancar",
            "lancamento: pernas estendendo com forca, corpo esticando para cima, bracos "
            "lancados para o alto, dedos dos pes deixando o chao",
            "apice: corpo totalmente no ar, pernas levemente dobradas sob o corpo, bracos "
            "acima da cabeca, ponto mais alto do salto",
            "queda: corpo descendo, pernas estendendo em direcao ao chao, bracos abaixando "
            "para equilibrar",
            "aterrissagem: pes tocando o chao, joelhos dobrando fundo para absorver o "
            "impacto, tronco inclinado a frente, bracos a frente equilibrando",
        ],
    },
    "Investida / dash": {
        "emoji": "💨",
        "resumo": "Arranque explosivo para frente, com linhas de velocidade.",
        "poses": [
            "preparacao: corpo abaixado em posicao de largada, uma perna recuada, tronco "
            "inclinado a frente, punhos fechados",
            "explosao: perna de tras empurra com forca total, corpo disparando a frente "
            "quase horizontal, bracos cortando o ar",
            "velocidade maxima: corpo lancado a frente em passada longa no ar, cabelo e "
            "roupas esvoacando para tras, leves linhas de velocidade atras do personagem",
            "chegada: perna dianteira crava no chao freando, corpo ainda inclinado pela "
            "inercia, poeira leve nos pes",
            "recuperacao: corpo se erguendo de volta a postura de prontidao",
        ],
    },
    "Esquiva / rolamento": {
        "emoji": "🤸",
        "resumo": "Rolamento defensivo no chão, saindo em posição de guarda.",
        "poses": [
            "reacao: corpo abaixando rapido, joelhos dobrando, tronco encolhendo, bracos "
            "recolhendo junto ao peito",
            "entrada no rolamento: corpo mergulhando a frente, cabeca escondida, costas "
            "curvadas formando uma bola",
            "meio do rolamento: corpo totalmente enrolado em bola rolando no chao, pernas "
            "recolhidas sobre o corpo",
            "saida do rolamento: pes voltando a tocar o chao, corpo desenrolando, tronco "
            "se erguendo",
            "guarda: agachado em posicao de prontidao, arma de volta a posicao de defesa, "
            "pronto para agir",
        ],
    },
    # ---------------- COMBATE ----------------
    "Ataque de corte (arma branca)": {
        "emoji": "⚔️",
        "resumo": "Golpe de espada/machado em arco — só para armas de corte.",
        "poses": [
            "guarda: pes afastados, joelhos flexionados, arma branca segurada firme na "
            "diagonal a frente do corpo",
            "preparacao: arma erguida acima e atras do ombro, tronco girado para tras "
            "acumulando torque, peso na perna de tras",
            "inicio do corte: arma iniciando o arco descendente, tronco comecando a girar "
            "para frente, peso transferindo para a perna da frente",
            "impacto: arma cruzando a frente do corpo na diagonal, braco totalmente "
            "estendido, tronco girado para frente, leve rastro do movimento da lamina",
            "acompanhamento: arma completando o arco do lado oposto do corpo, tronco "
            "totalmente girado, peso na perna da frente",
            "recuperacao: arma voltando a posicao de guarda inicial",
        ],
    },
    "Estocada (lança/adaga)": {
        "emoji": "🗡️",
        "resumo": "Golpe perfurante em linha reta — lança, rapieira ou adaga.",
        "poses": [
            "guarda: corpo de perfil, arma apontada a frente na altura do peito, perna "
            "dianteira leve, peso na perna de tras",
            "recuo: arma puxada para tras junto ao corpo, cotovelo dobrado, corpo "
            "comprimindo como uma mola, peso todo na perna de tras",
            "avanco: perna dianteira dando um passo largo a frente, arma disparando em "
            "linha reta, braco estendendo",
            "extensao maxima: braco e arma totalmente estendidos a frente na horizontal, "
            "corpo alongado em linha, perna de tras esticada",
            "retorno: arma recolhendo, corpo voltando a posicao de guarda",
        ],
    },
    "Ataque desarmado (soco/chute)": {
        "emoji": "👊",
        "resumo": "Combo corpo a corpo sem arma.",
        "poses": [
            "guarda de luta: punhos erguidos na altura do rosto, joelhos flexionados, "
            "corpo levemente de perfil",
            "preparacao: quadril e ombro girando para tras, punho direito recuado junto "
            "a cintura",
            "soco: punho direito disparado a frente com o braco estendido, quadril girado "
            "para frente, peso na perna dianteira",
            "acompanhamento: braco recolhendo enquanto o corpo gira, joelho esquerdo "
            "comecando a subir para o chute",
            "chute: perna esquerda estendida em chute frontal na altura do tronco, bracos "
            "equilibrando, tronco levemente recuado",
        ],
    },
    "Tiro (arma de fogo)": {
        "emoji": "🔫",
        "resumo": "Mirar e atirar com pistola ou rifle, com recuo realista.",
        "poses": [
            "pronto-baixo: arma de fogo segurada com as duas maos apontada para o chao a "
            "frente, pes afastados, joelhos levemente flexionados",
            "mirando: arma erguida na linha dos olhos, coronha firme no ombro (ou bracos "
            "estendidos se for pistola), bochecha proxima da arma, corpo levemente de perfil",
            "disparo: clarao de tiro na boca do cano, arma empurrada para tras pelo recuo, "
            "ombros absorvendo, leve fumaca",
            "recuperacao do recuo: arma voltando a linha de mira, corpo reassentando, "
            "fumaca se dissipando",
            "pronto-baixo final: arma abaixada de volta a posicao inicial de prontidao",
        ],
    },
    "Disparo de arco": {
        "emoji": "🏹",
        "resumo": "Sacar, tensionar e soltar a flecha.",
        "poses": [
            "prontidao: arco segurado abaixado, flecha ja encaixada na corda, corpo de "
            "perfil para o alvo",
            "erguendo: arco subindo para a linha dos olhos, braco do arco estendendo, mao "
            "da corda comecando a puxar",
            "tensao maxima: corda puxada ate a bochecha, cotovelo alto atras, arco "
            "totalmente flexionado, corpo firme ancorado",
            "disparo: corda solta vibrando, flecha saindo em linha reta, mao da corda "
            "aberta atras da cabeca, arco inclinando levemente a frente",
            "descanso: arco abaixando de volta, corpo relaxando a tensao",
        ],
    },
    "Conjurar magia": {
        "emoji": "✨",
        "resumo": "Canalizar energia e lançar o feitiço.",
        "poses": [
            "concentracao: maos comecando a se erguer a frente do peito, olhar fixo, pes "
            "firmes no chao",
            "canalizacao: maos em concha a frente do peito com uma pequena esfera de "
            "energia brilhando entre elas, cabelo e vestes comecando a flutuar",
            "carga maxima: esfera de energia grande e intensa, bracos tremendo de tensao, "
            "cabelo e vestes flutuando com forca, leve brilho iluminando o personagem",
            "lancamento: bracos estendidos com forca a frente, energia disparada, corpo "
            "projetado a frente, vestes chicoteando para tras",
            "exaustao: bracos abaixando lentamente, ultimas particulas de energia se "
            "dissipando, postura relaxando",
        ],
    },
    "Defesa / bloqueio": {
        "emoji": "🛡️",
        "resumo": "Levantar a guarda e aguentar o impacto.",
        "poses": [
            "alerta: corpo em prontidao, escudo (ou arma em posicao defensiva cruzada a "
            "frente) comecando a subir",
            "guarda fechada: escudo ou arma cobrindo o tronco e o rosto, corpo agachado "
            "atras da protecao, pes bem plantados",
            "impacto: corpo empurrado alguns pixels para tras, joelhos dobrando fundo, "
            "escudo/arma tremendo com pequenas faiscas do golpe, pes arrastando",
            "resistindo: corpo firmando de volta a posicao, empurrando contra a pressao",
            "recuperacao: guarda abrindo, corpo voltando a prontidao",
        ],
    },
    # ---------------- REACAO ----------------
    "Recebendo dano": {
        "emoji": "💥",
        "resumo": "Reação ao golpe sofrido, com recuo.",
        "poses": [
            "impacto: cabeca e tronco chicoteados para tras, olhos fechados com forca, "
            "bracos abertos soltos, arma quase escapando da mao",
            "recuo: corpo cambaleando um passo para tras, um pe arrastando, tronco ainda "
            "arqueado",
            "quase caindo: joelho baixando perto do chao, mao buscando apoio, corpo no "
            "limite do equilibrio",
            "recuperacao: corpo se reerguendo com esforco, arma reassumida, voltando a "
            "guarda com expressao de dor",
        ],
    },
    "Queda / morte": {
        "emoji": "☠️",
        "resumo": "Derrota: o personagem desaba até ficar imóvel.",
        "poses": [
            "golpe final: corpo arqueado para tras, bracos abertos, arma escapando da mao",
            "cedendo: joelhos dobrando, tronco despencando a frente, ombros caidos",
            "de joelhos: caido de joelhos no chao, bracos pendendo sem forca, cabeca baixa",
            "tombando: corpo desabando de lado em direcao ao chao",
            "imovel: deitado no chao de lado, olhos fechados, arma caida ao lado",
        ],
    },
    "Vitória / comemoração": {
        "emoji": "🏆",
        "resumo": "Celebração após vencer — clássico de fim de batalha.",
        "poses": [
            "alivio: postura relaxando apos o combate, ombros baixando, leve sorriso",
            "impulso de alegria: joelhos dobrando para saltar, bracos recuando",
            "salto comemorativo: pequeno pulo com o punho (ou a arma) erguido ao alto, "
            "expressao radiante",
            "pose de vitoria: aterrissado com o punho ou arma erguida ao ceu, peito "
            "estufado, postura triunfante",
        ],
    },
}
def resolve_action(name: str) -> str | None:
    """Acha a acao pelo nome, ignorando maiusculas, acentos e emoji."""
    return _resolve(name, ACTIONS)


def poses_for_action(action_name: str, n_frames: int, custom_action: str = "") -> list[str]:
    """
    `n_frames` descricoes de pose ao longo do movimento.

    - Acao propria: gera um arco generico (inicio -> pico -> fim) com o texto
      do usuario.
    - Menos quadros que a coreografia: amostra uniforme (mantem inicio e fim).
    - Mais quadros: intercala poses de transicao entre as originais, em vez de
      repetir a ultima (o que travava o loop de andar/correr).
    """
    n_frames = max(1, int(n_frames))
    if custom_action.strip():
        base = custom_action.strip()
        if n_frames == 1:
            return [base]
        etapas = []
        for i in range(n_frames):
            f = i / (n_frames - 1)
            if f == 0:
                etapas.append(f"inicio do movimento: {base}")
            elif f == 1:
                etapas.append(f"final do movimento, voltando ao repouso: {base}")
            elif abs(f - 0.5) < 1 / (2 * n_frames):
                etapas.append(f"ponto central e mais intenso do movimento: {base}")
            else:
                etapas.append(f"movimento {int(f * 100)}% concluido: {base}")
        return etapas

    poses = ACTIONS.get(action_name, {}).get("poses") or ["em pe, postura neutra"]
    if n_frames == 1:
        return [poses[0]]
    if n_frames <= len(poses):
        passo = (len(poses) - 1) / (n_frames - 1)
        return [poses[round(i * passo)] for i in range(n_frames)]
    resultado = []
    for i in range(n_frames):
        pos = i * (len(poses) - 1) / (n_frames - 1)
        lo, hi = math.floor(pos), math.ceil(pos)
        frac = pos - lo
        if lo == hi or frac < 0.25:
            resultado.append(poses[lo])
        elif frac > 0.75:
            resultado.append(poses[hi])
        else:
            resultado.append(f"transicao suave entre [{poses[lo]}] e [{poses[hi]}]")
    return resultado


# ---------------------------------------------------------------------------
# Modelos de prompt para o chat do Gemini
# ---------------------------------------------------------------------------

_PEDIDO_IMAGEM = "Gere uma IMAGEM como resposta (nao responda apenas com texto). "

RESTYLE_TEMPLATE = (
    _PEDIDO_IMAGEM
    + "A partir do sprite de personagem 2D da imagem anexada, gere um sprite 2D "
    "no estilo indicado. "
    "GRAU DE ALTERACAO SOLICITADO: {intensidade} de 10 ({rotulo}). "
    "{regra_intensidade} "
    "ESTILO VISUAL ALVO: {style}. "
    "REGRAS FIXAS (valem em qualquer grau de alteracao): "
    "{regra_pose} "
    "(2) O fundo deve ser 100% branco solido puro (#FFFFFF), sem sombras "
    "projetadas, sem cenario, sem molduras, sem texto e sem marcas. "
    "(3) Nao altere a perspectiva. "
    "(4) Entregue um UNICO personagem, de corpo inteiro, centralizado, com "
    "espaco branco em volta. "
    "{extra}"
)

_POSE_DE_UM_QUADRO = (
    "(1) Mantenha estritamente a MESMA pose, proporcoes, anatomia e silhueta "
    "do sprite original — nao mude a posicao de bracos, pernas, cabeca ou arma."
)
_POSE_DE_FOLHA = (
    "(1) A imagem e' uma FOLHA com varias poses do mesmo personagem: use-a para "
    "entender o design e entregue UM unico personagem, de corpo inteiro, na "
    "pose de prontidao mais representativa da folha, com as mesmas proporcoes "
    "e anatomia."
)

# Bloco de fidelidade reaproveitado nas animacoes. E' deliberadamente
# exaustivo: modelos de imagem tendem a "reinterpretar" o personagem, e
# enumerar o que deve ser copiado — com uma lista de proibicoes — segura o
# desenho no lugar.
FIDELITY_RULES = (
    "FIDELIDADE AO PERSONAGEM — a regra mais importante de todas: trate o "
    "personagem da imagem anexada como uma FOLHA DE MODELO oficial a ser "
    "copiada fielmente: a mesma cor exata de cada peca de roupa e de armadura; "
    "o mesmo formato de capacete, chapeu ou penteado; a mesma cor de cabelo; a "
    "mesma arma (tipo, tamanho, cor, formato de lamina ou ponta); os mesmos "
    "acessorios (capa, manto, cinto, ombreiras, luvas, botas); a mesma paleta; "
    "o mesmo tom de pele; as mesmas proporcoes; o mesmo traco e sombreamento. "
    "E' PROIBIDO: trocar a arma; mudar a cor de qualquer peca; acrescentar ou "
    "remover elementos; alterar proporcoes; mudar o estilo artistico; trocar o "
    "personagem por outro parecido. A UNICA coisa que muda e' a POSE."
)

BOARD_TEMPLATE = (
    _PEDIDO_IMAGEM
    + "A imagem anexada e' uma PRANCHA DE ANIMACAO com {n} copias identicas do "
    "mesmo personagem de jogo 2D, organizadas em {rows} linha(s) e {cols} "
    "coluna(s), lidas da esquerda para a direita e de cima para baixo. "
    "Edite a prancha mantendo EXATAMENTE o mesmo layout — mesma quantidade de "
    "copias, nas mesmas posicoes, no mesmo tamanho e com os pes na mesma linha "
    "de chao — e altere SOMENTE a pose de cada copia, para que juntas formem a "
    "acao: {acao}. "
    "Poses, na ordem: {poses}. "
    "{vazias}"
    "{fidelidade} "
    "REGRAS DE MOVIMENTO: (1) os quadros sao instantes CONSECUTIVOS de um unico "
    "movimento fluido, com mudancas pequenas e progressivas de um para o "
    "seguinte; nenhum quadro repete outro. (2) Use a arma e o equipamento que o "
    "personagem JA possui; nunca troque nem acrescente. Se uma pose citar um "
    "item que ele nao tem, adapte o gesto ao que ele carrega. "
    "REGRAS DE LAYOUT: (3) cada pose fica inteira dentro do seu proprio espaco, "
    "sem invadir o vizinho — encolha o gesto se precisar, nunca o personagem; "
    "(4) mesma escala em todos os quadros; (5) fundo branco solido puro "
    "(#FFFFFF), sem linhas divisorias, molduras, numeros, texto ou sombras; "
    "(6) mesmo estilo artistico e mesma perspectiva da prancha original. "
    "{extra}"
)

POSE_TEMPLATE = (
    _PEDIDO_IMAGEM
    + "A imagem anexada mostra UM personagem de jogo 2D — a referencia "
    "definitiva e imutavel de aparencia. Sua tarefa e' REPOSICIONAR esse "
    "personagem, nao redesenha-lo: gere o MESMO personagem, com o design "
    "identico, nesta pose: {pose}. "
    "Contexto: quadro {i} de {n} da acao \"{acao}\" — a pose deve ser exatamente "
    "este instante do movimento, coerente com o quadro anterior e o seguinte. "
    "{continuidade}"
    "{fidelidade} "
    "REGRAS: (1) use a arma e o equipamento que ele JA possui, adaptando a "
    "empunhadura; (2) mesma escala, enquadramento e altura dos pes da "
    "referencia; (3) mesmo estilo artistico e perspectiva; (4) fundo branco "
    "solido puro (#FFFFFF), sem sombras, cenario, molduras ou texto. "
    "{extra}"
)


def _extra(texto: str) -> str:
    texto = (texto or "").strip()
    return f"Instrucoes adicionais do usuario: {texto}." if texto else ""


def _clamp_intensity(intensity) -> int:
    return max(1, min(10, int(intensity)))


def build_restyle_prompt(
    style: str = "Dark Fantasy",
    intensity: int = DEFAULT_INTENSITY,
    custom_style: str = "",
    extra_instructions: str = "",
    whole_sheet: bool = False,
) -> str:
    """Prompt da Etapa 1: reestilizar o sprite (estilo + grau de alteracao 1-10)."""
    nome = resolve_style(style) or style
    descricao = custom_style.strip() or FILTERS.get(nome, nome)
    nivel = intensity_info(intensity)
    return RESTYLE_TEMPLATE.format(
        intensidade=_clamp_intensity(intensity),
        rotulo=nivel["rotulo"],
        regra_intensidade=nivel["regra"],
        style=descricao,
        regra_pose=_POSE_DE_FOLHA if whole_sheet else _POSE_DE_UM_QUADRO,
        extra=_extra(extra_instructions),
    ).strip()


def _action_label(action_name: str, custom_action: str) -> str:
    return (custom_action.strip() or ACTIONS.get(action_name, {}).get("resumo", action_name)).rstrip(". ")


def build_board_prompt(
    action_name: str,
    layout: dict,
    custom_action: str = "",
    extra_instructions: str = "",
) -> str:
    """Prompt da Etapa 2 (metodo prancha): todas as poses em UMA geracao."""
    n, rows, cols = layout["n_frames"], layout["rows"], layout["cols"]
    poses = poses_for_action(action_name, n, custom_action)
    partes = []
    for i, pose in enumerate(poses):
        r, c = divmod(i, cols)
        onde = f"{c + 1}a copia da esquerda" if rows == 1 else f"linha {r + 1}, coluna {c + 1}"
        partes.append(f"quadro {i + 1} ({onde}): {pose}")
    vazias = rows * cols - n
    aviso_vazias = (
        f"As {vazias} posicao(oes) vazia(s) no fim da ultima linha devem continuar vazias (brancas). "
        if vazias
        else ""
    )
    return BOARD_TEMPLATE.format(
        n=n, rows=rows, cols=cols,
        acao=_action_label(action_name, custom_action),
        poses="; ".join(p.rstrip(". ") for p in partes),
        vazias=aviso_vazias,
        fidelidade=FIDELITY_RULES,
        extra=_extra(extra_instructions),
    ).strip()


def build_pose_prompts(
    action_name: str,
    n_frames: int,
    custom_action: str = "",
    extra_instructions: str = "",
) -> list[str]:
    """Prompts da Etapa 2 (metodo quadro a quadro): um por pose."""
    poses = poses_for_action(action_name, n_frames, custom_action)
    acao = _action_label(action_name, custom_action)
    prompts = []
    for i, pose in enumerate(poses, 1):
        continuidade = (
            "Use SEMPRE a imagem anexada NESTA mensagem como referencia de "
            "aparencia — nao a imagem que voce gerou antes nesta conversa. "
            if i > 1
            else ""
        )
        prompts.append(
            POSE_TEMPLATE.format(
                pose=pose, i=i, n=len(poses), acao=acao,
                continuidade=continuidade,
                fidelidade=FIDELITY_RULES,
                extra=_extra(extra_instructions),
            ).strip()
        )
    return prompts


def catalog() -> dict:
    """Tudo o que a IA pode escolher: estilos, graus e acoes."""
    return {
        "estilos": [
            {"nome": nome, "emoji": FILTER_UI.get(nome, ("🎨", ""))[0], "resumo": FILTER_UI.get(nome, ("", ""))[1]}
            for nome in FILTERS
        ],
        "estilo_personalizado": "Passe custom_style com uma descricao livre para substituir o estilo.",
        "graus_de_alteracao": {
            str(n): f"{d['rotulo']} — {d['descricao']}" for n, d in INTENSITY_LEVELS.items()
        },
        "grau_padrao": DEFAULT_INTENSITY,
        "acoes": [
            {"nome": nome, "emoji": d["emoji"], "resumo": d["resumo"], "quadros_ideais": len(d["poses"])}
            for nome, d in ACTIONS.items()
        ],
        "acao_personalizada": "Passe custom_action com a descricao do movimento.",
        "quadros": "2 a 8 (use os quadros_ideais da acao para o movimento completo).",
    }
