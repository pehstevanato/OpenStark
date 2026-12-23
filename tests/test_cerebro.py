"""Cérebro: troca de modelo quando a NVIDIA aposenta um, ajustes de raciocínio e escolha do mais rápido."""

from __future__ import annotations

import json

import httpx

from conftest import resposta_nvidia
from stark import cerebro as modulo
from stark.nucleo.config import MODELO_PADRAO, MODELOS_CANDIDATOS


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


def test_primeiro_pedido_ao_abrir_espera_a_escolha_do_modelo(cerebro_falso, monkeypatch):
    """Com o padrão travado, o primeiro pedido vai para o modelo que respondeu, sem esperar o teste dos lentos."""
    import threading

    padrao, bom = MODELOS_CANDIDATOS[0], MODELOS_CANDIDATOS[-1]
    testando, liberar_bom, liberar_lentos = threading.Event(), threading.Event(), threading.Event()

    def teste(url, json, **k):
        testando.set()
        if json["model"] == bom:
            liberar_bom.wait(5)
            return resposta_nvidia("Terça.")
        liberar_lentos.wait(5)
        raise httpx.ReadTimeout("travado")

    monkeypatch.setattr(modulo.httpx, "post", teste)
    usados = []
    c = cerebro_falso(lambda req: usados.append(json.loads(req.content)["model"]) or resposta_nvidia("São nove horas."))
    escolha = threading.Thread(target=c.escolher_modelo)
    escolha.start()
    assert testando.wait(5)
    respostas = []
    pedido = threading.Thread(target=lambda: respostas.append(c.responder("que horas são?")))
    pedido.start()
    pedido.join(0.3)
    assert usados == [], "não pode mandar o pedido para o modelo padrão antes da escolha"
    liberar_bom.set()
    pedido.join(3)
    assert respostas == ["São nove horas."] and usados == [bom] and padrao not in usados
    assert escolha.is_alive(), "o pedido saiu sem esperar os modelos travados"
    liberar_lentos.set()
    escolha.join(5)
    assert c.modelo == bom


def test_se_nenhum_modelo_responde_o_pedido_nao_fica_preso(cerebro_falso, monkeypatch):
    def teste(url, **k):
        raise httpx.ReadTimeout("travado")

    monkeypatch.setattr(modulo.httpx, "post", teste)
    c = cerebro_falso(lambda req: resposta_nvidia("Oi."))
    c.escolher_modelo()
    assert c.modelo is None and c._modelo_escolhido.is_set()
    assert c.responder("oi") == "Oi."


def test_conversa_completa_registra_tokens(cerebro_falso):
    from stark.nucleo import uso

    antes = uso.resumo()["tokens_hoje"]
    c = cerebro_falso(lambda req: resposta_nvidia("Pronto.", tokens=(50, 5)))
    assert c.responder("oi") == "Pronto."
    assert uso.resumo()["tokens_hoje"] == antes + 55


def test_tira_o_raciocinio_entre_think():
    assert modulo.limpar_resposta("<think>hmm</think> Olá, chefe.") == "Olá, chefe."


def test_personalidade_zoeira_sem_chamar_de_chefe():
    """O Stark é resenha com o usuário e não usa um apelido fixo toda hora."""
    p = modulo.personalidade()
    assert "resenha" in p
    assert "'chefe' de vez em quando" in p and "nunca" in p
    import inspect
    assert "chefe." not in inspect.getsource(modulo.Cerebro._responder)


def test_stark_pesquisa_sozinho_e_conversa_de_verdade():
    """O prompt manda pesquisar o que ele não conhece sem esperar um "pesquisa isso", e trata assunto triste com cuidado."""
    from stark.ferramentas.base import REGISTRO

    p = modulo.personalidade()
    assert "pesquise na web na hora, sem ele pedir" in p
    assert "sem perguntar 'o que é isso?'" in p
    assert "nada de piada" in p
    assert "pesquise o texto inteiro antes de dizer que não entendeu" in p
    descricao = str(REGISTRO["pesquisar_na_web"])
    assert "sem o usuário pedir" in descricao


def test_o_modelo_pode_pesquisar_sozinho_e_comentar(cerebro_falso, monkeypatch):
    """Fluxo completo com o modelo simulado: ele pede pesquisar_na_web sozinho e responde com base no resultado."""
    from stark.ferramentas import base

    buscas = []
    monkeypatch.setitem(base.REGISTRO["pesquisar_na_web"], "funcao",
                        lambda consulta, noticias=False: buscas.append(consulta) or "Orelha: um cachorro que virou notícia.")
    rodada = []

    def handler(req):
        corpo = json.loads(req.content)
        rodada.append([m["role"] for m in corpo["messages"]])
        if len(rodada) == 1:
            return httpx.Response(200, json={
                "choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [{
                    "id": "c1", "type": "function",
                    "function": {"name": "pesquisar_na_web", "arguments": json.dumps({"consulta": "cachorro Orelha"})}}]}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}})
        return resposta_nvidia("Pô, vi aqui, o Orelha virou notícia mesmo.")

    c = cerebro_falso(handler)
    resposta = c.responder("tô de olho no caso do cachorro Orelha")
    assert buscas == ["cachorro Orelha"]
    assert "Orelha" in resposta
    assert "tool" in rodada[1], "o resultado da pesquisa tem que voltar para o modelo antes da resposta"


def test_avisa_que_veio_por_voz_e_que_foi_interrompido(cerebro_falso):
    import json

    sistemas = []

    def handler(pedido):
        sistemas.append(json.loads(pedido.content)["messages"][0]["content"])
        return resposta_nvidia("Certo.")

    c = cerebro_falso(handler)
    c.responder("oi")
    c.cortada = "Hoje vai chover"
    c.responder("não, amanhã", por_voz=True)
    c.responder("valeu")
    assert "reconhecimento de fala" not in sistemas[0] and "falou por cima" not in sistemas[0]
    assert "reconhecimento de fala" in sistemas[1] and "Hoje vai chover" in sistemas[1]
    assert "falou por cima" not in sistemas[2]
