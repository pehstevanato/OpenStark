"""Ferramentas: registro, clima por hora e as que exigem confirmação."""

from __future__ import annotations

from datetime import datetime

from stark.ferramentas import base as ferramentas
from stark.ferramentas.base import REGISTRO, executar


def test_todas_as_ferramentas_registradas():
    esperadas = {"ver_clima", "pesquisar_na_web", "criar_lembrete", "abrir_app", "controlar_som", "ver_agenda",
                 "criar_evento", "ver_emails", "ler_email", "rascunhar_email", "lembrar_sobre_mim", "listar_memoria",
                 "esquecer", "bloquear_tela", "energia_do_pc", "fechar_programa", "resumo_do_dia", "modo_overlay"}
    assert esperadas <= REGISTRO.keys()
    for nome, item in REGISTRO.items():
        assert item["esquema"]["function"]["description"], nome


def test_chuva_por_hora():
    agora = datetime(2026, 12, 19, 12, 30)
    previsao = {"hourly": {
        "time": [f"2026-12-19T{h:02d}:00" for h in range(12, 19)],
        "precipitation_probability": [10, 35, 60, 80, 80, 50, 20],
    }}
    assert ferramentas.chuva_por_hora(previsao, agora) == (
        "Chance de chuva por hora nas próximas 24 h (só acima de 30%): 13h 35%, 14h 60%, 15h 80%, 16h 80%, 17h 50%."
    )


def test_desligar_o_pc_exige_confirmacao():
    assert "confirm" in executar("energia_do_pc", '{"acao": "desligar"}').lower()


def test_stark_nao_fecha_a_si_mesmo():
    assert "Não posso me fechar" in executar("fechar_programa", '{"nome": "pythonw", "confirmado": true}')


def test_overlay_sem_janela_avisa():
    assert "não está aberta" in executar("modo_overlay", '{"ligar": true}')


def test_argumento_quebrado_vira_texto_e_nao_derruba():
    assert isinstance(executar("ver_clima", "{isso não é json"), str)


def _ddgs_falso(monkeypatch, *respostas):
    """Cada busca consome uma resposta: uma lista de resultados ou um erro."""
    import ddgs

    fila, regioes = list(respostas), []

    class Falso:
        def text(self, consulta, region, max_results):
            regioes.append(region)
            r = fila.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

    monkeypatch.setattr(ddgs, "DDGS", Falso)
    return regioes


def test_pesquisa_tenta_de_novo_e_separa_falha_de_nada_encontrado(monkeypatch):
    from ddgs.exceptions import DDGSException, RatelimitException

    achado = [{"title": "Miss Fortune", "body": "Atiradora", "href": "https://exemplo.com"}]
    assert _ddgs_falso(monkeypatch, RatelimitException("ocupado"), achado) == []
    assert "Atiradora" in executar("pesquisar_na_web", '{"consulta": "Miss Fortune"}')

    regioes = _ddgs_falso(monkeypatch, DDGSException("No results found."), DDGSException("No results found."))
    assert "não prova que a coisa não existe" in executar("pesquisar_na_web", '{"consulta": "xyz"}')
    assert regioes == ["br-pt", "wt-wt"]

    _ddgs_falso(monkeypatch, RatelimitException("ocupado"), RatelimitException("ocupado"))
    falha = executar("pesquisar_na_web", '{"consulta": "Miss Fortune"}')
    assert falha.startswith("Erro") and "o buscador não respondeu" in falha
