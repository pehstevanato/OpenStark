"""O Stark continua a conversa depois de fechar e abrir, e separa os assuntos em chats."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import resposta_nvidia
from stark import servidor
from stark.cerebro import Ocupado
from stark.ferramentas import conversas
from stark.ferramentas.conversas import buscar_conversas
from stark.nucleo import diario


@pytest.fixture(autouse=True)
def diario_limpo():
    def limpar():
        diario.ARQUIVO_DIARIO.unlink(missing_ok=True)
        diario.ARQUIVO_CHATS.unlink(missing_ok=True)

    limpar()
    yield
    limpar()


def _anotar_em(quando: datetime, voce: str, stark: str) -> None:
    with diario.ARQUIVO_DIARIO.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"quando": quando.isoformat(timespec="seconds"), "voce": voce, "stark": stark}) + "\n")


def test_reabrir_continua_a_conversa(cerebro_falso):
    recebidas = []

    def nvidia(pedido):
        recebidas.append(json.loads(pedido.content)["messages"])
        return resposta_nvidia("Anotado.")

    cerebro_falso(nvidia).responder("Minha prova é na sexta")

    novo = cerebro_falso(nvidia)  # fechou e abriu
    novo.retomar()
    assert [m["texto"] for m in novo.registro] == ["Minha prova é na sexta", "Anotado."]
    novo.responder("Quando é a prova?")
    assert "Minha prova é na sexta" in [m["content"] for m in recebidas[-1]]
    assert "são de antes" in recebidas[-1][0]["content"]


def test_primeira_vez_comeca_vazio_e_sem_aviso(cerebro_falso):
    c = cerebro_falso(lambda p: resposta_nvidia())
    c.retomar()
    assert c.historico == c.registro == []
    assert c._aviso_da_retomada() == ""


def test_apagar_este_chat_apaga_do_diario(cerebro_falso):
    c = cerebro_falso(lambda p: resposta_nvidia("Ok."))
    c.responder("segredo")
    c.esquecer()
    novo = cerebro_falso(lambda p: resposta_nvidia("Ok."))
    novo.retomar()
    assert novo.registro == [] and diario.ler() == []


def test_mensagem_de_outro_dia_mostra_a_data(cerebro_falso):
    ontem = datetime.now() - timedelta(days=1)
    _anotar_em(ontem, "oi", "fala")
    c = cerebro_falso(lambda p: resposta_nvidia())
    c.retomar()
    assert c.registro[0]["hora"] == ontem.strftime("%d/%m %H:%M")


def test_linha_cortada_nao_derruba_o_resto():
    diario.anotar("x", "a", "b", [])
    with diario.ARQUIVO_DIARIO.open("a", encoding="utf-8") as f:
        f.write('{"quando": "2026-12-2\n')
    diario.anotar("x", "c", "d", [])
    assert [t["voce"] for t in diario.ler()] == ["a", "c"]


def test_diario_nao_cresce_para_sempre(monkeypatch):
    monkeypatch.setattr(diario, "LIMITE_TROCAS", 3)
    for i in range(5):
        diario.anotar("x", str(i), "ok", [])
    diario.aparar()
    assert [t["voce"] for t in diario.ler()] == ["2", "3", "4"]


def test_buscar_conversas_por_assunto_e_dia():
    _anotar_em(datetime(2026, 12, 1, 10), "quero viajar para a Bahia", "Boa, axé")
    _anotar_em(datetime(2026, 12, 2, 10), "que horas são", "Dez")
    assert "Bahia" in buscar_conversas("viajar bahia") and "Dez" not in buscar_conversas("viajar bahia")
    assert "Dez" in buscar_conversas(dia="2026-12-02")
    assert "Não achei" in buscar_conversas("dinossauro")


# --- chats ---


def _chamar(nome: str, argumentos: dict) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
        {"id": "1", "type": "function", "function": {"name": nome, "arguments": json.dumps(argumentos)}}]}}], "usage": {}})


def test_chat_novo_nao_leva_o_assunto_do_outro_e_da_para_voltar(cerebro_falso):
    recebidas = []

    def nvidia(pedido):
        recebidas.append(json.loads(pedido.content)["messages"])
        return resposta_nvidia("Ok.")

    c = cerebro_falso(nvidia)
    c.responder("vamos falar de futebol")
    futebol = c.chat
    c.novo_chat()
    assert c.registro == [] and len(diario.listar_chats()) == 1, "chat vazio não entra na lista"
    c.responder("me ajuda com matemática")
    assert "vamos falar de futebol" not in [m["content"] for m in recebidas[-1]]
    assert {x["titulo"] for x in diario.listar_chats()} == {"vamos falar de futebol", "me ajuda com matemática"}
    c.abrir_chat(futebol)
    assert [m["texto"] for m in c.registro] == ["vamos falar de futebol", "Ok."]

    novo = cerebro_falso(nvidia)
    novo.retomar()
    assert novo.chat == futebol, "reabre no chat que estava aberto"


def test_apagar_um_chat_nao_mexe_nos_outros(cerebro_falso):
    c = cerebro_falso(lambda p: resposta_nvidia("Ok."))
    c.responder("fica")
    fica = c.chat
    c.novo_chat()
    c.responder("sai")
    c.esquecer()
    assert [x["id"] for x in diario.listar_chats()] == [fica]
    assert c.registro == [] and c.chat != fica


def test_conversa_guardada_antes_dos_chats_continua_valendo(cerebro_falso):
    _anotar_em(datetime.now(), "antiga", "ok")
    c = cerebro_falso(lambda p: resposta_nvidia("Ok."))
    c.retomar()
    c.responder("continua")
    assert len(diario.listar_chats()) == 1 and diario.listar_chats()[0]["titulo"] == "antiga"


def test_abrir_chat_novo_por_voz(cerebro_falso):
    respostas = [_chamar("novo_chat", {"nome": "Viagem"}), resposta_nvidia("Abrindo."), resposta_nvidia("Bora.")]
    c = cerebro_falso(lambda p: respostas.pop(0))
    antigo = c.chat
    assert c.responder("abre um chat novo sobre viagem") == "Abrindo."
    assert c.chat != antigo and c.registro == []
    c.responder("quero ir pra praia")
    assert diario.listar_chats()[0]["titulo"] == "Viagem" or diario.listar_chats()[1]["titulo"] == "Viagem"
    assert [t["voce"] for t in diario.ler(antigo)] == ["abre um chat novo sobre viagem"]


def test_voltar_por_voz_pergunta_quando_ha_duvida():
    diario.anotar("a", "viagem para a praia", "ok", [])
    diario.anotar("b", "viagem para a serra", "ok", [])
    assert "Pergunte" in conversas.abrir_chat("viagem") and conversas.pegar_troca_pedida() is None
    conversas.abrir_chat("serra")
    assert conversas.pegar_troca_pedida() == "b"


def test_trocar_no_meio_da_resposta_avisa(cerebro_falso):
    c = cerebro_falso(lambda p: resposta_nvidia())
    with c._trava, pytest.raises(Ocupado):
        c.abrir_chat("outro")


def test_rotas_dos_chats(monkeypatch, cerebro_falso):
    c = cerebro_falso(lambda p: resposta_nvidia("Ok."))
    monkeypatch.setattr(servidor, "cerebro", c)
    cliente = TestClient(servidor.app)
    c.responder("primeiro")
    chat = cliente.get("/chats").json()["atual"]
    assert cliente.patch(f"/chats/{chat}", json={"titulo": " Meu chat "}).status_code == 200
    assert cliente.get("/chats").json()["chats"][0]["titulo"] == "Meu chat"
    assert cliente.patch(f"/chats/{chat}", json={"titulo": " "}).status_code == 400
    assert cliente.post("/chats").json()["atual"] != chat
    assert cliente.post(f"/chats/{chat}/abrir").json()["atual"] == chat
    assert cliente.delete(f"/chats/{chat}").status_code == 200
    assert cliente.get("/chats").json()["chats"] == []
    assert cliente.post(f"/chats/{chat}/abrir").status_code == 404
    with c._trava:
        assert cliente.post("/chats").status_code == 409
