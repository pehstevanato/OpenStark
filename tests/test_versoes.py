"""Versões: cada uma com a própria voz, nome e jeito de falar."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from stark import cerebro, servidor
from stark.fala.assistente import separar_pedido
from stark.nucleo import versoes
from stark.nucleo.config import ARQUIVO_CHAVES
from stark.nucleo.configuracoes import CAMPOS, salvar_configuracoes


@pytest.fixture(autouse=True)
def limpo():
    antes = {c: os.environ.get(c) for c in CAMPOS}
    arquivo = ARQUIVO_CHAVES.read_bytes() if ARQUIVO_CHAVES.exists() else None
    for c in CAMPOS:
        os.environ.pop(c, None)
    versoes.ARQUIVO.unlink(missing_ok=True)
    yield
    versoes.tirar_imagem()
    versoes.ARQUIVO.unlink(missing_ok=True)
    for c, v in antes.items():
        os.environ.pop(c, None) if v is None else os.environ.__setitem__(c, v)
    ARQUIVO_CHAVES.write_bytes(arquivo) if arquivo is not None else ARQUIVO_CHAVES.unlink(missing_ok=True)


def voz() -> tuple[str, str]:
    return os.environ["STARK_MOTOR_VOZ"], os.environ["STARK_VOZ_FISH"]


def test_cada_versao_guarda_a_propria_voz():
    salvar_configuracoes({"STARK_MOTOR_VOZ": "fish", "STARK_VOZ_FISH": "vozdostark"})
    versoes.trocar("rubro")
    assert voz() == ("fish", versoes.VERSOES["rubro"]["voz"]["STARK_VOZ_FISH"])
    salvar_configuracoes({"STARK_VOZ_FISH": "outra"})
    versoes.trocar("stark")
    assert voz() == ("fish", "vozdostark")
    versoes.trocar("rubro")
    assert voz() == ("fish", "outra"), "a voz escolhida numa versão fica nela"


def test_voltar_a_voz_padrao():
    salvar_configuracoes({"STARK_MOTOR_VOZ": "fish", "STARK_VOZ_FISH": "vozdostark"})
    versoes.voz_padrao()
    assert voz() == ("fish", "vozdostark"), "sem nunca trocar de versão, não apaga a voz do Stark"
    versoes.trocar("rubro")
    salvar_configuracoes({"STARK_MOTOR_VOZ": "piper"})
    versoes.voz_padrao()
    assert voz() == ("fish", versoes.VERSOES["rubro"]["voz"]["STARK_VOZ_FISH"])
    versoes.trocar("stark")
    salvar_configuracoes({"STARK_VOZ_FISH": "outra"})
    versoes.voz_padrao()
    assert voz() == ("fish", "vozdostark")


def test_a_versao_continua_ao_reabrir():
    versoes.trocar("rubro")
    assert "STARK_VERSAO=rubro" in ARQUIVO_CHAVES.read_text(encoding="utf-8")


@pytest.mark.parametrize("nome, fala, pedido", [
    ("Rubro", "Rubro, que horas são?", "que horas são"),
    ("Aurora", "Ei Aurora, abre o YouTube", "abre o YouTube"),
    ("Kaiko", "Caico, vai chover?", "vai chover"),
    ("Kaiko", "Hey Kaiko.", ""),
    ("Dom Rubro", "Dom Rubro toca uma música", "toca uma música"),
])
def test_atende_pelo_nome_escolhido(nome, fala, pedido):
    versoes.trocar("rubro")
    versoes.batizar(nome)
    assert separar_pedido(fala) == pedido


def test_nao_atende_por_outro_nome():
    versoes.trocar("rubro")
    versoes.batizar("Aurora")
    for fala in ("Stark, que horas são?", "Rubro, que horas são?", "Em outubro eu viajo para fora.", "Agora eu vou jantar."):
        assert separar_pedido(fala) is None, fala
    versoes.trocar("stark")
    assert separar_pedido("Stark, que horas são?") == "que horas são"


def test_personalidade_muda_e_as_regras_ficam():
    stark = cerebro.personalidade()
    versoes.trocar("rubro")
    versoes.batizar("Aurora")
    outra = cerebro.personalidade()
    assert "Você é o Stark" in stark and "gênio inventor" in stark
    assert "Você é o Aurora" in outra and "debochado" in outra and "gênio inventor" not in outra
    for p in (stark, outra):
        assert "pergunte antes e só execute depois de um sim claro" in p and "{" not in p


def test_rotas():
    c = TestClient(servidor.app)
    assert [v["id"] for v in c.get("/versoes").json()["versoes"]] == list(versoes.VERSOES)
    assert c.post("/versoes", json={"versao": "nada"}).status_code == 400
    r = c.post("/versoes", json={"versao": "rubro"}).json()
    assert r["atual"] == "rubro" and not r["versoes"][1]["batizada"]
    assert c.patch("/versoes", json={"titulo": "<b>"}).status_code == 400
    assert c.patch("/versoes", json={"titulo": "Aurora"}).json()["versoes"][1] == {"id": "rubro", "nome": "Aurora", "batizada": True}
    e = c.get("/estado").json()
    assert (e["versao"], e["nome"]) == ("rubro", "Aurora")


def test_imagem_do_centro():
    c = TestClient(servidor.app)
    versoes.trocar("rubro")
    assert c.get("/versoes/imagem").status_code == 404
    assert c.put("/versoes/imagem", content=b"<svg/>").status_code == 400
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    assert c.put("/versoes/imagem", content=png).json()["imagem"] is True
    assert c.get("/versoes/imagem").content == png
    versoes.trocar("stark")
    assert c.get("/versoes").json()["imagem"] is False, "a imagem é só daquela versão"
    versoes.trocar("rubro")
    assert c.delete("/versoes/imagem").json()["imagem"] is False
