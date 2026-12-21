"""Mover a janela pela barra e iniciar com o Windows. A lógica roda em qualquer sistema com peças falsas;
o arrastar de verdade na tela precisa do Windows e fica em test_windows.py."""

from __future__ import annotations

import shutil
import socket
import sys
import threading
import time
import types

import pytest
from fastapi.testclient import TestClient

from stark import servidor
from stark.desktop import inicializacao, win32


@pytest.fixture
def cliente():
    return TestClient(servidor.app)


# --- mover a janela -------------------------------------------------------------


class FalsoUser32:
    """Simula o mouse: o botão fica apertado por alguns ciclos e o cursor anda 5 px por ciclo."""

    def __init__(self, ciclos: int) -> None:
        self.ciclos, self.leituras, self.posicoes = ciclos, 0, []

    def GetCursorPos(self, ponteiro):
        ponteiro._obj.x, ponteiro._obj.y = 500 + 5 * self.leituras, 300 + 2 * self.leituras
        self.leituras += 1

    def GetAsyncKeyState(self, _tecla):
        return 0x8000 if self.leituras <= self.ciclos else 0

    def SetWindowPos(self, hwnd, _ordem, x, y, largura, altura, marcas):
        self.posicoes.append((x, y, largura, altura, marcas))


def test_arrastar_move_a_janela_sem_mudar_o_tamanho(monkeypatch):
    falso = FalsoUser32(ciclos=4)
    monkeypatch.setattr(win32, "user32", falso, raising=False)
    monkeypatch.setattr(win32, "retangulo", lambda hwnd: (100, 50, 1380, 850))
    monkeypatch.setattr(win32.time, "sleep", lambda _s: None)
    win32.mover_com_mouse(1234).join(timeout=3)
    assert falso.posicoes, "não moveu nada"
    x, y, largura, altura, marcas = falso.posicoes[-1]
    assert (largura, altura) == (0, 0) and marcas & win32.SWP_NOSIZE, "mover não pode redimensionar"
    assert x > 100 and y > 50, "a janela tem que acompanhar o mouse"
    assert all(p[0] >= 100 and p[1] >= 50 for p in falso.posicoes)


def test_so_move_com_a_janela_no_tamanho_normal(monkeypatch):
    from stark.desktop import janela

    chamadas = []
    monkeypatch.setattr(janela.win32, "mover_com_mouse", lambda hwnd: chamadas.append(hwnd))
    monkeypatch.setattr(janela, "_hwnd", lambda: 77)
    for estado, deve_mover in (("normal", True), ("maximizada", False), ("tela_cheia", False)):
        chamadas.clear()
        monkeypatch.setitem(janela._moldura, "estado", estado)
        janela.Ponte().mover()
        assert bool(chamadas) is deve_mover, estado


# --- iniciar com o Windows ------------------------------------------------------


class FalsoRegistro:
    HKEY_CURRENT_USER = "HKCU"
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self) -> None:
        self.valores: dict[str, str] = {}

    def OpenKey(self, raiz, caminho, _r=0, _acesso=0):
        assert raiz == "HKCU" and caminho == inicializacao.CHAVE  # só a conta do usuário, nunca a máquina toda
        return types.SimpleNamespace(__enter__=lambda s: s, __exit__=lambda *a: None)

    def QueryValueEx(self, _chave, nome):
        if nome not in self.valores:
            raise FileNotFoundError(nome)
        return self.valores[nome], self.REG_SZ

    def SetValueEx(self, _chave, nome, _r, _tipo, valor):
        self.valores[nome] = valor

    def DeleteValue(self, _chave, nome):
        if nome not in self.valores:
            raise FileNotFoundError(nome)
        del self.valores[nome]


@pytest.fixture
def registro(monkeypatch):
    falso = FalsoRegistro()

    class Chave:  # o `with winreg.OpenKey(...)` precisa de um gerenciador de contexto
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    falso.OpenKey = lambda raiz, caminho, _r=0, _acesso=0: (FalsoRegistro.OpenKey(falso, raiz, caminho), Chave())[1]
    monkeypatch.setitem(sys.modules, "winreg", falso)
    monkeypatch.setattr(inicializacao, "NO_WINDOWS", True)
    return falso


def test_ligar_e_desligar_o_inicio_com_o_windows(registro):
    assert not inicializacao.ativo()
    inicializacao.definir(True)
    assert inicializacao.ativo()
    assert registro.valores["Stark"].endswith("-m stark --bandeja"), "tem que abrir só na bandeja"
    inicializacao.definir(False)
    assert not inicializacao.ativo()
    inicializacao.definir(False)  # desligar o que já está desligado não dá erro


def test_o_comando_usa_o_python_sem_terminal_do_projeto(monkeypatch, tmp_path):
    (tmp_path / "python.exe").write_text("")
    (tmp_path / "pythonw.exe").write_text("")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    assert inicializacao.comando() == f'"{tmp_path / "pythonw.exe"}" -m stark --bandeja'


def test_fora_do_windows_nao_liga_nada(monkeypatch):
    monkeypatch.setattr(inicializacao, "NO_WINDOWS", False)
    assert not inicializacao.disponivel() and not inicializacao.ativo()
    with pytest.raises(RuntimeError):
        inicializacao.definir(True)


def test_rotas_do_inicio_com_o_windows(cliente, registro):
    assert cliente.get("/inicializacao").json() == {"disponivel": True, "ativo": False}
    assert cliente.post("/inicializacao", json={"ativo": True}).json()["ativo"] is True
    assert cliente.post("/inicializacao", json={"ativo": False}).json()["ativo"] is False
    assert cliente.post("/inicializacao", json={"ativo": "sim"}).status_code == 400  # só true ou false de verdade
    assert cliente.post("/inicializacao", json={}).status_code == 400


def test_a_bandeja_esconde_a_janela_ao_iniciar():
    """--bandeja chega até o pywebview como hidden=True."""
    import inspect

    from stark import __main__ as principal
    from stark.desktop import janela

    assert "escondida" in inspect.signature(janela.abrir_janela).parameters
    assert '"--bandeja" in sys.argv' in inspect.getsource(principal.main)


# --- a barra de cima, no navegador ----------------------------------------------

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def endereco():
    import uvicorn

    from stark import servidor

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    web = uvicorn.Server(uvicorn.Config(servidor.app, host="127.0.0.1", port=porta, log_level="warning"))
    threading.Thread(target=web.run, daemon=True).start()
    while not web.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{porta}"
    web.should_exit = True


def test_arrastar_a_barra_chama_mover_mas_os_botoes_nao(endereco):
    with playwright.sync_playwright() as p:
        try:
            navegador = p.chromium.launch()
        except Exception:
            chrome = shutil.which("google-chrome") or shutil.which("chromium")
            if not chrome:
                pytest.skip("sem navegador para testar")
            navegador = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        pagina = navegador.new_page(viewport={"width": 1280, "height": 800})
        pagina.add_init_script("""
            window.__chamadas = [];
            window.pywebview = { api: new Proxy({}, { get: (_, nome) => (...a) => { window.__chamadas.push(nome); return Promise.resolve(); } }) };
        """)
        pagina.goto(f"{endereco}/index.html")
        pagina.wait_for_timeout(600)
        pagina.mouse.move(640, 26)  # uma parte vazia da barra
        pagina.mouse.down()
        pagina.mouse.up()
        pagina.click("#btn-maximizar")
        pagina.wait_for_timeout(200)
        chamadas = pagina.evaluate("window.__chamadas")
        navegador.close()
    assert chamadas.count("mover") == 1, chamadas  # a barra move; o botão de maximizar não
    assert "maximizar" in chamadas
