# Descobertas (testes ao vivo de 17/12/2026)

O que foi aprendido ao usar a ferramenta de verdade, com o Gemini logado no
navegador do app do Claude (Windows 11, conta Gemini Pro). Cada item diz o que
se viu, o que a ferramenta faz a respeito e onde isso está no código. Sites e
apps mudam: se algo aqui deixar de valer, atualize este arquivo junto com o
código.

![Baphomet Dark Fantasy, ataque de corte em 6 quadros](exemplos/baphomet_ataque_dark_fantasy.gif)

*Baphomet (`rp:1039`) → Dark Fantasy grau 7 → ataque de corte, 6 quadros pela
prancha de poses. Feito inteiro pelo servidor MCP, sem chave de API.*

---

## 1. Fontes de sprites

### Spriters Resource (plano B)

- **O site mudou de endereço interno em 2025:** `/sheet/<id>/` virou
  `/asset/<id>/`, e as seções viraram `<div class="section">` com o nome em
  texto direto (os `<span>` internos são a seta e o contador). O scraper antigo
  não achava mais nada. → `scraper.parse_game_page`
- A imagem inteira fica em `/media/assets/<pasta>/<id>.png`, na mesma `<pasta>`
  da miniatura `/media/asset_icons/<pasta>/<id>.png`; a pasta **não** é
  `id // 1000`. → `AssetEntry.image_url_guess`
- **Cloudflare Turnstile ("Confirme que é humano")** aparece até para um
  navegador real. A IA não resolve verificação humana, nem com autorização
  prévia do usuário: pede, espera a página liberar e segue.
  → `gemini_web.REGRAS_GERAIS`
- A cópia do **Wayback Machine** (`/web/<data>id_/...`) funciona para o índice
  (1.277 sprites em 18 seções em 24/11/2026), mas pode chegar **compactada em
  zstd**, que o `requests` não abre sozinho. → `scraper._decode_html`

### RagnaPlace (fonte principal)

- `render.ragnaplace.com` devolve **cada quadro** em PNG transparente, sem
  Cloudflare:
  `https://render.ragnaplace.com/c/gateway-laro_job-<id>_action-<a>_frame-<f>_enableShadow-false_sizeEffect-true.png`
  → `ragnaplace.render_url`
- `action = movimento × 8 + direção` (0=S, 1=SW, 2=W, 3=NW, 4=N, 5=NE, 6=E,
  7=SE). Movimentos de classe: 0 parado, 1 andar, 2 sentado, 3 pegar,
  4 prontidão, 5 ataque, 6 dano, 8 morto, 10/11 ataque 2/3, 12 conjurar.
  Monstros: 0 parado, 1 andar, 2 ataque, 3 dano, 4 morto.
- **Feminino é `gender-0`** (inserido depois de `job-<id>`). Sem ele, o render
  é masculino; classes só femininas (Dancer 20, Gypsy 4021, Wanderer 4069)
  dão **404** sem o parâmetro.
- **Fim de uma ação:**
  - classe: o primeiro quadro inexistente dá 404;
  - movimento de pose única (morto, conjurar): o render repete a mesma imagem
    para qualquer índice → 3 iguais seguidos encerram;
  - **monstro: não há 404.** Depois do último quadro vem uma sequência
    "reserva" que depende só do índice e é **igual em todas as ações** (no
    Baphomet, a partir do 9º quadro). A ferramenta corta cada ação no ponto
    em que o resto dela coincide com o resto de outra. Sem isso, o Baphomet
    vinha com 96 quadros em vez de 30. → `ragnaplace._cut_fallback`
  - quadros em comum que depois divergem são legítimos: a morte do Baphomet
    começa com os quadros do dano, e a do Poring tem 17 quadros reais.
- O jogo **repete quadros para segurar uma pose** (o "conjurar" do Knight são
  6 cópias da mesma imagem); repetidos seguidos viram um só. → `ragnaplace._decode`
- A **arma é uma camada separada** no jogo: classes vêm sem arma. Monstros
  (Baphomet com a foice) vêm completos.
- A primeira renderização de um sprite pode passar de **30 s**: a ferramenta usa
  60 s de limite, 3 tentativas e cache em disco (`data/ragnaplace/`).
- Os 81 IDs do catálogo (54 classes, 27 monstros) foram conferidos um a um
  numa folha de contato. → `ragnaplace.CLASSES`, `ragnaplace.MONSTERS`

## 2. Gemini web (gemini.google.com)

- **Anexar:** a página tem 3 `<input type="file">` ocultos
  (`class="hidden-file-input"`); o de imagens é o do meio
  (`accept="image/*,video/*"`). Clicar no botão "+" abriria o seletor de
  arquivos do sistema, que a IA não controla.
- **Espere a página carregar** (a barra lateral com as conversas aparece) antes
  de anexar: anexo enviado antes disso **se perde em silêncio**.
- A **miniatura do anexo** leva de 3 s (sprite de 13 KB) a ~10 s (prancha de
  1 MB) para aparecer. Só digite o prompt depois dela.
- **Enviar com Enter** e conferir que o botão virou "parar". **Clicar no botão
  depois do Enter interrompe a geração** ("Você interrompeu a resposta"); aí
  basta pedir "Gere a imagem agora" na mesma conversa.
- A geração leva de 20 a 70 s, com uma animação de "revelação" no fim; o status
  mostrava "Criando sua imagem com o Nano Banana 3".
- **Proporção:** o Gemini mantém a proporção da imagem enviada. Sprite quadrado
  → JPEG 2048×2048; prancha 21:9 (2048×878) → 3060×1312; prancha 5:4 também
  respeitada. Por isso a prancha de poses é montada numa proporção suportada e
  o fatiamento pelo layout é exato. → `imaging.build_pose_board`
- **Prancha de poses funciona:** nos dois testes (Knight andando, 1×4; Baphomet
  atacando, 2×3), o Gemini manteve as cópias nas mesmas posições, com o mesmo
  personagem, e mudou só a pose. Nenhum precisou do fatiamento por conteúdo.
- **Mais de um pedido na mesma conversa funcionou** (restyle e depois
  animação). O DefixioTilt viu o segundo pedido travar; se acontecer, abra uma
  conversa nova.
- **Baixar:** menu **⋯** no canto superior direito da imagem → "Baixar"
  ("Fazendo o download no tamanho original…"). O menu também tem Copiar,
  Compartilhar e Animar.
- **Não funcionam para tirar a imagem da página:** "Copiar" (no navegador do
  app não chega à área de transferência do Windows), a URL da imagem (é
  `blob:`, só existe dentro da página) e enviar da página para um servidor
  local (barrado pelo site, segundo o DefixioTilt).
- Nenhuma marca d'água visível apareceu nas imagens da conta Pro.

## 3. Download sem pedir ao usuário: o vigia

- O navegador embutido do app do Claude abre a janela **"Salvar como"** a cada
  download, e a IA **não a vê**. A extensão Claude in Chrome costuma baixar
  direto, sem janela (ela não estava conectada nestes testes).
- **Técnica (aprendida no DefixioTilt, `docs/DOWNLOADS-E-IA.md`, item 7):**
  enquanto a janela espera, o arquivo **inteiro** já está gravado numa pasta
  temporária, que some quando a janela fecha. Um vigia copia esse arquivo a
  cada 0,2 s, e a importação usa a cópia.
- **A pasta mudou:** o DefixioTilt registrou `Downloads\<guid>.tmp` (22/11).
  Em 17/12 o app gravava em
  **`%APPDATA%\Claude\downloads-under-way\<n>\<guid>`**, sem extensão. A pasta
  foi achada com um rastreador de arquivos novos durante um clique em Baixar;
  os `.tmp` de `%TEMP%` eram de outros programas. → `config.pending_download_dirs`
- Às vezes um clique gera **duas cópias idênticas** (dois GUIDs): a importação
  deduplica pelo conteúdo. → `jobs._candidatos`
- O vigia liga sozinho em `prepare_restyle`/`prepare_animation` (servidor MCP,
  15 min) e desliga ao importar. Na linha de comando: `cli.py vigiar <job_id>`
  em segundo plano antes do clique. A janela "Salvar como" pode ser cancelada
  depois. → `jobs.DownloadWatcher`

## 4. Ambiente e SDK

- **MCP SDK 2.x** renomeou `FastMCP` para `MCPServer`
  (`mcp.server.mcpserver`). O servidor aceita 1.x e 2.x. → `mcp_server.py`
- No 2.x, exceção comum vira só "Error executing tool X": a mensagem útil
  precisa sair como `ToolError`.
- No 1.x, ferramentas síncronas rodam no loop asyncio, onde a API síncrona do
  Playwright não funciona: todo trabalho pesado vai para uma thread
  (`anyio.to_thread`).
- O console do Windows usa cp1252: a CLI reconfigura a saída para UTF-8 (os
  emojis dos estilos quebravam o `print`).
