# OpenStark

Assistente pessoal de IA para Windows, em português e com voz. Você diz **"Stark"** e pede: ele responde falando, usa ferramentas (clima, lembretes, apps, volume, pesquisa) e aparece num app próprio com visual de HUD em vermelho e dourado.

Projeto pessoal, não comercial, inspirado na arquitetura do [Open Ultron](https://github.com/codeWithNitish01/OpenUltron).

## Recursos

- **Voz em português:** palavra de ativação "Stark", reconhecimento de fala local (faster-whisper) e voz neural (edge-tts). Depois de uma resposta, dá para continuar a conversa por 10 s sem repetir "Stark".
- **Cérebro:** Llama 4 Maverick pela API gratuita da NVIDIA, com personalidade de gênio inventor confiante e sarcástico.
- **Ferramentas:** clima com chuva hora a hora (Open-Meteo), lembretes, abrir apps e sites, volume e mídia, pesquisa na web e notícias (DuckDuckGo). Ele pesquisa antes de afirmar qualquer fato atual, em vez de inventar.
- **Google Agenda:** lê seus compromissos e cria eventos (abre o Google Agenda preenchido para você salvar).
- **Gmail:** lê e-mails e cria rascunhos. Nunca envia nada sozinho.
- **Controle do PC:** travar a tela, brilho, desligar/reiniciar/suspender e fechar programas (sempre pergunta antes).
- **Memória:** lembra o que você conta sobre você entre conversas ("lembra que eu torço para o Corinthians").
- **Resumo da manhã:** na primeira abertura do dia, de manhã, dá bom dia com clima, agenda, lembretes e e-mails.
- **Modo overlay (HUD):** Ctrl+Alt+H mostra os painéis do Stark por cima de qualquer programa; o resto da tela continua visível e clicável.
- **App:** janela própria (pywebview), com conversa, clima, lembretes e telemetria. Dois visuais: **Núcleo** (anéis e partículas) ou **Holograma** 3D.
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
uv run python -m stark.ouvido                # transcreve o que você fala
uv run python -m stark.voz "Olá, chefe."     # fala um texto
uv run python -m stark.voz --listar          # vozes disponíveis
```

## Configurações

Pela engrenagem no app ou no `~/.stark/chaves.env` (fora do repositório):

| Variável | Para que serve |
|---|---|
| `STARK_CIDADE` | Cidade do clima |
| `STARK_VOZ`, `STARK_TOM`, `STARK_VELOCIDADE` | Voz e jeito de falar |
| `STARK_MICROFONE`, `STARK_SENSIBILIDADE` | Qual microfone e quão alto precisa falar |
| `STARK_STT_MODELO` | Modelo de reconhecimento de fala (`small` padrão, `base` mais rápido) |
| `STARK_MODELO` | Modelo da NVIDIA |
| `STARK_VOZ_ATIVA`, `STARK_VISUAL` | Ligar a voz; visual `nucleo` ou `holograma` |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` | Gmail, com uma [senha de app](https://myaccount.google.com/apppasswords) (não a sua senha) |
| `GOOGLE_CALENDAR_ICS` | Endereço secreto iCal da agenda (Configurações da agenda no Google Agenda) |
| `STARK_RESUMO_MANHA` | `0` desliga o resumo da manhã |

O que acontece fica em `~/.stark/stark.log`.

## Estrutura

| Arquivo | O que faz |
|---|---|
| `stark/__main__.py` | Ponto de entrada |
| `stark/config.py`, `stark/configuracoes.py` | Configurações e chaves |
| `stark/instancia.py` | Trava para só existir um Stark rodando |
| `stark/cerebro.py` | Personalidade e conversa com o modelo |
| `stark/ferramentas.py`, `stark/lembretes.py` | Ferramentas principais e lembretes |
| `stark/agenda.py`, `stark/gmail.py` | Google Agenda e Gmail |
| `stark/controle_pc.py`, `stark/memoria.py`, `stark/resumo.py` | Controle do PC, memória e resumo do dia |
| `stark/ouvido.py`, `stark/voz.py`, `stark/assistente.py` | Microfone, fala e o ciclo "Stark" → pedido → resposta |
| `stark/servidor.py`, `stark/estado.py` | API local e estado ao vivo |
| `stark/janela.py` | Janela do app e ícone na bandeja |
| `stark/interface/` | A tela (HTML, CSS, JS); `cena.js` é o Núcleo e `holograma/` o 3D |

Para criar uma ferramenta nova, basta escrever uma função com `@ferramenta(...)` em `stark/ferramentas.py`.

## Testes

Dois cliques em `Testar Stark.cmd` rodam tudo e salvam o resultado em `testes-resultado.txt`. Ou, no terminal:

```
uv run pytest -v
```

| Arquivo | O que testa |
|---|---|
| `tests/test_cerebro.py` | Troca de modelo quando a NVIDIA aposenta um (410), ajustes de raciocínio, escolha do mais rápido |
| `tests/test_uso.py` | Bateria da IA (pedidos por minuto) e tokens do dia |
| `tests/test_servidor.py` | Rotas que a janela e o HUD consultam |
| `tests/test_ferramentas.py` | Registro das ferramentas, chuva por hora, confirmações de segurança |
| `tests/test_memoria_agenda_gmail.py` | Memória, agenda (ICS) e Gmail com um servidor falso (nada é enviado) |
| `tests/test_hud_pagina.py` | A página do HUD num navegador de verdade (precisa do Playwright; sem ele, é pulado) |
| `tests/test_windows.py` | Só no Windows: mover, esticar e recortar janelas, e o HUD inteiro abrindo de verdade |
| `tests/test_ao_vivo.py` | Só com `STARK_TESTES_AO_VIVO=1`: conversa real na NVIDIA (gasta poucos pedidos) |

Os testes usam uma pasta temporária no lugar do `~/.stark`: não mexem nos seus lembretes, memória nem chaves.

## Créditos

Veja `NOTICE`: o visual Holograma é adaptado do Open Ultron (Apache 2.0) e usa a varredura de cabeça Lee Perry-Smith (CC BY 3.0).
