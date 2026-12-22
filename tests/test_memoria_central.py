"""Memória dividida com o Claude: sincronização e instalador, com servidores falsos (nada sai do PC)."""

from __future__ import annotations

import json

import httpx
import pytest

from stark.ferramentas import memoria
from stark.nuvem import instalar


class Central:
    """Imita o memoria_worker.js."""

    def __init__(self) -> None:
        self.base, self.itens, self.fora_do_ar, self.ao_ler = "base1", [], False, None

    def guardar(self, uid: str, texto: str, origem: str) -> None:
        if not any(i["uid"] == uid or i["texto"].lower() == texto.lower() for i in self.itens):
            self.itens.append({"id": 0, "uid": uid, "texto": texto, "origem": origem, "quando": "2026-12-22T10:00"})

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        if self.fora_do_ar:
            raise httpx.ConnectError("sem internet")
        if pedido.method == "GET":
            resposta = httpx.Response(200, json={"base": self.base, "memorias": self.itens})
            if self.ao_ler:
                self.ao_ler()
            return resposta
        if pedido.method == "POST":
            for m in json.loads(pedido.content)["memorias"]:
                self.guardar(m["uid"], m["texto"], "stark")
        else:
            uid = pedido.url.path.rsplit("/", 1)[1]
            self.itens = [i for i in self.itens if i["uid"] != uid]
        return httpx.Response(200, json={})


@pytest.fixture
def central(monkeypatch):
    memoria.salvar([])
    memoria.ARQUIVO_NUVEM.unlink(missing_ok=True)
    c = Central()
    monkeypatch.setenv("STARK_MEMORIA_URL", "https://central.teste")
    monkeypatch.setenv("STARK_MEMORIA_SENHA", "x")
    monkeypatch.setattr(memoria, "_cliente", lambda: httpx.Client(base_url="https://central.teste", transport=httpx.MockTransport(c)))
    yield c
    memoria.salvar([])
    memoria.ARQUIVO_NUVEM.unlink(missing_ok=True)


def textos() -> list[str]:
    return [i["texto"] for i in memoria.carregar()]


def test_junta_o_que_cada_lado_ja_sabia(central):
    memoria.salvar([{"id": 1, "texto": "torce para o Corinthians", "quando": "2026-12-01T10:00"}])  # formato antigo
    central.guardar("a" * 32, "mora em São Paulo", "claude")
    memoria.sincronizar()
    assert sorted(textos()) == ["mora em São Paulo", "torce para o Corinthians"]
    assert len(central.itens) == 2
    assert not any(i.get("pendente") for i in memoria.carregar())


def test_novas_dos_dois_lados(central):
    memoria.sincronizar()
    memoria.lembrar_sobre_mim("gosta de café")
    central.guardar("b" * 32, "estuda programação", "claude")
    memoria.sincronizar()
    assert sorted(textos()) == ["estuda programação", "gosta de café"]
    assert "estuda programação" in memoria.resumo_da_memoria()
    assert len({i["id"] for i in memoria.carregar()}) == 2


def test_apagar_vale_nos_dois_lados(central):
    memoria.lembrar_sobre_mim("gosta de café")
    memoria.lembrar_sobre_mim("gosta de chá")
    memoria.sincronizar()
    memoria.esquecer(1)
    assert textos() == ["gosta de chá"], "some daqui na hora"
    memoria.sincronizar()
    assert [i["texto"] for i in central.itens] == ["gosta de chá"]
    central.itens.clear()  # o Claude apagou
    memoria.sincronizar()
    assert textos() == []


def test_sem_internet_guarda_aqui_e_manda_depois(central):
    central.fora_do_ar = True
    memoria.lembrar_sobre_mim("gosta de café")
    with pytest.raises(httpx.ConnectError):
        memoria.sincronizar()
    assert textos() == ["gosta de café"]
    central.fora_do_ar = False
    memoria.sincronizar()
    assert [i["texto"] for i in central.itens] == ["gosta de café"]


def test_guardar_no_meio_da_sincronizacao_nao_se_perde(central):
    memoria.sincronizar()
    central.ao_ler = lambda: memoria.lembrar_sobre_mim("chegou no meio")
    memoria.sincronizar()
    central.ao_ler = None
    assert textos() == ["chegou no meio"]
    memoria.sincronizar()
    assert len(central.itens) == 1 and textos() == ["chegou no meio"]


def test_central_nova_e_vazia_nao_apaga_as_memorias_daqui(central):
    memoria.lembrar_sobre_mim("gosta de café")
    memoria.sincronizar()
    central.base, central.itens = "base2", []
    memoria.sincronizar()
    assert textos() == ["gosta de café"] and len(central.itens) == 1


def test_arquivo_estragado_e_guardado_em_vez_de_apagado(central):
    memoria.ARQUIVO_MEMORIA.write_text('[{"texto": "gosta de ca', encoding="utf-8")
    memoria.sincronizar()
    copias = list(memoria.ARQUIVO_MEMORIA.parent.glob("memoria-estragada-*.json"))
    assert len(copias) == 1 and "gosta de ca" in copias[0].read_text(encoding="utf-8")
    copias[0].unlink()


def test_arquivo_preso_nao_perde_memoria(central, monkeypatch):
    memoria.lembrar_sobre_mim("gosta de café")

    def preso():
        raise PermissionError("em uso")

    with monkeypatch.context() as m:
        m.setattr(memoria, "_ler_tudo", preso)
        assert memoria.carregar() == []
        with pytest.raises(PermissionError):
            memoria.sincronizar()
    assert textos() == ["gosta de café"]


def test_prompt_tem_tamanho_maximo():
    memoria.salvar([{"id": i, "texto": f"{i} " + "x" * 190, "quando": ""} for i in range(1, 200)])
    resumo = memoria.resumo_da_memoria()
    assert len(resumo) < memoria.LETRAS_NO_PROMPT + 500 and "199 x" in resumo
    memoria.salvar([])


def test_instalador_em_conta_nova_e_de_novo():
    pedidos, subdominio, bancos = [], {}, []

    def cloudflare(p: httpx.Request) -> httpx.Response:
        caminho = p.url.path.removeprefix("/client/v4")
        pedidos.append((p.method, caminho))
        assert p.headers["Authorization"] == "Bearer tok"
        ok = lambda r: httpx.Response(200, json={"success": True, "result": r, "errors": []})
        if caminho == "/accounts":
            return ok([{"id": "c1", "name": "Conta"}])
        if caminho.endswith("/d1/database"):
            if p.method == "POST":
                bancos.append({"uuid": "db1", "name": instalar.NOME})
                return ok(bancos[0])
            return ok(bancos)
        if caminho.endswith("/workers/subdomain"):
            if p.method == "PUT":
                subdominio.update(json.loads(p.content))
            elif not subdominio:
                return httpx.Response(404, json={"success": False, "errors": [{"code": 10007, "message": "não tem"}]})
            return ok(subdominio)
        if p.method == "PUT":
            assert b'"id": "db1"' in p.content and b"application/javascript+module" in p.content and b"export default" in p.content
        return ok({})

    cf = instalar.Cloudflare("tok", httpx.Client(base_url=instalar.API, transport=httpx.MockTransport(cloudflare)))
    for _ in range(2):
        conta = instalar.escolher_conta(cf)
        url = instalar.publicar(cf, conta, instalar.criar_banco(cf, conta), "s")
        assert url == f"https://stark-memoria.{subdominio['subdomain']}.workers.dev"
    assert len(bancos) == 1 and pedidos.count(("PUT", "/accounts/c1/workers/subdomain")) == 1


def test_erro_da_cloudflare_vira_mensagem_sem_o_token():
    negar = httpx.MockTransport(lambda p: httpx.Response(403, json={"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]}))
    cf = instalar.Cloudflare("segredo", httpx.Client(base_url=instalar.API, transport=negar))
    with pytest.raises(instalar.ErroCloudflare) as erro:
        instalar.escolher_conta(cf)
    assert "Authentication error" in str(erro.value) and "segredo" not in str(erro.value)


def test_token_vem_do_que_foi_copiado(monkeypatch):
    copiados = iter(["um texto qualquer", "a" * 40])
    monkeypatch.setattr(instalar, "colar", lambda: next(copiados))
    monkeypatch.setattr(instalar, "anotar", lambda t: None)
    monkeypatch.setattr("builtins.input", lambda *a: "")
    monkeypatch.setattr(instalar, "getpass", lambda *a: "\x16")  # Ctrl+V que não colou nada
    assert instalar.pedir_token() == "a" * 40
    monkeypatch.setattr(instalar, "colar", lambda: "")
    monkeypatch.setattr(instalar, "getpass", lambda *a: "\x16" + "b" * 40 + "\r\n")
    assert instalar.pedir_token() == "b" * 40


def test_erro_inesperado_vai_para_o_log_sem_segredo(monkeypatch, tmp_path):
    monkeypatch.setattr(instalar, "ARQUIVO_LOG", tmp_path / "log.txt")

    def quebra():
        raise ValueError("-".join(["token", "secreto"]))

    monkeypatch.setattr(instalar, "configurar", quebra)
    assert instalar.main() == 1
    log = (tmp_path / "log.txt").read_text(encoding="utf-8")
    assert "ValueError" in log and "token-secreto" not in log


def test_guardar_chaves_mantem_o_resto(monkeypatch):
    monkeypatch.setenv("STARK_MEMORIA_URL", "")
    monkeypatch.setenv("STARK_MEMORIA_SENHA", "")
    antes = instalar.ARQUIVO_CHAVES.read_text(encoding="utf-8") if instalar.ARQUIVO_CHAVES.exists() else None
    instalar.ARQUIVO_CHAVES.parent.mkdir(exist_ok=True)
    instalar.ARQUIVO_CHAVES.write_text("NVIDIA_API_KEY=abc\nSTARK_MEMORIA_URL=velha\n", encoding="utf-8")
    instalar.guardar_chaves("https://nova", "s=1")
    assert instalar.ARQUIVO_CHAVES.read_text(encoding="utf-8").splitlines() == [
        "NVIDIA_API_KEY=abc", "STARK_MEMORIA_URL=https://nova", "STARK_MEMORIA_SENHA=s=1"]
    instalar.ARQUIVO_CHAVES.unlink() if antes is None else instalar.ARQUIVO_CHAVES.write_text(antes, encoding="utf-8")
