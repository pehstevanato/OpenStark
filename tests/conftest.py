"""Configuração dos testes do Stark.

Os testes usam uma pasta pessoal temporária: nada toca no ~/.stark de verdade.
Os testes ao vivo (NVIDIA) leem a chave do chaves.env real só para chamar a API.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

PASTA_REAL = Path.home()
PASTA_TESTE = Path(tempfile.mkdtemp(prefix="stark-testes-"))
os.environ["HOME"] = os.environ["USERPROFILE"] = str(PASTA_TESTE)  # antes de importar o Stark
for variavel in ("STARK_MODELO", "GOOGLE_CALENDAR_ICS", "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD"):
    os.environ.pop(variavel, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
import pytest  # noqa: E402


def chaves_reais() -> dict[str, str]:
    arquivo = PASTA_REAL / ".stark" / "chaves.env"
    chaves = {}
    if arquivo.exists():
        for linha in arquivo.read_text(encoding="utf-8-sig").splitlines():
            if "=" in linha and not linha.strip().startswith("#"):
                nome, valor = linha.split("=", 1)
                chaves[nome.strip()] = valor.strip()
    return chaves


def resposta_nvidia(texto: str = "Terça-feira, chefe.", tokens: tuple[int, int] = (100, 10)) -> httpx.Response:
    return httpx.Response(200, json={
        "choices": [{"message": {"role": "assistant", "content": texto}}],
        "usage": {"prompt_tokens": tokens[0], "completion_tokens": tokens[1]},
    })


@pytest.fixture
def cerebro_falso():
    """Um Cérebro cujo cliente HTTP responde com o que o teste mandar (handler)."""
    from stark.cerebro import Cerebro

    def criar(handler):
        c = Cerebro()
        c.cliente = httpx.Client(base_url="https://nvidia.teste/v1", transport=httpx.MockTransport(handler))
        return c

    os.environ["NVIDIA_API_KEY"] = "chave-de-teste"
    return criar
