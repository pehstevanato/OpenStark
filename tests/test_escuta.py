"""Escuta: detector de voz, corte das falas e o Whisper turbo."""

from __future__ import annotations

import queue
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from stark.fala import ouvido, turbo
from stark.fala.detector import QUADRO, DetectorDeVoz


def ouvido_com(chances):
    """Um Ouvido sem microfone nem modelo, em que o detector devolve as chances da lista."""
    o = ouvido.Ouvido.__new__(ouvido.Ouvido)
    o.limiar_minimo, o.fila = 0.01, queue.Queue()
    o.pausado, o.mudo = threading.Event(), threading.Event()
    for _ in chances:
        o.fila.put(np.full(QUADRO, 0.1, np.float32))
    restantes = iter(chances)
    o.detector = lambda _quadro: next(restantes)
    o.detector.zerar = lambda: None
    o._ajudante, o._adiantado, o.pedidos = ThreadPoolExecutor(1), None, []

    def reconhecer(audio, antes):
        o.pedidos.append((len(audio) // QUADRO, antes))
        return f"parte{len(o.pedidos)}"

    o._reconhecer = reconhecer
    return o


def test_devolve_a_fala_com_o_comeco_e_espera_o_silencio():
    o = ouvido_com([0.0] * 20 + [0.9] * 30 + [0.0] * 40)
    audio = o.proxima_fala()
    assert len(audio) // QUADRO == ouvido.QUADROS_ANTES + 30 - ouvido.QUADROS_PARA_COMECAR + ouvido.QUADROS_DE_SILENCIO


def test_estalo_curto_nao_vira_fala_e_avisa_que_desistiu():
    eventos = []
    o = ouvido_com([0.9] * 3 + [0.0] * 60)
    assert o.proxima_fala(espera=1.5, ao_comecar=lambda: eventos.append("sim"), ao_desistir=lambda: eventos.append("nao")) is None
    assert eventos == ["sim", "nao"]


def test_fala_no_meio_nao_e_perdida_quando_o_stark_termina():
    fim = threading.Event()
    o = ouvido_com([0.9] * 30 + [0.0] * 30)
    assert o.proxima_fala(cancelar=fim, fator=2.5, ao_comecar=fim.set) is not None


def test_fala_longa_e_transcrita_aos_pedacos_nas_pausas():
    o = ouvido_com([0.9] * 80 + [0.0] * 15 + [0.9] * 40 + [0.0] * 30)
    audio = o.proxima_fala()
    assert o.transcrever(audio) == "parte1 parte2"
    assert o.pedidos[0][1] == "" and o.pedidos[1][1] == "parte1", "o segundo trecho recebe o primeiro como contexto"
    assert sum(n for n, _ in o.pedidos) <= len(audio) // QUADRO + 1


def test_pausa_depois_de_um_trecho_curto_transcreve_tudo_junto():
    o = ouvido_com([0.9] * 20 + [0.0] * 15 + [0.9] * 40 + [0.0] * 30)
    audio = o.proxima_fala()
    texto = o.transcrever(audio)
    assert " " not in texto and o.pedidos[-1][0] > 60


def test_silero_ignora_barulho():
    detector = DetectorDeVoz()
    r = np.random.default_rng(0)
    assert max(detector(np.zeros(QUADRO, np.float32)) for _ in range(20)) < 0.3
    assert np.mean([detector((r.normal(size=QUADRO) * 0.03).astype(np.float32)) for _ in range(60)]) < 0.3


def test_corta_repeticao():
    assert turbo.cortar_repeticao([1, 2, 3, 4, 5, 1, 2, 3, 4, 5]) == [1, 2, 3, 4, 5]
    assert turbo.cortar_repeticao([7, 7, 7]) is None


def test_sem_o_turbo_usa_o_small_ate_baixar(monkeypatch):
    baixou, abertos = threading.Event(), []
    monkeypatch.delenv("STARK_STT_MODELO", raising=False)
    monkeypatch.setattr(ouvido.vocabulario, "carregar", lambda: None)
    monkeypatch.setattr(turbo, "pronto", lambda: False)
    monkeypatch.setattr(turbo, "baixar", lambda: None)
    monkeypatch.setattr(turbo, "WhisperTurbo", lambda: baixou.set() or "turbo")
    monkeypatch.setattr(ouvido, "MotorFasterWhisper", lambda m: abertos.append(m) or m)
    o = ouvido.Ouvido()
    assert abertos == ["small"] and baixou.wait(2)
    for _ in range(50):
        if o.motor == "turbo":
            break
        threading.Event().wait(0.02)
    assert o.motor == "turbo"


def test_download_adulterado_e_recusado(monkeypatch, tmp_path):
    import contextlib

    import httpx

    @contextlib.contextmanager
    def falso(*_a, **_k):
        yield httpx.Response(200, content=b"outra coisa", request=httpx.Request("GET", turbo.URL))

    monkeypatch.setattr(turbo, "PASTA", tmp_path / "whisper-turbo")
    monkeypatch.setattr(httpx, "stream", falso)
    with pytest.raises(RuntimeError, match="diferente"):
        turbo.baixar()
    assert not turbo.pronto() and list(tmp_path.iterdir()) == []


@pytest.fixture
def campeoes(monkeypatch):
    from stark.fala import vocabulario

    monkeypatch.setattr(vocabulario, "_do_assunto", [])
    monkeypatch.setattr(vocabulario, "_aprendidas", [])
    monkeypatch.setattr(vocabulario, "_nomes", ["Darius", "Miss Fortune", "Nami", "Shaco", "Varus", "Yone"])
    return vocabulario


@pytest.mark.parametrize("fala", ["Tô jogando de vários", "Tô jogando de varos", "Tô jogando de varas"])
def test_sugere_o_campeao_que_soa_parecido(campeoes, fala):
    achadas = campeoes.trocas(fala, "Qual é o seu campeão?")
    assert (fala.rindex(" ") + 1, len(fala), "Varus", 5.0) in achadas


def test_fora_do_assunto_ou_com_nome_certo_nao_sugere(campeoes):
    assert "Varus" not in [t[2] for t in campeoes.trocas("Tenho vários amigos", "Vai chover hoje.")]
    assert "Yone" not in [t[2] for t in campeoes.trocas("Vou de Yone", "Qual é o seu campeão?")]
    assert campeoes.assunto("estou contra Miss Fortune") and not campeoes.assunto("que horas são")


@pytest.mark.parametrize("nota_do_nome,esperado", [(-12.0, "de Varus"), (-30.0, "de vários")])
def test_o_audio_decide_entre_o_nome_e_a_palavra_comum(nota_do_nome, esperado):
    modelo = turbo.WhisperTurbo.__new__(turbo.WhisperTurbo)
    modelo._combina = lambda texto, *_: nota_do_nome if "Varus" in texto else -10.0
    assert modelo._conferir_nomes("de vários", [(3, 9, "Varus", 5.0)], "", None, None) == esperado


def test_lista_de_campeoes_vem_da_riot_e_fica_guardada(monkeypatch, tmp_path):
    import httpx

    from stark.fala import vocabulario

    def get(url, **_):
        dados = ["16.24.1", "16.23.1"] if url.endswith("versions.json") else {"data": {"Varus": {"name": "Varus"}, "Locke": {"name": "Locke"}}}
        return httpx.Response(200, json=dados, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(vocabulario, "ARQUIVO", tmp_path / "campeoes.json")
    monkeypatch.setattr(vocabulario, "_nomes", [])
    vocabulario._atualizar()
    monkeypatch.setattr(vocabulario, "_nomes", [])
    vocabulario.carregar()
    assert vocabulario._nomes == ["Locke", "Varus"]


def test_vale_para_qualquer_assunto_e_para_girias(campeoes, monkeypatch):
    def sugeridas(fala, contexto=""):
        return {(fala[c:f], palavra) for c, f, palavra, _ in campeoes.trocas(fala, contexto)}

    assert ("tanca", "tankar") in sugeridas("esse chefe não dá pra tanca") or ("tancar", "tankar") in sugeridas("não dá pra tancar")
    assert ("malenha", "Malenia") in sugeridas("morri pra malenha", "O chefe mais difícil de Elden Ring é a Malenia, sem dúvida.")
    monkeypatch.setattr(campeoes, "_do_assunto", ["Radahn"])
    assert ("Radan", "Radahn") in sugeridas("cheguei no Radan")


def test_le_a_lista_do_modelo_mesmo_baguncada():
    from stark.fala import vocabulario

    assert vocabulario.ler_lista('1. Malenia, "Radahn"\n- Elden Ring; Malenia, isto aqui é uma frase inteira que não serve') == [
        "Malenia", "Radahn", "Elden Ring"]
    assert vocabulario.ler_lista("NADA") == []


def test_aprende_as_palavras_do_assunto(monkeypatch, tmp_path):
    import httpx

    from stark.fala import vocabulario

    resposta = {"choices": [{"message": {"content": "Malenia, Radahn"}}], "usage": {}}
    monkeypatch.setenv("NVIDIA_API_KEY", "chave-de-teste")
    monkeypatch.setattr(httpx, "post", lambda url, **_: httpx.Response(200, json=resposta, request=httpx.Request("POST", url)))
    monkeypatch.setattr(vocabulario, "ARQUIVO_APRENDIDAS", tmp_path / "vocabulario.json")
    monkeypatch.setattr(vocabulario, "_aprendidas", ["Hornet"])
    monkeypatch.setattr(vocabulario, "_do_assunto", [])
    vocabulario._listar_assunto("tô jogando Elden Ring", "modelo")
    assert vocabulario._do_assunto == ["Malenia", "Radahn"] and vocabulario._aprendidas == ["Malenia", "Radahn", "Hornet"]
