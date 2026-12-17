"""
Dicionario PT-BR -> EN para classes e entidades de Ragnarok Online.

O Spriters Resource nomeia tudo em ingles (Knight, Priest...). Este modulo
traduz o que o usuario brasileiro digita — inclusive os nomes oficiais do bRO,
como "Algoz" = Assassin Cross — para os termos que aparecem no site.

Cada chave e' um termo em portugues (minusculo, sem acento, sem hifen) e o
valor e' a lista de termos em ingles a buscar, do mais para o menos provavel.
"""

from __future__ import annotations

import re
import unicodedata

# fmt: off
PT_TO_EN: dict[str, list[str]] = {
    # ---- Classes basicas ----
    "aprendiz":            ["novice"],
    "super aprendiz":      ["super novice", "supernovice"],
    "novico":              ["acolyte"],
    "espadachim":          ["swordman", "swordsman"],
    "gatuno":              ["thief"],
    "ladrao":              ["thief"],
    "arqueiro":            ["archer"],
    "arqueira":            ["archer"],
    "mago":                ["mage", "magician"],
    "maga":                ["mage", "magician"],
    "mercador":            ["merchant"],
    "comerciante":         ["merchant"],

    # ---- Classes 2-1 ----
    "cavaleiro":           ["knight"],
    "sacerdote":           ["priest"],
    "padre":               ["priest"],
    "bruxo":               ["wizard"],
    "bruxa":               ["wizard"],
    "ferreiro":            ["blacksmith"],
    "cacador":             ["hunter"],
    "cacadora":            ["hunter"],
    "mercenario":          ["assassin"],
    "assassino":           ["assassin"],

    # ---- Classes 2-2 ----
    "templario":           ["crusader"],
    "cruzado":             ["crusader"],
    "monge":               ["monk"],
    "sabio":               ["sage"],
    "arruaceiro":          ["rogue"],
    "alquimista":          ["alchemist"],
    "bardo":               ["bard"],
    "odalisca":            ["dancer"],
    "dancarina":           ["dancer"],

    # ---- Transclasses (nomes oficiais do bRO) ----
    "lorde":               ["lord knight"],
    "paladino":            ["paladin"],
    "sumo sacerdote":      ["high priest"],
    "arquimago":           ["high wizard"],
    "arcimago":            ["high wizard"],
    "mestre ferreiro":     ["whitesmith", "mastersmith"],
    "atirador de elite":   ["sniper"],
    "algoz":               ["assassin cross"],
    "carrasco":            ["assassin cross"],
    "desordeiro":          ["stalker"],
    "mestre taekwon":      ["star gladiator", "star knight"],
    "mestre":              ["champion"],
    "professor":           ["professor", "scholar"],
    "criador":             ["creator", "biochemist"],
    "menestrel":           ["clown", "minstrel"],
    "cigana":              ["gypsy"],

    # ---- Terceiras classes ----
    "cavaleiro runico":    ["rune knight"],
    "guardiao real":       ["royal guard"],
    "arcebispo":           ["arch bishop", "archbishop"],
    "shura":               ["sura"],
    "arcano":              ["warlock"],
    "feiticeiro":          ["sorcerer"],
    "feiticeira":          ["sorcerer"],
    "sentinela":           ["ranger"],
    "sicario":             ["guillotine cross"],
    "renegado":            ["shadow chaser"],
    "mecanico":            ["mechanic"],
    "bioquimico":          ["genetic", "geneticist"],
    "trovador":            ["minstrel", "maestro"],
    "musa":                ["wanderer"],

    # ---- Classes expandidas ----
    "justiceiro":          ["gunslinger"],
    "atirador":            ["gunslinger"],
    "ninja":               ["ninja"],
    "taekwon":             ["taekwon"],
    "espiritualista":      ["soul linker"],

    # ---- Secoes do site / termos genericos ----
    "personagem":          ["character", "classes"],
    "personagens":         ["character", "classes"],
    "classe":              ["classes"],
    "monstro":             ["enemies", "monster"],
    "monstros":            ["enemies", "monster"],
    "inimigo":             ["enemies"],
    "inimigos":            ["enemies"],
    "chefe":               ["boss", "mvp"],
    "npc":                 ["non-playable"],
    "cabeca":              ["heads"],
    "cabelo":              ["heads", "hair"],
    "chapeu":              ["headgear", "hat"],
    "acessorio de cabeca": ["headgear"],
    "montaria":            ["mounts", "peco peco"],
    "homunculo":           ["homunculus"],
    "arma":                ["weapons"],
    "armas":               ["weapons"],
    "efeito":              ["effects"],
    "efeitos":             ["effects"],
    "espada":              ["swords", "sword"],
    "lanca":               ["spears", "spear"],
    "escudo":              ["shield"],
    "arco":                ["bows", "bow"],
    "machado":             ["axes", "axe"],
    "adaga":               ["daggers", "dagger"],
    "maca":                ["maces", "mace"],
    "cajado":              ["staff", "rod"],
    "masculino":           ["male"],
    "homem":               ["male"],
    "feminino":            ["female"],
    "feminina":            ["female"],
    "mulher":              ["female"],

    # ---- Monstros famosos ----
    "poring":              ["poring"],
    "lunatico":            ["lunatic"],
    "esporo":              ["spore"],
    "lobo":                ["wolf"],
    "osiris":              ["osiris"],
    "baphomet":            ["baphomet"],
    "doppelganger":        ["doppelganger"],
}
# fmt: on

# Termos que descrevem a SECAO do site (genero, categoria) e nao o nome do
# sprite. Na busca eles valem pouco sozinhos, mas desempatam resultados:
# "cavaleiro feminino" deve trazer o Knight da secao "Classes (Female)".
SECTION_TERMS = {
    "male", "female", "classes", "enemies", "monster", "headgear", "weapons",
    "effects", "heads", "mounts", "homunculus", "non-playable", "character",
}

_STOPWORDS = {
    "preciso", "quero", "de", "um", "uma", "com", "o", "a", "os", "as", "do",
    "da", "dos", "das", "para", "em", "no", "na", "e", "que", "sprite",
    "sprites", "sheet", "folha", "por", "favor", "me", "gere", "crie", "faca",
    "busque", "procure", "ache", "the", "of",
}


def normalize(text: str) -> str:
    """'Sumo-Sacerdote Rúnico' -> 'sumo sacerdote runico' (minusculo, sem acento)."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    sem_acento = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    sem_pontuacao = re.sub(r"[^\w\s]+", " ", sem_acento.replace("_", " "))
    return re.sub(r"\s+", " ", sem_pontuacao).strip()


# Compatibilidade com o nome antigo.
_strip_accents = normalize


def translate_query(query: str) -> list[str]:
    """
    Texto livre do usuario -> termos de busca em ingles, do mais especifico
    para o mais generico.

    Exemplo: "Preciso de um Cavaleiro com lança" -> ["knight", "spears", "spear"]
    """
    clean = f" {normalize(query)} "
    terms: list[str] = []

    # 1) Expressoes compostas primeiro ("atirador de elite" antes de
    #    "atirador"). Casamento por palavra inteira: "maca" nao pode disparar
    #    dentro de "macaco".
    for pt_term in sorted(PT_TO_EN, key=len, reverse=True):
        alvo = f" {pt_term} "
        if alvo in clean:
            for en in PT_TO_EN[pt_term]:
                if en not in terms:
                    terms.append(en)
            clean = clean.replace(alvo, " ")

    # 2) Palavras restantes (podem ja estar em ingles: "knight")
    for word in clean.split():
        if len(word) > 2 and word not in _STOPWORDS and word not in terms:
            terms.append(word)

    return terms
