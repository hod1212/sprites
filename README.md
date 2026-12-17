# 🗡️ RO Sprite Forge — ferramenta para IAs

Servidor **MCP** (Model Context Protocol) que uma IA conecta para:

1. **buscar** sprites de **Ragnarok Online** no
   [RagnaPlace](https://ragnaplace.com/pt/ro/sprite) (fonte principal) ou no
   [Spriters Resource](https://www.spriters-resource.com/pc_computer/ragnarokonline/)
   (em português ou inglês: "algoz", "cavaleiro feminino", "poring");
2. **preparar** a imagem e o prompt para o **Gemini** (gemini.google.com);
3. **importar** o que o Gemini gerou: fundo removido, quadros fatiados, folha
   de sprites, GIF e ZIP prontos para o motor de jogo.

![Baphomet Dark Fantasy, ataque de corte](docs/exemplos/baphomet_ataque_dark_fantasy.gif)

**Não há chave de API.** A geração acontece no site do Gemini, operado pela
própria IA no navegador dela (ex.: Claude in Chrome), já logado na sua conta.
A ferramenta faz o trabalho de imagem; a IA faz o trabalho mecânico na
página.

```
IA ──► search_sprites("cavaleiro") ──► get_sprite("rp:7") ──► mapa numerado dos quadros
   ──► prepare_restyle(job, "Dark Fantasy", 7)  ──► arquivo + prompt
        [navegador] gemini.google.com: anexa, cola, gera, baixa
   ──► import_gemini_result(job)                ──► character.png (sem fundo)
   ──► prepare_animation(job, "Andar", 4)       ──► prancha de poses + prompt
        [navegador] gemini.google.com: anexa, cola, gera, baixa
   ──► import_gemini_result(job)                ──► quadros + folha + GIF + ZIP
```

---

## 📦 Instalação

Pré-requisito: **Python 3.10+** ([download](https://www.python.org/downloads/) —
no Windows, marque *"Add python.exe to PATH"*).

**Jeito fácil:** dê dois cliques em `instalar_WINDOWS.bat` (Windows) ou
`instalar_MAC.command` (Mac/Linux). Ele cria o ambiente `.venv`, instala as
dependências e gera a configuração MCP.

**Pelo terminal:**

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
playwright install chromium       # opcional: ajuda a passar pelo Cloudflare
python configurar_mcp.py          # gera .mcp.json e mostra como conectar
```

## 🔌 Conectar a IA

O `configurar_mcp.py` mostra os comandos exatos com os caminhos da sua máquina:

| Cliente | Como |
| --- | --- |
| **Claude Code** nesta pasta | O `.mcp.json` gerado já basta: abra o Claude Code aqui e aprove o servidor `ro-sprite-forge`. |
| **Claude Code** em qualquer pasta | `claude mcp add --scope user ro-sprite-forge -- "<python do .venv>" "<pasta>/server.py"` |
| **Claude Desktop** / outros | Adicione o trecho impresso em `"mcpServers"` do `claude_desktop_config.json`. |

A IA também precisa de **acesso a um navegador** (ex.: extensão Claude in
Chrome) com o **Gemini logado**. Os arquivos que ela anexa ficam em
`output/` — essa pasta precisa ser legível pela sessão da IA (no Claude Code,
basta abrir o projeto aqui; senão, aponte `SPRITE_FORGE_OUTPUT` para uma pasta
que ela possa ler).

Depois, é só pedir:

> Use o ro-sprite-forge: busque o Cavaleiro, estilize em Dark Fantasy grau 7
> no Gemini e anime um ataque de corte com 6 quadros.

## 🧰 Ferramentas MCP

| Ferramenta | O que faz |
| --- | --- |
| `search_sprites(query)` | Busca em PT ou EN (nomes do bRO, gênero, categoria) no catálogo do RagnaPlace e no índice do Spriters Resource. |
| `get_sprite(asset_id, direction?, motions?)` | Baixa e cria um *job*. Devolve o **mapa numerado** dos quadros. `rp:7` = Knight do RagnaPlace (`rp:7:f` = feminina), em qualquer direção. |
| `import_sprite(path?)` | Cria um job a partir de um PNG local. Sem `path`, usa o download mais recente. |
| `prepare_restyle(job_id, style, intensity, frame?)` | **Etapa 1**: imagem de entrada + prompt + passos no Gemini. |
| `prepare_animation(job_id, action, n_frames, method)` | **Etapa 2**: prancha de poses (ou referência) + prompt(s) + passos. |
| `import_gemini_result(job_id, paths?)` | Acha o(s) download(s) do Gemini sozinho e processa a etapa pendente. |
| `job_status(job_id?)` | Estado de um job, ou lista dos recentes. |
| `list_options()` | 13 estilos, graus 1–10 e 16 ações de animação. |

O servidor também envia à IA um **roteiro de uso** (instruções MCP) com as
regras do navegador: anexar pelo `<input type="file">` oculto do Gemini em vez
de clicar no botão de upload, e baixar pelo menu **⋯ → Baixar** da imagem
(tamanho original).

**Verificação humana, login e termos são sempre seus.** A IA não resolve
CAPTCHA nem o "Confirme que é humano" do Cloudflare, nem com autorização
prévia. O roteiro manda ela avisar você em uma frase, conferir a página a
cada ~10 s e seguir sozinha assim que liberar. Com o RagnaPlace como fonte
principal, isso quase não acontece.

## 🎬 Como a animação ficou mais confiável: a prancha de poses

A versão antiga pedia ao modelo "uma tira com N quadros" a partir de uma imagem
quadrada, e depois tentava adivinhar onde cortar. Agora a Etapa 2 envia uma
**prancha**: o personagem já repetido N vezes, em grade, com os pés na mesma
linha e folga para braços, armas e saltos. O Gemini só muda a **pose** de cada
cópia.

- identidade, escala e alinhamento já vão prontos na imagem;
- a prancha sempre tem uma proporção que o Gemini respeita (1:1, 4:3, 16:9,
  21:9…), então o layout volta igual;
- como o layout é conhecido, o **fatiamento é exato** — e o deslocamento
  vertical é preservado (um pulo continua no ar no GIF).

Se o Gemini mudar o layout, a ferramenta cai para o fatiamento por conteúdo e
avisa. O método `quadros` (um prompt por pose) continua disponível.

## ✨ Outras melhorias desta versão

- **Scraper consertado:** o site trocou `/sheet/<id>/` por `/asset/<id>/` e
  mudou o HTML das seções — a versão anterior não encontrava mais nada. Agora
  lê 1.277 sprites em 18 seções ("Classes (Male)", "Enemies"…), deduz a URL da
  imagem grande pela miniatura e descompacta páginas arquivadas em zstd.
- **Remoção de fundo que respeita o personagem:** o fundo branco só é removido
  onde toca a borda, mais os vãos grandes entre braços e pernas. Antes, todo
  pixel branco sumia — inclusive olhos e roupas brancas.
- **Limpeza de fragmentos** soltos longe do personagem (ruído, marcas), sem
  apagar partículas de magia perto do corpo.
- **Folha e GIF sem "pulsar":** quadros menores (agachado) não são mais
  ampliados para encher a célula.
- **Busca melhor:** gênero e categoria ("cavaleiro feminino", "monstro
  poring"), nomes do bRO corrigidos (Feiticeiro = Sorcerer, Arquimago,
  Sumo-Sacerdote com hífen) e casamento por palavra inteira.
- **Mais quadros que a coreografia** geram poses de transição em vez de
  repetir a última (o loop de andar/correr não trava mais).
- **47 testes automatizados** (`python -m unittest discover -s tests -t .`),
  incluindo o fluxo completo com o Gemini simulado e o servidor MCP real.
- Removidos: chaves de API (Gemini e Pollinations), interface Streamlit,
  `redact.py`, `.env` e o deploy em nuvem — tudo isso existia por causa das
  APIs.

## 📥 Download sem janela: o vigia

O navegador embutido do app do Claude abre a janela "Salvar como" a cada
download, e a IA não a enxerga. Mas, enquanto ela espera, a imagem **inteira**
já está gravada numa pasta temporária, que some quando a janela fecha. Ao
preparar uma etapa, a ferramenta liga um **vigia** que, por 15 minutos, copia
a cada 0,2 s todo download pendente que for imagem para
`output/<job>/raw/capturados/`. O `import_gemini_result` usa essa cópia e
depois desliga o vigia. A IA só avisa que você pode cancelar a janela.

- Pastas vigiadas: `%APPDATA%\Claude\downloads-under-way\` (onde o app
  guardava o download pendente em 17/12/2026) e `Downloads\*.tmp` (onde
  guardava antes). Para outra pasta, use `SPRITE_FORGE_PENDING_DIRS`.
- Só entram imagens completas (decodificadas por inteiro) e criadas depois da
  preparação; a mesma imagem salva e capturada conta uma vez.
- Pela linha de comando, rode `python cli.py vigiar <job_id>` em segundo
  plano **antes** de clicar em Baixar.
- Técnica aprendida na skill de Blender/VFX do projeto
  [DefixioTilt](https://github.com/hod1212/DefixioTilt/tree/m3-motor)
  (`docs/DOWNLOADS-E-IA.md`, item 7) e ajustada à pasta nova do app.
- Testado ao vivo pelo servidor MCP: Algoz → Cyberpunk grau 6, capturado e
  importado em 1 s, sem ninguém salvar o arquivo.

## 🌐 Fontes de sprites

**RagnaPlace (principal, `rp:<id>`).** O serviço de imagens do site
(`render.ragnaplace.com`) devolve **cada quadro separado**, em PNG com fundo
transparente, em qualquer uma das 8 direções e **sem Cloudflare**. A
ferramenta monta uma folha com uma linha por movimento (parado, andar,
prontidão, ataque, dano, conjurar, morto) e guarda tudo em cache. O catálogo
embutido tem 54 classes (masculinas e femininas) e 27 monstros, todos
conferidos no render; qualquer outro ID do site funciona com `rp:<id>` (o ID
está na URL `ragnaplace.com/pt/ro/sprite/<id>`). A arma é uma camada separada
no jogo, então o personagem vem sem ela.

**Spriters Resource (plano B, ID numérico).** O site exige **verificação
humana** com frequência. A ferramenta tenta, em ordem: acesso direto →
`cloudscraper` → Chromium sem janela → cópia do **Wayback Machine**. O índice
fica em cache por 30 dias (e um índice velho continua valendo se o site
estiver fora).

Se o download de um sprite falhar, o erro devolvido à IA traz o plano B:
abrir a página no navegador (**você** conclui a verificação, se aparecer),
baixar a imagem e chamar `import_sprite()`.

## ⚙️ Configuração (variáveis de ambiente, todas opcionais)

| Variável | Padrão | Para quê |
| --- | --- | --- |
| `SPRITE_FORGE_DOWNLOADS` | sua pasta Downloads | Onde o navegador salva as imagens do Gemini. |
| `SPRITE_FORGE_OUTPUT` | `./output` | Jobs e resultados. |
| `SPRITE_FORGE_DATA` | `./data` | Índice do site e sprites baixados. |
| `SPRITE_FORGE_PENDING_DIRS` | `%APPDATA%\Claude\downloads-under-way` | Onde o navegador do app guarda o download pendente (separe várias com `;`). |

## 💻 Linha de comando (sem MCP)

As mesmas operações, com saída JSON — útil para testar ou para IAs que só têm
terminal:

```bash
python cli.py buscar "algoz"
python cli.py baixar rp:7                # Knight (RagnaPlace)
python cli.py estilizar <job_id> --estilo "Dark Fantasy" --grau 7 --quadro 0
python cli.py vigiar <job_id> &          # em segundo plano, antes de clicar em Baixar
python cli.py importar-resultado <job_id>
python cli.py animar <job_id> --acao "Andar" --quadros 4
python cli.py importar-resultado <job_id>
python cli.py guia        # roteiro completo
```

## 📁 Estrutura

```
sprites/
├── server.py              # entrada do servidor MCP (stdio)
├── cli.py                 # linha de comando
├── configurar_mcp.py      # gera .mcp.json e mostra como conectar
├── instalar_WINDOWS.bat / instalar_MAC.command
├── sprite_forge/
│   ├── mcp_server.py      # ferramentas MCP
│   ├── workflow.py        # operações de alto nível
│   ├── gemini_web.py      # roteiro para operar o Gemini pelo navegador
│   ├── prompts.py         # estilos, graus 1-10, 16 ações, modelos de prompt
│   ├── imaging.py         # fundo, fragmentos, fatiamento, prancha, folha, GIF
│   ├── ragnaplace.py      # fonte principal: quadros do render.ragnaplace.com
│   ├── scraper.py         # índice e download do Spriters Resource (plano B)
│   ├── keywords.py        # PT-BR → EN (nomes do bRO)
│   ├── jobs.py            # pasta e estado de cada job; detecção de downloads
│   └── config.py          # pastas
├── tests/                 # unittest
├── data/                  # (gerada) índice + sprites baixados
└── output/<job_id>/       # (gerada) sprite, entradas do Gemini, resultados
```

## 🔬 Descobertas

Tudo o que os testes ao vivo ensinaram sobre o Spriters Resource, o RagnaPlace,
o Gemini web e o download sem janela está em
[`docs/DESCOBERTAS.md`](docs/DESCOBERTAS.md). Atualize-o quando algo mudar.

## ⚠️ Limitações conhecidas

- A interface do gemini.google.com muda com frequência; o roteiro descreve
  *o que* fazer, com alternativas, em vez de depender de botões fixos.
- O navegador embutido do app do Claude abre uma janela **"Salvar como"** a
  cada download. Você pode cancelá-la: a imagem já foi capturada (veja
  "Download sem janela" acima).
- A detecção automática de downloads pega as imagens salvas **depois** da
  preparação. Se você baixar outra imagem no meio, passe os caminhos em
  `paths`.
- Gerações no Gemini variam: confira a prévia que a ferramenta devolve e gere
  de novo quando preciso.

## ⚖️ Aviso legal

Os sprites originais de Ragnarok Online são propriedade da **Gravity Co.,
Ltd.**; os rips do Spriters Resource são disponibilizados para estudo. Use
esta ferramenta para **estudo, prototipagem e inspiração**, e evite uso
comercial de resultados claramente derivados de propriedade intelectual
alheia sem orientação jurídica.
