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


def test_voz_edge_gera_audio_rapido():
    import time

    from stark.fala import voz

    inicio = time.perf_counter()
    audio, taxa = voz.sintetizar_edge("Sistemas online, chefe. Tudo pronto por aqui.")
    tempo = time.perf_counter() - inicio
    print(f"Edge ({voz.voz_atual()}): {len(audio) / taxa:.1f} s de fala gerados em {tempo:.1f} s")
    assert len(audio) / taxa > 1 and tempo < 5


def test_voz_local_piper_baixa_e_fala(monkeypatch):
    """Baixa a voz local para ~/.stark/vozes (só na primeira vez, ~60 MB) e gera uma frase sem internet."""
    import time

    from conftest import PASTA_REAL
    from stark.fala import voz
    from stark.fala.motores import piper

    monkeypatch.setattr(piper, "PASTA_VOZES", PASTA_REAL / ".stark" / "vozes")
    voz.carregar_piper()
    inicio = time.perf_counter()
    audio, taxa = voz.sintetizar_piper("Rodando local, sem internet. Nada mal, hein?")
    tempo = time.perf_counter() - inicio
    print(f"Piper ({voz.voz_piper_atual()}): {len(audio) / taxa:.1f} s de fala gerados em {tempo:.2f} s")
    assert len(audio) / taxa > 1 and tempo < 3


def test_primeira_frase_comeca_logo_com_a_voz_de_verdade():
    from stark.fala import voz

    tocadas = []
    locutor = voz.Locutor(tocar=lambda audio, taxa, parar: tocadas.append(len(audio) / taxa) or True)
    texto = "Diagnóstico completo. Todos os sistemas estão estáveis. Pode mandar o próximo pedido, chefe."
    assert locutor.falar(texto)
    print(f"primeiro som em {locutor.primeiro_som:.2f} s; frases: {[round(t, 1) for t in tocadas]}")
    assert locutor.primeiro_som < 3 and len(tocadas) >= 2


@pytest.mark.parametrize("nome", ["pt-BR-MacerioMultilingualNeural", "pt-BR-ThalitaMultilingualNeural"])
def test_vozes_extras_do_edge_disponiveis(nome):
    """Informativo: diz se essas vozes mais expressivas estão liberadas no Edge gratuito."""
    from stark.fala.motores import edge

    try:
        audio = edge.sintetizar("Teste de voz.", nome)
    except Exception as erro:
        pytest.skip(f"{nome} não está disponível no Edge gratuito: {erro}")
    assert len(audio) > 0


@pytest.mark.parametrize("pedido", [
    "É Miss Fortune, eu já falei, cara, não tem outro nome.",
    "Quero dicas melhores pra jogar contra a Miss Fortune no LoL. Pode pesquisar.",
    "Você conhece o jogo Hollow Knight Silksong? Como derroto a Lace?",
])
def test_pesquisa_de_verdade_antes_de_negar(pedido):
    """O caso real: depois de uma pesquisa inventada no histórico, ele repetia que a campeã não existia."""
    from stark.cerebro import Cerebro

    c = Cerebro()
    c.escolher_modelo()
    c.historico = [
        {"role": "user", "content": "Estou jogando LoL e queria dicas para jogar contra Miss Fortune."},
        {"role": "assistant", "content": "Pesquisei e não achei nada sobre Miss Fortune no League of Legends. Qual é o nome certo?"},
    ]
    inicio = time.perf_counter()
    texto = c.responder(pedido)
    usadas = c.registro[-1]["ferramentas"]
    print(f"{time.perf_counter() - inicio:.1f} s · {usadas} -> {texto!r}")
    assert [u for u in usadas if u["nome"] == "pesquisar_na_web" and u["ok"]], "respondeu sem pesquisar"
    assert "não existe" not in texto and "não achei" not in texto, texto
