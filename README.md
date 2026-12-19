# OpenStark

Assistente pessoal de IA para Windows, em português e com voz. Você diz **"Stark"** e pede: ele responde falando, usa ferramentas (clima, lembretes, apps, volume, pesquisa) e aparece num app próprio com visual de HUD em vermelho e dourado.

Projeto pessoal, não comercial, inspirado na arquitetura do [Open Ultron](https://github.com/codeWithNitish01/OpenUltron).

## Recursos

- **Voz em português:** palavra de ativação "Stark", reconhecimento de fala local (faster-whisper) e voz neural (edge-tts). Depois de uma resposta, dá para continuar a conversa por 10 s sem repetir "Stark".
- **Cérebro:** Llama 4 Maverick pela API gratuita da NVIDIA, com personalidade de gênio inventor confiante e sarcástico.
- **Ferramentas:** clima (Open-Meteo), lembretes, abrir apps e sites, volume e mídia, pesquisa na web (DuckDuckGo).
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

O que acontece fica em `~/.stark/stark.log`.

## Estrutura

| Arquivo | O que faz |
|---|---|
| `stark/__main__.py` | Ponto de entrada |
| `stark/config.py`, `stark/configuracoes.py` | Configurações e chaves |
| `stark/instancia.py` | Trava para só existir um Stark rodando |
| `stark/cerebro.py` | Personalidade e conversa com o modelo |
| `stark/ferramentas.py`, `stark/lembretes.py` | Ferramentas e agenda de lembretes |
| `stark/ouvido.py`, `stark/voz.py`, `stark/assistente.py` | Microfone, fala e o ciclo "Stark" → pedido → resposta |
| `stark/servidor.py`, `stark/estado.py` | API local e estado ao vivo |
| `stark/janela.py` | Janela do app e ícone na bandeja |
| `stark/interface/` | A tela (HTML, CSS, JS); `cena.js` é o Núcleo e `holograma/` o 3D |

Para criar uma ferramenta nova, basta escrever uma função com `@ferramenta(...)` em `stark/ferramentas.py`.

## Créditos

Veja `NOTICE`: o visual Holograma é adaptado do Open Ultron (Apache 2.0) e usa a varredura de cabeça Lee Perry-Smith (CC BY 3.0).
