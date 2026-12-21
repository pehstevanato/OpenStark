"""Motor XTTS (sem baixar o modelo) e a comparação de vozes, com sintetizadores falsos."""

from __future__ import annotations

import json
import wave

import numpy as np
import pytest

from stark.fala import comparar_vozes
from stark.nucleo import configuracoes
from stark.fala import voz
from stark.fala.motores import xtts


def _tom(frase: str):
    taxa = 16000
    return (0.3 * np.sin(np.linspace(0, 440, taxa // 2))).astype(np.float32), taxa


def test_xtts_e_um_motor_valido(monkeypatch):
    monkeypatch.setenv("STARK_MOTOR_VOZ", "xtts")
    assert voz.motor_atual() == "xtts"
    monkeypatch.setenv("STARK_MOTOR_VOZ", "qualquer")
    assert voz.motor_atual() == "edge"


def test_sem_aceitar_a_licenca_o_modelo_nao_e_baixado(monkeypatch):
    monkeypatch.delenv("STARK_XTTS_LICENCA", raising=False)
    with pytest.raises(RuntimeError, match="licença"):
        voz.carregar_xtts()


def test_xtts_sem_instalar_explica_o_comando(monkeypatch):
    monkeypatch.setenv("STARK_XTTS_LICENCA", "1")
    monkeypatch.setitem(__import__("sys").modules, "TTS", None)  # força ImportError
    xtts._xtts.clear()
    with pytest.raises(RuntimeError, match="uv sync --extra xtts"):
        voz.carregar_xtts()


def test_xtts_falhou_cai_para_o_piper(monkeypatch):
    monkeypatch.setenv("STARK_MOTOR_VOZ", "xtts")
    monkeypatch.setattr(voz, "sintetizar_xtts", lambda f: (_ for _ in ()).throw(RuntimeError("sem modelo")))
    monkeypatch.setattr(voz, "sintetizar_piper", lambda f: ("piper", 22050))
    voz._avisou_motor.clear()
    assert voz.sintetizar_frase("oi") == ("piper", 22050)


def test_xtts_usa_voz_do_modelo_ou_gravacao_de_referencia(monkeypatch, tmp_path):
    chamadas = []

    class Falso:
        def tts(self, **opcoes):
            chamadas.append(opcoes)
            return [0.0, 0.1, -0.1]

    monkeypatch.setattr(xtts, "carregar_xtts", lambda: Falso())
    monkeypatch.setattr(xtts, "PASTA_REFERENCIAS", tmp_path)
    monkeypatch.setenv("STARK_VOZ_XTTS", "Damien Black")
    audio, taxa = voz.sintetizar_xtts("Olá.")
    assert chamadas[-1]["speaker"] == "Damien Black" and chamadas[-1]["language"] == "pt" and taxa == 24000

    (tmp_path / "minha.wav").write_bytes(b"x")
    monkeypatch.setenv("STARK_VOZ_XTTS", "ref:minha.wav")
    voz.sintetizar_xtts("Olá.")
    assert chamadas[-1]["speaker_wav"] == str((tmp_path / "minha.wav").resolve())


def test_referencia_nao_sai_da_pasta(monkeypatch, tmp_path):
    (tmp_path.parent / "fora.wav").write_bytes(b"x")
    monkeypatch.setattr(xtts, "PASTA_REFERENCIAS", tmp_path)
    with pytest.raises(RuntimeError, match="não encontrada"):
        xtts._referencia_xtts("../fora.wav")


def test_configuracoes_do_xtts_validam():
    campos = configuracoes.CAMPOS
    assert campos["STARK_MOTOR_VOZ"][1].match("xtts")
    assert campos["STARK_VOZ_XTTS"][1].match("Damien Black")
    assert campos["STARK_VOZ_XTTS"][1].match("ref:minha-voz.wav")
    assert not campos["STARK_VOZ_XTTS"][1].match("ref:../../segredo.wav")
    assert not campos["STARK_XTTS_LICENCA"][1].match("sim")


def test_comparacao_gera_as_mesmas_frases_em_cada_voz(monkeypatch, tmp_path):
    monkeypatch.setattr(voz, "sintetizar_edge", _tom)
    monkeypatch.setattr(voz, "sintetizar_piper", _tom)
    resultados, pagina = comparar_vozes.comparar(["edge", "piper"], tmp_path)

    assert len(resultados) == len(comparar_vozes.EDGE_VOZES) + len(voz.VOZES_PIPER)
    for r in resultados:
        assert r["erro"] is None and len(r["frases"]) == len(comparar_vozes.FRASES)
        for f in r["frases"]:
            with wave.open(str(tmp_path / f["arquivo"])) as w:
                assert w.getframerate() == 16000 and w.getnframes() > 0
    texto = pagina.read_text(encoding="utf-8")
    assert texto.count("<audio") == len(resultados) * len(comparar_vozes.FRASES)
    assert "Sério? Você realmente achou que eu não tinha previsto isso?" in texto
    assert json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))[0]["motor"] == "edge"


def test_uma_voz_que_falha_nao_derruba_a_comparacao(monkeypatch, tmp_path):
    def edge(frase):
        if "Macerio" in __import__("os").environ.get("STARK_VOZ", ""):
            raise RuntimeError("serviço recusou")
        return _tom(frase)

    monkeypatch.setattr(voz, "sintetizar_edge", edge)
    resultados, pagina = comparar_vozes.comparar(["edge"], tmp_path)
    erros = [r for r in resultados if r["erro"]]
    assert len(erros) == 1 and "serviço recusou" in erros[0]["erro"]
    assert any(r["erro"] is None for r in resultados)
    assert "não gerou" in pagina.read_text(encoding="utf-8")


def test_comparacao_restaura_o_ambiente(monkeypatch, tmp_path):
    monkeypatch.setenv("STARK_VOZ", "pt-BR-AntonioNeural")
    monkeypatch.delenv("STARK_VOZ_XTTS", raising=False)
    monkeypatch.setattr(voz, "sintetizar_edge", _tom)
    comparar_vozes.comparar(["edge"], tmp_path)
    assert __import__("os").environ["STARK_VOZ"] == "pt-BR-AntonioNeural"


def test_aceite_salvo_no_arquivo_vale_na_comparacao(monkeypatch, tmp_path):
    """Reproduz o erro: a licença foi aceita nas configurações (gravada no chaves.env), mas a comparação,
    que roda como programa separado, não enxergava o aceite."""
    from stark.nucleo import config

    arquivo = tmp_path / "chaves.env"
    arquivo.write_text("STARK_XTTS_LICENCA=1\n", encoding="utf-8")
    monkeypatch.setattr(config, "ARQUIVO_CHAVES", arquivo)
    monkeypatch.setattr(config, "PASTA_STARK", tmp_path)
    monkeypatch.delenv("STARK_XTTS_LICENCA", raising=False)

    pedidos = []
    monkeypatch.setattr(comparar_vozes, "comparar", lambda motores, pasta, *resto: pedidos.append(motores) or ([], pasta / "index.html"))
    comparar_vozes.principal(["--motores", "xtts", "--pasta", str(tmp_path / "amostras")])
    assert pedidos == [["xtts"]]
