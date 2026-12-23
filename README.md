# OpenStark

Assistente pessoal de IA para Windows, em português e com voz. Você diz **"Stark"** e pede: ele responde falando, usa ferramentas (clima, lembretes, apps, volume, pesquisa) e aparece num app próprio com visual de HUD em vermelho e dourado.

Projeto pessoal, não comercial, inspirado na arquitetura do [Open Ultron](https://github.com/codeWithNitish01/OpenUltron).

## Recursos

- **Voz em português:** ativação por "Hey Stark" ou só "Stark", reconhecimento de fala no próprio PC (Whisper large-v3-turbo; nenhum áudio sai dele) e fala em streaming: a primeira frase toca enquanto as outras são geradas. Depois de uma resposta, dá para continuar a conversa por 10 s sem repetir "Stark".
- **Três motores de voz, todos gratuitos:** Edge (vozes neurais da Microsoft, mais naturais, precisa de internet), Piper (roda no PC, sem internet) e XTTS-v2 (opcional, local, pesado, uso não comercial). Se o Edge ou o XTTS falharem, ele usa o Piper sozinho.
- **Interromper:** é só falar por cima, como numa ligação: ele se cala na hora, escuta e atende a correção. Um "aham" ou uma tosse não o tiram do assunto. Use fone de ouvido; sem fone, se ele ouvir a própria voz, volta a exigir o nome. Esc e o botão de parar também valem. Botões separados para microfone e som.
- **Cérebro:** modelos gratuitos da NVIDIA (escolhe o mais rápido ao abrir), com personalidade de gênio inventor confiante e sarcástico.
- **Ferramentas:** clima com chuva hora a hora (Open-Meteo), lembretes, abrir apps e sites, volume e mídia, pesquisa na web e notícias (DuckDuckGo). Ele pesquisa antes de afirmar qualquer fato atual, em vez de inventar.
- **Google Agenda:** lê seus compromissos e cria eventos (abre o Google Agenda preenchido para você salvar).
- **Gmail:** lê e-mails e cria rascunhos. Nunca envia nada sozinho.
- **Controle do PC:** travar a tela, brilho, desligar/reiniciar/suspender e fechar programas (sempre pergunta antes).
- **Memória:** lembra o que você conta sobre você entre conversas ("lembra que eu torço para o Corinthians").
- **Continua a conversa:** ao fechar e abrir, ele retoma o papo de onde parou e sabe procurar conversas de outros dias. Fica tudo em `~/.stark/conversas.jsonl`, no seu PC; apagar um chat apaga de lá também.
- **Chats separados:** botões "Chats" e "Novo chat" acima da conversa, ou por voz ("abre um chat novo sobre viagem", "volta pro chat da viagem"). Cada um tem o próprio assunto; o que ele sabe sobre você vale em todos.
- **Memória dividida com o Claude (opcional):** o que um aprende o outro fica sabendo. Veja [Memória com o Claude](#memória-com-o-claude).
- **Resumo da manhã:** na primeira abertura do dia, de manhã, dá bom dia com clima, agenda, lembretes e e-mails.
- **Bolinha no canto da tela:** uma bolinha redonda, sempre no topo, mostra o que o Stark está fazendo (espera, ouvindo você falar, pensando, falando, mudo). Um clique silencia o microfone, dois cliques abrem o Stark, arrastar muda de lugar e o botão direito abre um menu (inclui esconder). A cor (misto, dourado ou vermelho) e o liga/desliga ficam em Configurações.
- **Modo overlay (HUD):** Ctrl+Alt+H mostra os painéis do Stark por cima de qualquer programa; o resto da tela continua visível e clicável.
- **App:** janela própria (pywebview), com conversa, clima, lembretes e telemetria. Dois visuais: **Núcleo** (anéis e partículas) ou **Holograma** 3D.
- **Versões:** Stark (vermelho e dourado), Rubro (rosa e branco) e duas paródias de robô, BolsoDroid (verde e amarelo) e LulaDroid (vermelho e metal), cada uma com visual, jeito de falar, nome e voz próprios. O nome pode ser trocado, e é por ele que ela atende. Trocar de versão abre um chat novo; voltando a um chat anterior, a conversa continua com a versão em uso.
- **Mudo** pelo botão do campo de texto, pelo topo, clicando no núcleo ou pelo ícone na bandeja.
- **Instância única:** abrir de novo traz a janela que já está aberta. Fechar esconde perto do relógio.

## Requisitos

- Windows 10 ou 11
- [uv](https://docs.astral.sh/uv/) (instala o Python 3.13 e as dependências sozinho)
- Uma chave grátis da NVIDIA em [build.nvidia.com](https://build.nvidia.com)
- Microfone, para a voz

## Como rodar

Dois cliques em **`Iniciar Stark.cmd`**. Na primeira vez ele instala tudo e cria `~/.stark/chaves.env`: coloque a chave lá (`NVIDIA_API_KEY=nvapi-...`) e abra de novo.

Para ver as mensagens no terminal:

```powershell
uv run stark
```

Testes isolados:

```powershell
uv run python -m stark.conversa              # chat pelo terminal
uv run python -m stark.fala.ouvido                # transcreve o que você fala
uv run python -m stark.fala.voz "Olá, chefe."     # fala um texto
uv run python -m stark.fala.voz --listar          # vozes disponíveis
```

## Configurações

Pela engrenagem no app ou no `~/.stark/chaves.env` (fora do repositório):

| Variável | Para que serve |
|---|---|
| `STARK_CIDADE` | Cidade do clima |
| `STARK_MOTOR_VOZ` | `edge` (padrão), `piper` (local, sem internet) ou `xtts` (local, opcional) |
| `FISH_API_KEY` (só no `chaves.env`), `STARK_VOZ_FISH`, `STARK_FISH_VELOCIDADE` | Fish Audio: chave da API, `reference_id` da voz (vazio = padrão) e velocidade |
| `STARK_VOZ_XTTS`, `STARK_XTTS_LICENCA`, `STARK_XTTS_VELOCIDADE`, `STARK_XTTS_DISPOSITIVO` | Voz do XTTS (`Damien Black` ou `ref:arquivo.wav`), aceite da licença (`1`), velocidade e `cpu` (padrão) ou `cuda` |
| `STARK_VOZ`, `STARK_TOM`, `STARK_VELOCIDADE` | Voz do Edge e jeito de falar |
| `STARK_VOZ_PIPER`, `STARK_PIPER_RITMO` | Voz local (`pt_BR-faber-medium`, `cadu`, `jeff` ou `edresson-low`) e ritmo |
| `STARK_SOM`, `STARK_INTERROMPER` | `0` desliga a fala / a interrupção por voz |
| `STARK_MICROFONE`, `STARK_SENSIBILIDADE` | Qual microfone e quão alto precisa falar |
| `STARK_STT_MODELO` | Modelo de reconhecimento de fala (`turbo` padrão: baixa ~560 MB na primeira vez e usa ~2 GB de memória; `small` e `base` são mais leves e entendem menos) |
| `STARK_MODELO` | Modelo da NVIDIA |
| `STARK_VERSAO` | Versão em uso: `stark`, `rubro`, `bolsodroid` ou `luladroid`. Nomes e vozes de cada uma ficam em `~/.stark/versoes.json`. A voz padrão dos droides não vem no repositório: crie `vozes.local.json` na pasta do projeto com `{"bolsodroid": "ID do Fish Audio", "luladroid": "ID do Fish Audio"}` |
| `STARK_VOZ_ATIVA`, `STARK_VISUAL` | Ligar a voz; visual `nucleo` ou `holograma` |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` | Gmail, com uma [senha de app](https://myaccount.google.com/apppasswords) (não a sua senha) |
| `GOOGLE_CALENDAR_ICS` | Endereço secreto iCal da agenda (Configurações da agenda no Google Agenda) |
| `STARK_RESUMO_MANHA` | `0` desliga o resumo da manhã |
| `STARK_MEMORIA_URL`, `STARK_MEMORIA_SENHA` | Memória central; o `Configurar memoria.cmd` preenche |

O que acontece fica em `~/.stark/stark.log`.

## Memória com o Claude

Uma memória central na sua conta gratuita da Cloudflare, que o Stark e o Claude leem e gravam. Rode `Configurar memoria.cmd`: ele abre a página do token, cria o banco e o servidor e mostra o endereço e a chave para colar no Claude (Configurações > Conectores > Adicionar conector personalizado, com a forma de entrar "API key").

- O Stark sincroniza a cada minuto e guarda uma cópia no PC, então funciona sem internet.
- Só os **fatos** vão para lá. As conversas inteiras ficam no PC.
- A memória interna do Claude continua separada: ele usa a central quando acha que deve ou quando você pede.
- A chave dá acesso a todas as suas memórias. Ela fica no `chaves.env`, nunca no repositório.

## Escolher a voz

Rode `Comparar vozes.cmd`: ele gera as mesmas cinco frases em cada voz (Edge, Piper e, se instalado, XTTS), abre uma página para ouvir lado a lado e mostra quanto tempo cada uma levou para gerar. O fator de tempo real abaixo de 1 significa que dá para falar ao vivo.

**XTTS-v2 (opcional):** `uv sync --extra xtts`. O modelo tem ~2 GB e a licença (Coqui CPML) permite só uso **não comercial**; o Stark só o baixa depois que você marcar "Li e aceito a licença do XTTS" nas configurações. Em placa Radeon RX 6000 no Windows o PyTorch oficial não usa a GPU, então o XTTS roda na CPU e pode ficar mais lento que a fala; o Comparar vozes mostra isso.

**Fish Audio (opcional, online):** crie a chave em fish.audio/app/developers e coloque `FISH_API_KEY=...` no `~/.stark/chaves.env` (nunca na interface). O Stark só usa o modelo gratuito `s3-pro-free` (sem garantia de latência, com limites de uso justo que a documentação não detalha) e recusa qualquer modelo pago; liberar o pago exige `STARK_FISH_PAGO=1` de propósito. Se o Fish falhar, cai no Piper. `uv run python -m stark.fala.voz --listar-fish` mostra vozes da comunidade em português; algumas imitam pessoas reais, então use só as originais ou autorizadas. Para ouvir: `uv run python -m stark.fala.comparar_vozes --motores fish --fish ID1,ID2 --abrir` (cada frase é uma chamada à API, e só roda quando você pede).

**Voz imitada de uma gravação:** coloque um `.wav` limpo de 6 a 30 segundos em `~/.stark/referencias` e use `ref:nome.wav` como voz do XTTS. Use apenas a sua voz ou a de quem autorizou. O Stark não vem com voz de ator ou dublador.

## Estrutura

| Pasta ou arquivo | O que faz |
|---|---|
| `stark/__main__.py` | Ponto de entrada |
| `stark/cerebro.py` | Personalidade e conversa com o modelo |
| `stark/servidor.py` | API local que a tela usa |
| `stark/conversa.py` | Chat pelo terminal, para testar sem a janela |
| `stark/nucleo/` | `config` e `configuracoes` (chaves e opções), `estado` (estado ao vivo), `instancia` (só um Stark por vez), `versoes` (visual, voz, nome e jeito de cada versão), `diario` (conversas e chats guardados), `uso` (energia da IA) |
| `stark/fala/` | `ouvido` (microfone), `detector` (separa voz de barulho), `turbo` (reconhecimento de fala), `voz` (escolhe o motor, fala em streaming e interrompe), `motores/` (um arquivo por voz: `edge`, `piper`, `xtts`, `fish`), `assistente` ("Stark" → pedido → resposta) e `comparar_vozes` (`Comparar vozes.cmd`) |
| `stark/ferramentas/` | `base` (registro das ferramentas, clima, web), `agenda`, `gmail`, `controle_pc`, `lembretes`, `memoria`, `conversas` (procura em conversas antigas e troca de chat) e `resumo` |
| `stark/nuvem/` | Memória central: `memoria_worker.js` (servidor na Cloudflare), `esquema.sql` e `instalar` (`Configurar memoria.cmd`) |
| `stark/desktop/` | `janela` (janela do app, bolinha e bandeja), `win32` (mover e redimensionar a janela, recorte redondo da bolinha, modo overlay/HUD) e `inicializacao` (iniciar com o Windows) |
| `stark/interface/` | A tela (HTML, CSS, JS); `cena.js` é o Núcleo, `energia.js` o núcleo das outras versões, `versoes.css` as cores de cada uma e `holograma/` o 3D |
| `stark/interface/vendor/` | three.js, fontes e o modelo 3D, guardados aqui para a tela funcionar sem internet |
| `stark/recursos/` | Ícone do app |
| `tests/` | Testes automáticos |
| `licencas/`, `NOTICE` | Créditos e licença do que foi adaptado do Open Ultron |
| `*.cmd` | Atalhos de duplo clique: iniciar, testar, comparar vozes e configurar a memória central |

Para criar uma versão nova, acrescente uma entrada em `VERSOES` (`stark/nucleo/versoes.py`), as cores em `interface/versoes.css` e a paleta do 3D em `interface/holograma/index.html`.

Para criar uma ferramenta nova, basta escrever uma função com `@ferramenta(...)` em `stark/ferramentas/` (um arquivo novo ou o `base.py`).

## Testes

Dois cliques em `Testar Stark.cmd` rodam tudo e salvam o resultado em `testes-resultado.txt`. Ou, no terminal:

```
uv run pytest -v
```

| Arquivo | O que testa |
|---|---|
| `tests/test_cerebro.py` | Troca de modelo quando a NVIDIA aposenta um (410), ajustes de raciocínio, escolha do mais rápido |
| `tests/test_versoes.py` | Troca de versão, voz e nome de cada uma, e a imagem do centro |
| `tests/test_uso.py` | Bateria da IA (pedidos por minuto) e tokens do dia |
| `tests/test_servidor.py` | Rotas que a janela e o HUD consultam |
| `tests/test_ferramentas.py` | Registro das ferramentas, chuva por hora, confirmações de segurança |
| `tests/test_memoria_agenda_gmail.py` | Memória, agenda (ICS) e Gmail com um servidor falso (nada é enviado) |
| `tests/test_continuidade.py` | Continuar a conversa ao reabrir, chats separados e procurar conversas antigas |
| `tests/test_memoria_central.py` | Sincronização com a memória central e o instalador, com servidores falsos |
| `tests/test_hud_pagina.py` | A página do HUD num navegador de verdade (precisa do Playwright; sem ele, é pulado) |
| `tests/test_bolinha.py` | A bolinha: janela redonda, canto da tela, opção nas configurações e a página num navegador (precisa do Playwright; sem ele, essa parte é pulada) |
| `tests/test_windows.py` | Só no Windows: mover, esticar e recortar janelas, e o HUD inteiro abrindo de verdade |
| `tests/test_ao_vivo.py` | Só com `STARK_TESTES_AO_VIVO=1`: conversa real na NVIDIA (gasta poucos pedidos) |

Os testes usam uma pasta temporária no lugar do `~/.stark`: não mexem nos seus lembretes, memória nem chaves.

## Créditos

A voz local usa o [Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL-3.0); cada voz tem a própria licença, descrita no `MODEL_CARD` dela.
Veja `NOTICE`: o visual Holograma é adaptado do Open Ultron (Apache 2.0) e usa a varredura de cabeça Lee Perry-Smith (CC BY 3.0).
