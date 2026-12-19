"""Cérebro: troca de modelo quando a NVIDIA aposenta um, ajustes de raciocínio e escolha do mais rápido."""

from __future__ import annotations

import json

import httpx

from conftest import resposta_nvidia
from stark import cerebro as modulo
from stark.config import MODELO_PADRAO, MODELOS_CANDIDATOS


def test_modelo_aposentado_410_passa_para_o_reserva(cerebro_falso):
    chamados = []

    def handler(req):
        modelo = json.loads(req.content)["model"]
        chamados.append(modelo)
        if modelo == MODELO_PADRAO:
            return httpx.Response(410, json={"detail": "end of life"})
        return resposta_nvidia()

    c = cerebro_falso(handler)
    assert c._chamar_modelo("k", [{"role": "user", "content": "oi"}])["content"] == "Terça-feira, chefe."
    assert chamados[0] == MODELO_PADRAO and chamados[1] != MODELO_PADRAO
    assert c.modelo == chamados[1]


def test_lista_da_nvidia_nunca_escolhe_modelo_que_nao_conversa(cerebro_falso):
    def handler(req):
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [
                {"id": "nvidia/riva-translate-4b-instruct-v2"},
                {"id": "nvidia/llama-3.2-nv-embedqa-1b"},
                {"id": "meta/llama-guard-4-12b"},
            ]})
        return httpx.Response(410)

    c = cerebro_falso(handler)
    for m in MODELOS_CANDIDATOS:
        c._modelos_fora.add(m)
    assert c._proximo_modelo("k") is None


def test_ajustes_de_raciocinio_por_modelo():
    assert modulo.ajustes_do_modelo("z-ai/glm-5.3-flash") == {"reasoning_effort": "low"}
    assert modulo.ajustes_do_modelo("nvidia/nemotron-3.5-bolt-e4b") == {"chat_template_kwargs": {"enable_thinking": False}}
    assert modulo.ajustes_do_modelo("mistralai/mistral-medium-3-instruct") == {}


def test_400_tira_o_ajuste_antes_de_tirar_as_ferramentas(cerebro_falso):
    corpos = []

    def handler(req):
        corpo = json.loads(req.content)
        corpos.append(corpo)
        if "reasoning_effort" in corpo:
            return httpx.Response(400, text="unknown field reasoning_effort")
        return resposta_nvidia()

    c = cerebro_falso(handler)
    c.modelo = "z-ai/glm-5.3-flash"
    c._chamar_modelo("k", [{"role": "user", "content": "oi"}])
    assert c.usar_ferramentas, "as ferramentas não podem ser desligadas por causa do ajuste"
    assert "tools" in corpos[-1] and "reasoning_effort" not in corpos[-1]


def test_escolhe_o_mais_rapido_e_ignora_quem_falhou(monkeypatch):
    import os

    os.environ["NVIDIA_API_KEY"] = "k"
    lento, rapido = MODELOS_CANDIDATOS[0], MODELOS_CANDIDATOS[1]

    def handler(req):
        modelo = json.loads(req.content)["model"]
        if modelo == lento:
            raise httpx.ReadTimeout("lento demais")
        if modelo == rapido:
            return resposta_nvidia("Terça.")
        return httpx.Response(410)

    cliente = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(modulo.httpx, "post", lambda url, **k: cliente.post(url, **{n: v for n, v in k.items() if n != "timeout"}))
    c = modulo.Cerebro()
    c.escolher_modelo()
    assert c.modelo == rapido
    assert lento not in c._modelos_fora  # demorou, mas não foi aposentado
    assert all(m in c._modelos_fora for m in MODELOS_CANDIDATOS[2:])


def test_conversa_completa_registra_tokens(cerebro_falso):
    from stark import uso

    antes = uso.resumo()["tokens_hoje"]
    c = cerebro_falso(lambda req: resposta_nvidia("Pronto.", tokens=(50, 5)))
    assert c.responder("oi") == "Pronto."
    assert uso.resumo()["tokens_hoje"] == antes + 55


def test_tira_o_raciocinio_entre_think():
    assert modulo.limpar_resposta("<think>hmm</think> Olá, chefe.") == "Olá, chefe."
