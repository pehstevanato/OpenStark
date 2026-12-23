"""Configurações do Stark: pastas, porta, modelo e chaves."""

from __future__ import annotations

import os
from pathlib import Path

PASTA_STARK = Path.home() / ".stark"
ARQUIVO_CHAVES = PASTA_STARK / "chaves.env"

HOST = "127.0.0.1"  # só aceita conexões do próprio PC
PORTA = 8787

URL_NVIDIA = "https://integrate.api.nvidia.com/v1"
# A NVIDIA aposenta modelos (erro 410): os Llama e o Qwen 3.5 saíram do ar em jul/ago de 2026.
# GLM 5.3 Flash: versão rápida, aceita ferramentas; o "pensar" vai no mínimo (reasoning_effort=low).
MODELO_PADRAO = "z-ai/glm-5.3-flash"
# Reservas, na ordem, se o principal sair do ar. Depois delas o Stark consulta a lista da NVIDIA.
MODELOS_RESERVA = ["minimaxai/minimax-m3.1-flash", "nvidia/nemotron-3.5-bolt-e4b", "nvidia/nemotron-3.5-super-vl-120b-a12b"]
# Ao abrir, o Stark testa estes modelos ao mesmo tempo e fica com o mais rápido que respondeu em português.
# (Só quando STARK_MODELO não está definido no chaves.env.)
MODELOS_CANDIDATOS = [MODELO_PADRAO, *MODELOS_RESERVA]

MODELO_ARQUIVO_CHAVES = """# Chaves do Stark. Este arquivo fica fora do repositório: nunca vai pro GitHub.
NVIDIA_API_KEY=

# Opcional: trocar o modelo da NVIDIA
# STARK_MODELO=meta/llama-4-maverick-17b-128e-instruct

# Cidade padrão para o clima
# STARK_CIDADE=São Paulo

# Gmail (ler e criar rascunhos; nunca envia). Use uma "senha de app" do Google:
# myaccount.google.com > Segurança > Verificação em duas etapas > Senhas de app
# GMAIL_ADDRESS=
# GMAIL_APP_PASSWORD=

# Google Agenda: Configurações da agenda > "Endereço secreto no formato iCal"
# GOOGLE_CALENDAR_ICS=

# Resumo da manhã ao abrir o Stark (5h às 12h, uma vez por dia). 0 desliga.
# STARK_RESUMO_MANHA=1

# Memória dividida com o Claude: quem preenche é o "Configurar memoria.cmd"
# STARK_MEMORIA_URL=
# STARK_MEMORIA_SENHA=

# Voz (veja as opções com: uv run python -m stark.fala.voz --listar)
# STARK_VOZ=pt-BR-AntonioNeural
# STARK_TOM=+0Hz
# STARK_VELOCIDADE=+0%

# Ouvido
# STARK_MICROFONE=          (número ou parte do nome; vazio = padrão do Windows)
# STARK_SENSIBILIDADE=0.01  (aumente se ele dispara com barulho; diminua se não te ouve)
# STARK_STT_MODELO=turbo    (small ou base ocupam menos memória, mas entendem bem menos)
# STARK_VOZ_ATIVA=1         (0 desliga a voz e deixa só o chat)
"""


def carregar_chaves() -> bool:
    """Lê ~/.stark/chaves.env para as variáveis de ambiente.

    Na primeira vez cria o arquivo vazio. Devolve True se a chave da NVIDIA existe.
    """
    PASTA_STARK.mkdir(exist_ok=True)
    if not ARQUIVO_CHAVES.exists():
        ARQUIVO_CHAVES.write_text(MODELO_ARQUIVO_CHAVES, encoding="utf-8")
        return False

    for linha in ARQUIVO_CHAVES.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        nome, valor = linha.split("=", 1)
        if valor.strip():
            os.environ.setdefault(nome.strip(), valor.strip())

    return bool(os.environ.get("NVIDIA_API_KEY"))


def modelo_atual() -> str:
    return os.environ.get("STARK_MODELO", MODELO_PADRAO)
