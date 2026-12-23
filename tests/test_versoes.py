"""Versões: cada uma com a própria voz, nome e jeito de falar."""

from __future__ import annotations

import json
import os

import pytest
from fastapi.testclient import TestClient

from conftest import resposta_nvidia
from stark import cerebro, servidor
from stark.fala.assistente import separar_pedido
from stark.nucleo import diario, versoes
from stark.nucleo.config import ARQUIVO_CHAVES
from stark.nucleo.configuracoes import CAMPOS, salvar_configuracoes


@pytest.fixture(autouse=True)
def limpo(monkeypatch, tmp_path):
    antes = {c: os.environ.get(c) for c in CAMPOS}
    monkeypatch.setattr(versoes, "VOZES_LOCAIS", tmp_path / "vozes.local.json")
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


@pytest.mark.parametrize("versao, fala, pedido", [
    ("bolsodroid", "BolsoDroid, que horas são?", "que horas são"),
    ("bolsodroid", "Bolso Droid, abre o YouTube", "abre o YouTube"),
    ("luladroid", "Lula droide, vai chover?", "vai chover"),
    ("luladroid", "O Lula falou ontem na televisão.", None),
    ("bolsodroid", "O bolso da minha calça rasgou.", None),
])
def test_nome_dos_droides_sai_junto_ou_separado(versao, fala, pedido):
    versoes.trocar(versao)
    assert separar_pedido(fala) == pedido


def test_voz_dos_droides_vem_do_arquivo_local():
    salvar_configuracoes({"STARK_MOTOR_VOZ": "fish", "STARK_VOZ_FISH": "vozdostark"})
    versoes.trocar("luladroid")
    assert os.environ["STARK_VOZ_FISH"] != "vozdostark", "sem o arquivo, não herda a voz de outra versão"
    versoes.VOZES_LOCAIS.write_text(json.dumps({"luladroid": "abc123", "bolsodroid": "def456"}), encoding="utf-8")
    versoes.voz_padrao()
    assert voz() == ("fish", "abc123")
    versoes.trocar("bolsodroid")
    assert voz() == ("fish", "def456")


def test_droides_sao_parodia_com_as_mesmas_regras():
    for versao in ("bolsodroid", "luladroid"):
        versoes.trocar(versao)
        p = cerebro.personalidade()
        assert "robô de paródia" in p and versoes.REGRAS_DA_PARODIA in p and "gênio inventor" not in p
    versoes.trocar("rubro")
    assert "paródia" not in cerebro.personalidade()


def test_toda_versao_tem_cores_em_cada_tela():
    pasta = servidor.Path(servidor.__file__).parent / "interface"
    for versao in versoes.VERSOES:
        if versao == "stark":
            continue
        for arquivo in ("versoes.css", "hud.css", "bolinha.css"):
            assert f"[data-versao={versao}]" in (pasta / arquivo).read_text(encoding="utf-8"), (versao, arquivo)
        for arquivo in ("energia.js", "holograma/index.html"):
            assert f"  {versao}: {{" in (pasta / arquivo).read_text(encoding="utf-8"), (versao, arquivo)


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


@pytest.mark.parametrize("versao", list(versoes.VERSOES))
def test_cada_personagem_sabe_quem_e(versao, monkeypatch, cerebro_da_tela):
    from stark.ferramentas import memoria

    monkeypatch.setattr(memoria, "resumo_da_memoria", lambda: " O usuário tem um assistente de voz chamado Stark.")
    versoes.trocar(versao)
    cerebro_da_tela.responder("oi, quem é você?")
    sistema = cerebro_da_tela.recebidas[-1][0]["content"]
    meu = versoes.nome()
    assert f"Você é o {meu}" in sistema
    assert sistema.index("chamado Stark") < sistema.index(f"Quem você é: {meu}"), "a identidade vem depois da memória"
    trecho = sistema[sistema.index("Quem você é:"):]
    outros = trecho[trecho.index("fantasia de outro."):trecho.index("são outros personagens")]
    assert meu not in outros and all(versoes.nome(v) in outros for v in versoes.VERSOES if v != versao)


def test_cada_personagem_tem_o_proprio_vocabulario():
    marcas = {"stark": "relaxa", "rubro": "moleque", "bolsodroid": "talkey", "luladroid": "companheiro"}
    assert set(marcas) == set(versoes.VERSOES)
    for versao, marca in marcas.items():
        versoes.trocar(versao)
        fala = versoes.identidade().split("Como você fala")[1]
        assert marca in fala
        assert not any(outra in fala for v, outra in marcas.items() if v != versao), versao
        assert not any(versoes.nome() in exemplo for exemplo in versoes.VERSOES[versao]["falas"][1]), "dizer o próprio nome interrompe a fala"


def test_conversa_antiga_mostra_quem_respondeu(cerebro_da_tela):
    from stark.ferramentas.conversas import buscar_conversas

    versoes.trocar("luladroid")
    cerebro_da_tela.responder("vamos falar de churrasco")
    versoes.trocar("bolsodroid")
    achado = buscar_conversas("churrasco")
    assert "LulaDroid: Ok." in achado and "você é BolsoDroid" in achado


# --- chats ---


@pytest.fixture
def cerebro_da_tela(monkeypatch, cerebro_falso):
    """O cérebro que o servidor usa, com um diário vazio e guardando o que foi mandado para o modelo."""
    def limpar():
        diario.ARQUIVO_DIARIO.unlink(missing_ok=True)
        diario.ARQUIVO_CHATS.unlink(missing_ok=True)

    limpar()
    recebidas = []

    def nvidia(pedido):
        recebidas.append(json.loads(pedido.content)["messages"])
        return resposta_nvidia("Ok.")

    c = cerebro_falso(nvidia)
    c.recebidas = recebidas
    monkeypatch.setattr(servidor, "cerebro", c)
    yield c
    limpar()


def test_trocar_de_versao_abre_chat_novo_e_da_para_voltar(cerebro_da_tela):
    c, cliente = cerebro_da_tela, TestClient(servidor.app)
    c.responder("vamos falar de futebol")
    futebol = c.chat
    cliente.post("/versoes", json={"versao": "rubro"})
    assert c.chat != futebol and cliente.get("/historico").json()["mensagens"] == []
    assert [x["id"] for x in cliente.get("/chats").json()["chats"]] == [futebol], "o chat anterior continua na lista"

    c.responder("oi")
    assert "vamos falar de futebol" not in [m["content"] for m in c.recebidas[-1]]
    assert "outro jeito de falar" not in c.recebidas[-1][0]["content"]

    assert cliente.post(f"/chats/{futebol}/abrir").status_code == 200
    c.responder("e o Corinthians?")
    sistema, *conversa = c.recebidas[-1]
    assert "vamos falar de futebol" in [m["content"] for m in conversa]
    assert "Você é o Rubro" in sistema["content"] and "respostas anteriores foi de Stark" in sistema["content"]
    respostas = [m["nome"] for m in cliente.get("/historico").json()["mensagens"] if m["autor"] == "stark"]
    assert respostas == ["Stark", "Rubro"]


def test_quem_respondeu_continua_marcado_ao_reabrir(cerebro_da_tela, cerebro_falso):
    versoes.trocar("rubro")
    cerebro_da_tela.responder("oi")
    versoes.trocar("stark")
    novo = cerebro_falso(lambda p: resposta_nvidia())
    novo.retomar()
    assert [m["versao"] for m in novo.registro] == ["rubro", "rubro"]


def test_escolher_a_mesma_versao_nao_muda_de_chat(cerebro_da_tela):
    cerebro_da_tela.responder("oi")
    chat = cerebro_da_tela.chat
    TestClient(servidor.app).post("/versoes", json={"versao": "stark"})
    assert cerebro_da_tela.chat == chat


def test_trocar_de_versao_no_meio_da_resposta_avisa(cerebro_da_tela):
    with cerebro_da_tela._trava:
        assert TestClient(servidor.app).post("/versoes", json={"versao": "rubro"}).status_code == 409
    assert versoes.atual() == "stark"
