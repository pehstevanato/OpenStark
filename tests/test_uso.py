"""Bateria da IA: pedidos por minuto e tokens do dia."""

from __future__ import annotations

from stark.nucleo import uso


def test_bateria_desce_com_os_pedidos_e_usa_o_limite_configurado(monkeypatch):
    monkeypatch.setenv("STARK_LIMITE_RPM", "10")
    uso._pedidos.clear()
    uso._cabecalhos.clear()
    for _ in range(4):
        uso.registrar({"usage": {"prompt_tokens": 10, "completion_tokens": 2}})
    r = uso.resumo()
    assert (r["pedidos_minuto"], r["restantes_minuto"], r["bateria"]) == (4, 6, 60)


def test_cabecalho_da_nvidia_tem_prioridade():
    uso._pedidos.clear()
    uso.registrar({}, {"X-RateLimit-Limit-Requests": "40", "X-RateLimit-Remaining-Requests": "10"})
    r = uso.resumo()
    assert (r["limite_minuto"], r["restantes_minuto"], r["bateria"], r["fonte"]) == (40, 10, 25, "NVIDIA")
    uso._cabecalhos.clear()


def test_zera_os_tokens_quando_muda_o_dia():
    import json

    uso.ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    uso.ARQUIVO.write_text(json.dumps({"dia": "2000-01-01", "entrada": 999, "saida": 1, "pedidos": 3, "total": 1000}))
    r = uso.resumo()
    assert r["tokens_hoje"] == 0 and r["tokens_total"] == 1000
