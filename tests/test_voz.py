"""Voz: frases, fala em streaming, interrupção, botão de som, motores e "Hey Stark"."""

from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from stark.fala import assistente
from stark.fala import voz
from stark.fala.assistente import Assistente, separar_pedido


def test_divide_em_frases_e_junta_as_curtinhas():
    texto = "Pronto. O clima em São Paulo está em 26 graus, garoa fraca! Leve um guarda-chuva, chefe?"
    assert voz.dividir_em_frases(texto) == [
        "Pronto. O clima em São Paulo está em 26 graus, garoa fraca!",
        "Leve um guarda-chuva, chefe?",
    ]
    longa = "Primeiro, " + ", ".join(["mais um detalhe técnico"] * 20) + "."
    partes = voz.dividir_em_frases(longa)
    assert len(partes) > 1 and all(len(p) <= 220 for p in partes)
    assert voz.dividir_em_frases("   ") == []


class Gravador:
    def __init__(self, atraso=0.15, parar_na=None):
        self.atraso, self.parar_na = atraso, parar_na
        self.sintetizadas, self.tocadas, self.tempos = [], [], []

    def sintetizar(self, frase):
        time.sleep(self.atraso)
        self.sintetizadas.append(frase)
        return np.zeros(100, dtype=np.float32), 22050

    def tocar(self, audio, taxa, parar):
        self.tempos.append(time.perf_counter())
        self.tocadas.append(self.sintetizadas[len(self.tocadas)])
        if self.parar_na == len(self.tocadas):
            parar.set()
            return False
        time.sleep(0.2)
        return True


FRASES = "Primeira frase bem completa. Segunda frase bem completa. Terceira frase bem completa."


def test_comeca_a_falar_antes_de_gerar_tudo():
    g = Gravador(atraso=0.15)
    locutor = voz.Locutor(g.sintetizar, g.tocar)
    inicio = time.perf_counter()
    assert locutor.falar(FRASES) is True
    assert len(g.tocadas) == 3
    assert locutor.primeiro_som < 0.3, "a primeira frase tem que tocar logo, sem esperar as outras"
    assert g.tempos[0] - inicio < 0.3


def test_interromper_para_na_hora_e_nao_toca_o_resto():
    g = Gravador(atraso=0.05, parar_na=2)
    assert voz.Locutor(g.sintetizar, g.tocar).falar(FRASES) is False
    assert len(g.tocadas) == 2


def test_parar_enquanto_gera_a_primeira_frase():
    parar = threading.Event()
    g = Gravador(atraso=1.0)
    threading.Timer(0.2, parar.set).start()
    inicio = time.perf_counter()
    assert voz.Locutor(g.sintetizar, g.tocar).falar(FRASES, parar) is False
    assert time.perf_counter() - inicio < 1.5 and g.tocadas == []


def test_erro_na_sintese_aparece():
    def quebra(_):
        raise RuntimeError("sem internet")

    with pytest.raises(RuntimeError, match="sem internet"):
        voz.Locutor(quebra, lambda *a: True).falar("Oi, tudo certo por aí?")


def test_som_desligado_nao_fala(monkeypatch):
    monkeypatch.setenv("STARK_SOM", "0")
    chamado = []
    monkeypatch.setattr(voz.locutor, "falar", lambda *a: chamado.append(a))
    assert voz.falar("Isso não deve tocar.") is True and chamado == []


def test_edge_falhou_cai_para_a_voz_local(monkeypatch):
    monkeypatch.setenv("STARK_MOTOR_VOZ", "edge")
    monkeypatch.setattr(voz, "sintetizar_edge", lambda f: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(voz, "sintetizar_piper", lambda f: (np.ones(5, np.float32), 22050))
    audio, taxa = voz.sintetizar_frase("Teste.")
    assert taxa == 22050 and len(audio) == 5


def test_motor_local_escolhido(monkeypatch):
    monkeypatch.setenv("STARK_MOTOR_VOZ", "piper")
    monkeypatch.setattr(voz, "sintetizar_edge", lambda f: pytest.fail("não era para usar o Edge"))
    monkeypatch.setattr(voz, "sintetizar_piper", lambda f: (np.ones(3, np.float32), 22050))
    assert voz.sintetizar_frase("Teste.")[1] == 22050
    monkeypatch.setenv("STARK_VOZ_PIPER", "voz-que-nao-existe")
    assert voz.voz_piper_atual() == voz.VOZ_PIPER_PADRAO


@pytest.mark.parametrize("fala,pedido", [
    ("Hey Stark, que horas são?", "que horas são"),
    ("Ei, Stark! Abre o Spotify", "Abre o Spotify"),
    ("heystark toca música", "toca música"),
    ("Hey, Star. Qual o clima?", "Qual o clima"),
    ("Starki, abre o Spotify", "abre o Spotify"),
    ("Stark", ""),
    ("Stark, liga a luz", "liga a luz"),
])
def test_hey_stark(fala, pedido):
    assert separar_pedido(fala) == pedido


@pytest.mark.parametrize("fala", ["E aí, tudo bem?", "Estar aqui é bom", "vou estar lá às três", "Ei, me passa o sal"])
def test_nao_chama_sem_o_nome(fala):
    assert separar_pedido(fala) is None


class OuvidoFalso:
    """Microfone de mentira: devolve as falas da lista e depois fica em silêncio."""

    def __init__(self, falas):
        self.falas = list(falas)
        self.pausado, self.mudo = threading.Event(), threading.Event()
        self.pausado_durante_a_fala = None
        self.fatores = []

    def proxima_fala(self, espera=None, cancelar=None, fator=1.0, ao_comecar=None, ao_desistir=None):
        self.fatores.append(fator)
        if self.falas:
            time.sleep(0.05)
            if ao_comecar:
                ao_comecar()
            return self.falas.pop(0)
        while cancelar is not None and not cancelar.is_set():
            time.sleep(0.02)
        return None

    def transcrever(self, audio):
        return audio

    def limpar(self):
        pass


def fala_longa(monkeypatch, gravar):
    def falar(texto, parar):
        gravar.append(texto)
        for _ in range(100):  # ~2 s de "fala", parando se pedirem
            if parar.is_set():
                return False
            time.sleep(0.02)
        return True

    monkeypatch.setattr(voz, "falar", falar)


def test_dizer_stark_no_meio_da_fala_interrompe_e_guarda_o_pedido(monkeypatch):
    monkeypatch.setenv("STARK_INTERROMPER", "1")
    fala_longa(monkeypatch, [])
    a = Assistente(cerebro=None)
    a.ouvido = OuvidoFalso(["aham", "Hey Stark, para e me diz as horas"])
    inicio = time.perf_counter()
    assert a.falar("Uma resposta bem comprida...", vigiar=True) is False
    assert time.perf_counter() - inicio < 1.5
    assert a.pendente == "para e me diz as horas"
    assert a.ouvido.fatores[0] > 1, "durante a fala ele tem que exigir voz mais alta que o eco"


def test_falar_por_cima_interrompe_sem_dizer_o_nome(monkeypatch):
    fala_longa(monkeypatch, [])
    a = Assistente(cerebro=None)
    a.ouvido = OuvidoFalso(["não, eu quis dizer amanhã"])
    assert a.falar("Hoje vai chover o dia todo.", vigiar=True) is False
    assert a.pendente == "não, eu quis dizer amanhã" and not voz.pausa.is_set()


def test_eco_nao_interrompe_e_depois_so_o_nome_vale(monkeypatch):
    fala_longa(monkeypatch, [])
    a = Assistente(cerebro=None)
    a.ouvido = OuvidoFalso(["a previsão para amanhã é de sol", "outra coisa qualquer que ele ouviu"])
    assert a.falar("Então, a previsão para amanhã é de sol.", vigiar=True) is True and a.pendente is None


def test_correcao_com_palavras_da_resposta_nao_e_eco():
    resposta = "Então vou dar dicas que servem pra vários campeões. É só não ficar agrupado."
    assert not assistente.e_eco("Não é vários, é vários,", resposta)
    assert assistente.e_eco("vou dar dicas que servem pra vários", resposta)


@pytest.mark.parametrize("fala", ["Aham.", "Uhum, sei.", "Tá, entendi.", ""])
def test_acompanhar_nao_interrompe(monkeypatch, fala):
    fala_longa(monkeypatch, [])
    a = Assistente(cerebro=None)
    a.ouvido = OuvidoFalso([fala])
    assert a.falar("Uma explicação comprida.", vigiar=True) is True
    assert a.pendente is None and not voz.pausa.is_set()


def test_sim_para_a_pergunta_final_e_resposta(monkeypatch):
    fala_longa(monkeypatch, [])
    monkeypatch.setattr(voz.locutor, "ditas", ["Quer que eu desligue o PC?"])
    a = Assistente(cerebro=None)
    a.ouvido = OuvidoFalso(["Sim."])
    assert a.falar("Já está tarde. Quer que eu desligue o PC?", vigiar=True) is False and a.pendente == "Sim."


@pytest.mark.parametrize("fala", ["Para, para.", "Stark, chega!", "Espera aí"])
def test_mandar_calar_so_para(monkeypatch, fala):
    fala_longa(monkeypatch, [])
    a = Assistente(cerebro=None)
    a.ouvido = OuvidoFalso([fala])
    assert a.falar("Uma explicação comprida.", vigiar=True) is False and a.pendente is None


def test_pausa_congela_a_fala_e_continua(monkeypatch):
    import sys
    import types

    escritos = []

    class Saida:
        def __init__(self, **_): ...
        def __enter__(self): return self
        def __exit__(self, *_): ...
        def abort(self): ...
        def write(self, bloco): escritos.append(len(bloco))

    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(OutputStream=Saida))
    voz.pausa.set()
    fio = threading.Thread(target=voz.tocar, args=(np.zeros(voz.BLOCO * 3), 24000, threading.Event()))
    fio.start()
    time.sleep(0.1)
    assert escritos == []
    voz.pausa.clear()
    fio.join(2)
    assert len(escritos) == 3


@pytest.mark.parametrize("fala,falta", [
    ("O nome dele é...", True), ("O nome dele é El", True), ("Soletrando L, O, C", True), ("Abre o", True),
    ("Que horas são?", False), ("Abre o Spotify.", False), ("Não, valeu.", False), ("", False),
])
def test_sabe_quando_a_frase_parou_no_meio(fala, falta):
    assert assistente.parece_incompleta(fala) is falta


def test_junta_letras_soletradas():
    assert assistente.juntar_letras("O nome dele é L, O, C, K, E.") == "O nome dele é Locke."
    assert assistente.juntar_letras("L-O-C-K-E") == "Locke"
    assert assistente.juntar_letras("Joga com o L O C K E agora") == "Joga com o Locke agora"
    assert assistente.juntar_letras("É L, pó, C, K, E.") == "É L, pó, C, K, E."  # uma letra saiu errada: o cérebro resolve
    assert assistente.juntar_letras("Eu e o Zé e a Ana") == "Eu e o Zé e a Ana"


def test_espera_o_resto_da_frase():
    a = Assistente(cerebro=None)
    falas = iter(["O nome dele é", "L, O, C,", "K, E."])
    a.ouvido = OuvidoFalso([np.ones(10), np.ones(10)])
    a.ouvido.transcrever = lambda audio: next(falas)
    assert a._transcrever_ate_o_fim(np.ones(10)) == "O nome dele é Locke."


def test_chat_digitado_pausa_o_microfone_e_botao_interrompe(monkeypatch):
    pausado = []

    def falar(texto, parar):
        pausado.append(a.ouvido.pausado.is_set())
        for _ in range(100):
            if parar.is_set():
                return False
            time.sleep(0.02)
        return True

    monkeypatch.setattr(voz, "falar", falar)
    a = Assistente(cerebro=None)
    a.ouvido = OuvidoFalso([])
    monkeypatch.setattr(assistente, "assistente_atual", a)
    threading.Timer(0.3, assistente.interromper_fala).start()
    assert a.falar("Resposta do chat.") is False
    assert pausado == [True] and not a.ouvido.pausado.is_set()


def test_botao_de_som(monkeypatch):
    from stark.nucleo.estado import estado

    a = Assistente(cerebro=None)
    a.ouvido = OuvidoFalso([])
    monkeypatch.setattr(assistente, "assistente_atual", a)
    assistente.definir_som(False)
    assert estado.som is False and voz.som_ligado() is False
    monkeypatch.setattr(voz, "falar", lambda *a: pytest.fail("com o som desligado não pode falar"))
    assert a.falar("Nada.") is True
    assistente.definir_som(True)
    assert estado.som is True and voz.som_ligado() is True


def test_rotas_de_som_e_parar():
    from fastapi.testclient import TestClient

    from stark import servidor

    c = TestClient(servidor.app)
    assert c.post("/som", json={"ligado": False}).json() == {"som": False}
    assert c.get("/estado").json()["som"] is False
    assert c.post("/som", json={"ligado": True}).json() == {"som": True}
    assert c.post("/parar").status_code == 200


def test_configuracoes_de_voz_validam():
    from stark.nucleo.configuracoes import salvar_configuracoes

    salvar_configuracoes({"STARK_MOTOR_VOZ": "piper", "STARK_VOZ_PIPER": "pt_BR-cadu-medium", "STARK_INTERROMPER": "0"})
    assert voz.motor_atual() == "piper" and voz.voz_piper_atual() == "pt_BR-cadu-medium"
    with pytest.raises(ValueError):
        salvar_configuracoes({"STARK_MOTOR_VOZ": "voz-clonada"})
    salvar_configuracoes({"STARK_MOTOR_VOZ": "edge", "STARK_VOZ_PIPER": "pt_BR-faber-medium", "STARK_INTERROMPER": "1"})
