"""Cérebro: troca de modelo quando a NVIDIA aposenta um, ajustes de raciocínio e escolha do mais rápido."""

from __future__ import annotations

import json

import httpx
import pytest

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


# --- pesquisar antes de negar ---------------------------------------------------

NEGOU = "Pesquisei e não achei nada específico sobre Miss Fortune no League of Legends. Pode ser um outro jogo."
PEDIDO = "É Miss Fortune, eu já falei, cara, não tem outro nome."


def _pedido_de_ferramenta(nome: str, **argumentos) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [{
        "id": "c1", "type": "function", "function": {"name": nome, "arguments": json.dumps(argumentos)}}]}}]})


@pytest.fixture
def buscas(monkeypatch):
    from stark.ferramentas import base

    feitas = []
    monkeypatch.setitem(base.REGISTRO["pesquisar_na_web"], "funcao",
                        lambda consulta, noticias=False: feitas.append(consulta) or "Miss Fortune: atiradora do LoL.")
    return feitas


def test_pesquisa_inventada_vira_pesquisa_de_verdade(cerebro_falso, buscas):
    corpos = []

    def handler(req):
        corpo = json.loads(req.content)
        corpos.append(corpo)
        if corpo["messages"][-1]["role"] == "tool":
            return resposta_nvidia("Achei: fica atrás dos minions não, que o Q dela quica.")
        if corpo.get("tool_choice") == "required":
            return _pedido_de_ferramenta("pesquisar_na_web", consulta="como jogar contra Miss Fortune League of Legends")
        return resposta_nvidia(NEGOU)

    c = cerebro_falso(handler)
    assert c.responder(PEDIDO).startswith("Achei")
    assert buscas == ["como jogar contra Miss Fortune League of Legends"]
    oferecidas = {f["function"]["name"] for f in corpos[1]["tools"]}
    assert oferecidas == set(modulo.FERRAMENTAS_DE_CONSULTA), "na rodada obrigatória só entram as que apenas leem"
    assert NEGOU not in json.dumps(corpos[2], ensure_ascii=False) and NEGOU not in str(c.historico)


@pytest.mark.parametrize("releitura,esperado", [("Ele já saiu! Espera a Lace atacar.", "Ele já saiu"), (None, "Silksong ainda não saiu")])
def test_se_nega_depois_de_pesquisar_rele_os_resultados_uma_vez(cerebro_falso, buscas, releitura, esperado):
    releituras = []

    def handler(req):
        mensagens = json.loads(req.content)["messages"]
        if mensagens[-1]["content"] == modulo.PEDIDO_DE_RELEITURA:
            releituras.append(mensagens)
            return resposta_nvidia(releitura) if releitura else httpx.Response(500, json={})
        if mensagens[-1]["role"] == "tool":
            return resposta_nvidia("Silksong ainda não saiu, então não existe estratégia oficial.")
        return _pedido_de_ferramenta("pesquisar_na_web", consulta="Silksong Lace")

    c = cerebro_falso(handler)
    assert c.responder("Como derroto a Lace no Silksong?").startswith(esperado)
    assert releituras and any(m["role"] == "tool" for m in releituras[0])
    assert modulo.PEDIDO_DE_RELEITURA not in str(c.historico)


@pytest.mark.parametrize("recusa", ["erro 400", "erro 500", "ignora"])
def test_se_o_modelo_nao_obedece_o_stark_pesquisa_ele_mesmo(cerebro_falso, buscas, recusa):
    def handler(req):
        corpo = json.loads(req.content)
        ultima = corpo["messages"][-1]
        if ultima["role"] == "tool":
            return resposta_nvidia("Agora sim, achei.")
        if ultima["content"] == modulo.PEDIDO_DE_CONSULTA:
            assert "tools" not in corpo
            return resposta_nvidia('"Miss Fortune League of Legends counter"')
        if "tool_choice" in corpo and recusa != "ignora":
            return httpx.Response(int(recusa.split()[1]), text="tool_choice")
        return resposta_nvidia(NEGOU)

    c = cerebro_falso(handler)
    assert c.responder(PEDIDO) == "Agora sim, achei."
    assert buscas == ["Miss Fortune League of Legends counter"]
    assert c.usar_ferramentas, "recusar a obrigação não pode desligar as ferramentas"


def test_assunto_pessoal_nao_vai_para_o_buscador(cerebro_falso, buscas):
    def handler(req):
        ultima = json.loads(req.content)["messages"][-1]["content"]
        return resposta_nvidia("NADA" if ultima == modulo.PEDIDO_DE_CONSULTA else "Não sei quem é a sua tia, me conta.")

    assert cerebro_falso(handler).responder("quem é a minha tia?") == "Não sei quem é a sua tia, me conta."
    assert buscas == []


@pytest.mark.parametrize("mensagem, resposta, falta", [
    (PEDIDO, NEGOU, True),
    ("como jogo contra o Loki?", "Esse campeão não existe no jogo.", True),
    ("me fala do Loki", "Vou pesquisar builds para te dar algo mais concreto.", True),
    ("o que é lucky no low?", "Não entendi nada. Pesquiso ou você explica?", True),
    ("conhece o filme tal?", "Nunca ouvi falar desse filme.", True),
    ("você pode pesquisar dicas melhores?", "Fica longe dos minions.", True),
    ("eu acho que você está desconectado da internet", "Não estou não.", True),
    ("e o Silksong?", "Silksong ainda não saiu, então não tem nada oficial.", True),
    ("tudo bem?", "Tudo certo, e você?", False),
    ("que horas são?", "São nove e meia.", False),
    ("oi", "Não entendi, repete?", False),
])
def test_quando_falta_pesquisar(mensagem, resposta, falta):
    assert modulo.falta_pesquisar(mensagem, resposta, []) is falta
    assert not modulo.falta_pesquisar(mensagem, resposta, [{"nome": "pesquisar_na_web"}])
    assert modulo.falta_pesquisar(mensagem, resposta, [{"nome": "lembrar_sobre_mim"}]) is falta


def test_ao_reabrir_a_pesquisa_inventada_nao_volta_para_o_modelo(cerebro_falso):
    from stark.nucleo import diario

    diario.anotar("chat-inventado", PEDIDO, NEGOU, [])
    diario.anotar("chat-inventado", "e o Loki?", "Pesquisei e não achei.", [{"nome": "pesquisar_na_web"}])
    c = cerebro_falso(lambda req: resposta_nvidia())
    c.abrir_chat("chat-inventado")
    assert NEGOU not in str(c.historico) and "Pesquisei e não achei." in str(c.historico)
    assert NEGOU in str(c.registro), "na tela a conversa continua como foi"


@pytest.mark.parametrize("consulta, resposta_final, feitas", [
    ("Lace Hollow Knight Silksong como derrotar", "Achei: espera ela atacar.", ["Lace Hollow Knight Silksong como derrotar"]),
    ("NADA", "Ela é fácil, só atacar.", []),
])
def test_confere_pergunta_com_nome_mesmo_quando_ele_responde_com_certeza(cerebro_falso, buscas, consulta, resposta_final, feitas):
    def handler(req):
        ultima = json.loads(req.content)["messages"][-1]
        if ultima["role"] == "tool":
            return resposta_nvidia("Achei: espera ela atacar.")
        return resposta_nvidia(consulta if ultima["content"] == modulo.PEDIDO_DE_CONSULTA else "Ela é fácil, só atacar.")

    assert cerebro_falso(handler).responder("Como derroto a Lace no Silksong?") == resposta_final
    assert buscas == feitas


@pytest.mark.parametrize("mensagem, sim", [
    ("Você conhece o jogo Hollow Knight Silksong?", True),
    ("queria umas dicas para jogar contra Miss Fortune", True),
    ("Tudo bem? Que horas são?", False),
    ("vou jantar com a Ana hoje", False),
    ("Como você está?", False),
])
def test_pergunta_com_nome(mensagem, sim):
    assert modulo.pergunta_com_nome(mensagem) is sim
