"""Fish Audio: o que dá para garantir sem chave e sem gastar (servidor falso no lugar da API)."""

from __future__ import annotations

import io
import json
import wave

import httpx
import numpy as np
import pytest

from stark.nucleo import configuracoes
from stark.fala import voz
from stark.fala.motores import fish


def _wav(taxa: int = 24000, amostras: int = 2400) -> bytes:
    saida = io.BytesIO()
    with wave.open(saida, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes((np.sin(np.linspace(0, 200, amostras)) * 8000).astype(np.int16).tobytes())
    return saida.getvalue()


@pytest.fixture
def api(monkeypatch):
    """Troca a API por um servidor falso e guarda o que o Stark mandou."""
    pedidos: list[httpx.Request] = []
    resposta = {"status": 200, "corpo": _wav()}

    def tratar(req: httpx.Request) -> httpx.Response:
        pedidos.append(req)
        return httpx.Response(resposta["status"], content=resposta["corpo"])

    cliente = httpx.Client(base_url=fish.FISH_URL, transport=httpx.MockTransport(tratar))
    monkeypatch.setattr(fish, "_cliente_fish", lambda: cliente)
    monkeypatch.setattr(fish, "_fish_parado", "")
    monkeypatch.setenv("FISH_API_KEY", "chave-de-teste")
    monkeypatch.delenv("STARK_VOZ_FISH", raising=False)
    monkeypatch.delenv("STARK_FISH_MODELO", raising=False)
    monkeypatch.delenv("STARK_FISH_PAGO", raising=False)
    voz._avisou_motor.clear()
    return pedidos, resposta


def test_sempre_manda_o_modelo_gratuito_no_cabecalho(api):
    pedidos, _ = api
    audio, taxa = voz.sintetizar_fish("Olá, Pedro.")
    req = pedidos[0]
    assert req.headers["model"] == "s3-pro-free"  # sem o cabeçalho a API usa o s3-pro, que é pago
    assert req.headers["authorization"] == "Bearer chave-de-teste"
    corpo = json.loads(req.content)
    assert corpo["text"] == "Olá, Pedro." and corpo["format"] == "wav" and corpo["language"] == "pt-BR"
    assert "reference_id" not in corpo and taxa == 24000 and len(audio) == 2400 and audio.dtype == np.float32


def test_modelo_pago_e_recusado_antes_de_chamar(api, monkeypatch):
    pedidos, _ = api
    for pago in ("s3-pro", "qualquer-coisa", "s2-pro"):
        monkeypatch.setenv("STARK_FISH_MODELO", pago)
        with pytest.raises(RuntimeError, match="pago"):
            voz.sintetizar_fish("oi")
    assert pedidos == []  # nenhuma chamada saiu


def test_modelo_pago_so_com_liberacao_explicita(api, monkeypatch):
    pedidos, _ = api
    monkeypatch.setenv("STARK_FISH_MODELO", "s3-pro")
    monkeypatch.setenv("STARK_FISH_PAGO", "1")
    voz.sintetizar_fish("oi")
    assert pedidos[0].headers["model"] == "s3-pro"


def test_reference_id_e_velocidade_so_vao_quando_definidos(api, monkeypatch):
    pedidos, _ = api
    monkeypatch.setenv("STARK_VOZ_FISH", "abc123def456")
    monkeypatch.setenv("STARK_FISH_VELOCIDADE", "1.1")
    voz.sintetizar_fish("oi")
    corpo = json.loads(pedidos[0].content)
    assert corpo["reference_id"] == "abc123def456" and corpo["prosody"] == {"speed": 1.1}


def test_sem_chave_explica_e_nao_chama(api, monkeypatch):
    pedidos, _ = api
    monkeypatch.delenv("FISH_API_KEY")
    with pytest.raises(RuntimeError, match="FISH_API_KEY"):
        voz.sintetizar_fish("oi")
    assert pedidos == []


@pytest.mark.parametrize("status", [401, 402, 403])
def test_conta_recusou_para_de_insistir_e_cai_no_piper(api, monkeypatch, status):
    pedidos, resposta = api
    resposta["status"] = status
    monkeypatch.setenv("STARK_MOTOR_VOZ", "fish")
    monkeypatch.setattr(voz, "sintetizar_piper", lambda f: ("piper", 22050))
    assert voz.sintetizar_frase("oi") == ("piper", 22050)
    assert voz.sintetizar_frase("de novo") == ("piper", 22050)
    assert len(pedidos) == 1  # a segunda frase nem tentou o Fish


@pytest.mark.parametrize("status", [429, 503])
def test_limite_de_uso_justo_so_afeta_a_frase_e_volta_a_tentar(api, monkeypatch, status):
    pedidos, resposta = api
    resposta["status"] = status
    monkeypatch.setenv("STARK_MOTOR_VOZ", "fish")
    monkeypatch.setattr(voz, "sintetizar_piper", lambda f: ("piper", 22050))
    assert voz.sintetizar_frase("oi") == ("piper", 22050)
    resposta["status"], resposta["corpo"] = 200, _wav()
    audio, _ = voz.sintetizar_frase("já voltou")
    assert not isinstance(audio, str) and len(pedidos) == 2


def test_resposta_que_nao_e_wav_vira_erro_claro(api):
    _, resposta = api
    resposta["corpo"] = b"isto nao e um wav"
    with pytest.raises(RuntimeError, match="WAV"):
        voz.sintetizar_fish("oi")


def test_listar_vozes_usa_o_idioma_e_nao_a_busca_por_nome(api):
    pedidos, resposta = api
    resposta["corpo"] = json.dumps({"items": [{"_id": "x1", "title": "Voz"}]}).encode()
    itens = voz.listar_vozes_fish("pt", 5)
    assert itens[0]["_id"] == "x1"
    assert pedidos[0].url.path == "/model" and pedidos[0].url.params["language"] == "pt"
    assert "title" not in pedidos[0].url.params


def test_fish_e_motor_valido_e_a_chave_nunca_aparece_nas_configuracoes(monkeypatch):
    monkeypatch.setenv("STARK_MOTOR_VOZ", "fish")
    assert voz.motor_atual() == "fish"
    monkeypatch.setenv("FISH_API_KEY", "segredo-123")
    assert "segredo-123" not in json.dumps(configuracoes.ler_configuracoes())
    assert "FISH_API_KEY" not in configuracoes.CAMPOS  # a chave não pode ser lida nem gravada pela interface
    assert configuracoes.CAMPOS["STARK_VOZ_FISH"][1].match("abc123DEF-456_x")
    assert not configuracoes.CAMPOS["STARK_VOZ_FISH"][1].match("../../x")


def test_comparacao_com_fish_so_quando_pedida(monkeypatch, tmp_path, api):
    from stark.fala import comparar_vozes

    pedidos, _ = api
    assert pedidos == []  # nada chamou a API sem pedido
    monkeypatch.setattr(voz, "sintetizar_fish", lambda f: (np.zeros(2400, dtype=np.float32), 24000))
    resultados, pagina = comparar_vozes.comparar(["fish"], tmp_path / "b", vozes_fish=["idA", "idB"])
    assert [r["voz"] for r in resultados] == ["idA", "idB"] and all(r["erro"] is None for r in resultados)


def test_estilo_vai_entre_colchetes_e_nao_deixa_injetar_tags(api, monkeypatch):
    pedidos, _ = api
    monkeypatch.setenv("STARK_FISH_ESTILO", "confiante, debochado <fast> [grita]")
    monkeypatch.setenv("STARK_FISH_TEMPERATURA", "0.5")
    voz.sintetizar_fish("Pode deixar.")
    corpo = json.loads(pedidos[0].content)
    assert corpo["text"] == "[confiante, debochado  fast   grita] Pode deixar." and corpo["temperature"] == 0.5
    monkeypatch.delenv("STARK_FISH_ESTILO")
    monkeypatch.delenv("STARK_FISH_TEMPERATURA")
    voz.sintetizar_fish("Pode deixar.")
    corpo = json.loads(pedidos[1].content)
    assert corpo["text"] == "Pode deixar." and "temperature" not in corpo


def test_comparacao_testa_varios_estilos_da_mesma_voz(monkeypatch, tmp_path):
    from stark.fala import comparar_vozes

    vistos = []
    monkeypatch.setattr(voz, "sintetizar_fish", lambda f: vistos.append(voz.estilo_fish()) or (np.zeros(2400, dtype=np.float32), 24000))
    resultados, _ = comparar_vozes.comparar(["fish"], tmp_path, vozes_fish=["idA"], estilos_fish=["calmo", "debochado"])
    assert [r["voz"] for r in resultados] == ["idA · calmo", "idA · debochado"]
    assert set(vistos) == {"calmo", "debochado"} and voz.estilo_fish() == ""  # ambiente restaurado


def test_configuracao_do_estilo_valida():
    from stark.nucleo import configuracoes as c

    assert c.CAMPOS["STARK_FISH_ESTILO"][1].match("confiante, debochado")
    assert not c.CAMPOS["STARK_FISH_ESTILO"][1].match("<fast>")
    assert c.CAMPOS["STARK_FISH_TEMPERATURA"][1].match("") and c.CAMPOS["STARK_FISH_TEMPERATURA"][1].match("0.6")
    assert not c.CAMPOS["STARK_FISH_TEMPERATURA"][1].match("5")


def test_painel_mostra_a_voz_do_motor_ativo(monkeypatch):
    """O painel VOZ não pode mostrar sempre o Antonio do Edge quando o motor é outro."""
    monkeypatch.setenv("STARK_MOTOR_VOZ", "edge")
    assert voz.nome_da_voz() == "pt-BR-AntonioNeural"
    monkeypatch.setenv("STARK_MOTOR_VOZ", "fish")
    monkeypatch.setenv("STARK_VOZ_FISH", "abc123")
    monkeypatch.delenv("STARK_NOME_VOZ", raising=False)
    assert voz.nome_da_voz() == "Fish Audio"
    monkeypatch.setenv("STARK_NOME_VOZ", "Tony")
    assert voz.nome_da_voz() == "Fish · Tony"
    monkeypatch.setenv("STARK_MOTOR_VOZ", "piper")
    assert voz.nome_da_voz().startswith("Piper · ")


def test_nome_da_voz_vem_das_configuracoes_e_e_validado(monkeypatch):
    from stark.nucleo.configuracoes import CAMPOS
    assert "STARK_NOME_VOZ" in CAMPOS
    padrao = CAMPOS["STARK_NOME_VOZ"][1]
    assert padrao.match("Tony") and not padrao.match("<script>")
