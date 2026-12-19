"""Configurações do Stark: pastas, porta, modelo e chaves."""

from __future__ import annotations

import os
from pathlib import Path

PASTA_STARK = Path.home() / ".stark"
ARQUIVO_CHAVES = PASTA_STARK / "chaves.env"

HOST = "127.0.0.1"  # só aceita conexões do próprio PC
PORTA = 8787

URL_NVIDIA = "https://integrate.api.nvidia.com/v1"
# Llama 4 Maverick: multilíngue (fala bem português) e rápido. O Nemotron Lightning não foi treinado em português.
MODELO_PADRAO = "meta/llama-4-maverick-17b-128e-instruct"
MODELOS_RESERVA = ["meta/llama-3.3-70b-instruct"]  # se o principal sair do ar (404)

MODELO_ARQUIVO_CHAVES = """# Chaves do Stark. Este arquivo fica fora do repositório: nunca vai pro GitHub.
NVIDIA_API_KEY=

# Opcional: trocar o modelo da NVIDIA
# STARK_MODELO=meta/llama-4-maverick-17b-128e-instruct

# Cidade padrão para o clima
# STARK_CIDADE=São Paulo

# Voz (veja as opções com: uv run python -m stark.voz --listar)
# STARK_VOZ=pt-BR-AntonioNeural
# STARK_TOM=+0Hz
# STARK_VELOCIDADE=+0%

# Ouvido
# STARK_MICROFONE=          (número ou parte do nome; vazio = padrão do Windows)
# STARK_SENSIBILIDADE=0.01  (aumente se ele dispara com barulho; diminua se não te ouve)
# STARK_STT_MODELO=base     (small entende melhor, mas é ~4x mais lento)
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
