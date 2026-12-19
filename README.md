# OpenStark

Assistente pessoal de IA em português, com voz. Projeto pessoal, inspirado na arquitetura do [OpenUltron](https://github.com/codeWithNitish01/OpenUltron).

## Fase 1: a base

- Servidor local (FastAPI) em `http://127.0.0.1:8787`
- Cérebro: modelo da NVIDIA (Nemotron), com a personalidade do Stark
- Instância única: abrir o Stark duas vezes não cria dois
- Chaves fora do repositório, em `~/.stark/chaves.env`

## Fase 2: a voz

- Ouvido: microfone + detecção de fala + Whisper em português (`stark/ouvido.py`)
- Ativação: diga **"Stark, que horas são?"** ou **"Stark"**, espere o "Pois não?" e peça (`stark/assistente.py`)
- Voz: vozes neurais da Microsoft via edge-tts (`stark/voz.py`)
- Chat e voz usam o mesmo cérebro e a mesma memória da conversa

Testes isolados:

```powershell
uv run python -m stark.ouvido                 # transcreve o que você fala
uv run python -m stark.voz "Olá, chefe."      # fala um texto
uv run python -m stark.voz --listar           # vozes disponíveis
```

## Fase 3: ferramentas

O modelo recebe a lista de ferramentas, decide quando usar, e o Python executa (`stark/ferramentas.py`).

| Ferramenta | Exemplo |
|---|---|
| `ver_clima` | "Vai chover amanhã?" (Open-Meteo, sem chave) |
| `criar_lembrete` / `listar_lembretes` / `cancelar_lembrete` | "Me lembra de ligar pra minha mãe às 19h" |
| `abrir_app` | "Abre o Spotify" (procura no Menu Iniciar) |
| `abrir_site` | "Abre o YouTube" |
| `pesquisar_na_web` | "Quais as notícias de hoje?" (DuckDuckGo) |

Para criar uma ferramenta nova, basta escrever uma função com `@ferramenta(...)`.

## Como rodar

```powershell
uv run stark
```

Na primeira vez ele cria `~/.stark/chaves.env`. Coloque a chave da NVIDIA lá (`NVIDIA_API_KEY=nvapi-...`) e rode de novo.

Depois abra `http://127.0.0.1:8787/docs` para testar, ou converse pelo terminal:

```powershell
uv run python -m stark.conversa
```

## Estrutura

| Arquivo | O que faz |
|---|---|
| `stark/config.py` | Pastas, porta, modelo e leitura das chaves |
| `stark/instancia.py` | Trava para só existir um Stark rodando |
| `stark/cerebro.py` | Personalidade e conversa com o modelo |
| `stark/servidor.py` | API: `/saude`, `/conversar`, `/esquecer` |
| `stark/__main__.py` | Ponto de entrada (`uv run stark`) |
| `stark/conversa.py` | Chat pelo terminal, para testes |
| `stark/ouvido.py` | Microfone, detecção de fala e transcrição |
| `stark/voz.py` | Texto para fala |
| `stark/ferramentas.py` | Ferramentas que o modelo pode usar |
| `stark/lembretes.py` | Agenda de lembretes e avisos |
| `stark/assistente.py` | Ciclo de voz: "Stark" → pedido → resposta falada |
