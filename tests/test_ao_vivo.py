"""Testes ao vivo na NVIDIA (gastam alguns pedidos). Só rodam com STARK_TESTES_AO_VIVO=1 e a chave no chaves.env."""

from __future__ import annotations

import os
import time

import pytest

from conftest import chaves_reais

CHAVE = chaves_reais().get("NVIDIA_API_KEY", "")
pytestmark = pytest.mark.skipif(
    os.environ.get("STARK_TESTES_AO_VIVO") != "1" or not CHAVE, reason="teste ao vivo desligado ou sem chave"
)


@pytest.fixture(autouse=True)
def chave(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", CHAVE)
    monkeypatch.delenv("STARK_MODELO", raising=False)


def test_algum_modelo_candidato_responde_em_portugues():
    from stark.cerebro import Cerebro

    c = Cerebro()
    c.escolher_modelo()
    assert c.modelo, "nenhum modelo candidato respondeu"


def test_conversa_de_verdade_responde_rapido():
    from stark.cerebro import Cerebro

    c = Cerebro()
    c.escolher_modelo()
    inicio = time.perf_counter()
    texto = c.responder("Diga só: sistema online.")
    tempo = time.perf_counter() - inicio
    print(f"modelo {c.modelo}: {tempo:.1f} s -> {texto!r}")
    assert texto and "branco" not in texto and "Não consegui" not in texto, texto
    assert tempo < 20, f"demorou {tempo:.1f} s"
