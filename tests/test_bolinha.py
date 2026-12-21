"""A bolinha no canto da tela. A lógica roda em qualquer sistema com peças falsas; a janela redonda de
verdade (recorte e posição) precisa do Windows e está no fim, e a página roda no navegador (Playwright)."""

from __future__ import annotations

import os
import shutil
import socket
import sys
import threading
import time
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from stark import servidor
from stark.desktop import janela, win32
from stark.nucleo import configuracoes

INTERFACE = Path(__file__).resolve().parent.parent / "stark" / "interface"


class FalsoWebview:
    """Guarda as janelas que o Stark pediu, sem abrir nada."""

    def __init__(self) -> None:
        self.janelas: list[types.SimpleNamespace] = []
        self.iniciou = False

    def create_window(self, titulo, url, **opcoes):
        nova = types.SimpleNamespace(titulo=titulo, url=url, opcoes=opcoes, destruida=False, events=types.SimpleNamespace(closing=_Evento()))
        nova.destroy = lambda: setattr(nova, "destruida", True)
        self.janelas.append(nova)
        return nova

    def start(self, **_):
        self.iniciou = True


class _Evento:
    def __iadd__(self, _outro):
        return self


@pytest.fixture
def webview_falso(monkeypatch):
    falso = FalsoWebview()
    monkeypatch.setitem(sys.modules, "webview", falso)
    monkeypatch.setattr(janela, "bolinha", None)
    monkeypatch.setattr(janela, "_url", "http://127.0.0.1:8787/")
    monkeypatch.setattr(janela, "_preparar_bolinha", lambda: None)  # a parte do Windows fica de fora
    return falso


def test_ligar_cria_uma_janela_redonda_pequena_sempre_no_topo(webview_falso):
    assert janela.definir_bolinha(True) is True
    (nova,) = webview_falso.janelas
    assert nova.titulo == janela.TITULO_BOLINHA
    assert nova.url == "http://127.0.0.1:8787/bolinha.html"
    assert nova.opcoes["frameless"] and nova.opcoes["on_top"] and not nova.opcoes["resizable"]
    assert nova.opcoes["width"] == nova.opcoes["height"] == janela.TAMANHO_BOLINHA
    assert nova.opcoes["x"] < -1000, "tem que nascer fora da tela e só aparecer depois de pronta"


def test_ligar_duas_vezes_nao_duplica_e_desligar_fecha(webview_falso):
    janela.definir_bolinha(True)
    janela.definir_bolinha(True)
    assert len(webview_falso.janelas) == 1
    assert janela.bolinha_ligada()
    assert janela.definir_bolinha(False) is False
    assert webview_falso.janelas[0].destruida and not janela.bolinha_ligada()
    assert janela.definir_bolinha(False) is False  # desligar sem estar ligada não quebra


def test_a_bolinha_abre_a_janela_do_stark(monkeypatch):
    abriu = []
    monkeypatch.setattr(janela, "mostrar", lambda: abriu.append(True))
    janela.PonteBolinha().abrir()
    assert abriu == [True]


def test_arrastar_a_bolinha_move_a_janela_dela(monkeypatch):
    movidas = []
    monkeypatch.setattr(win32, "achar_janela", lambda titulo, tentativas=50: 777 if titulo == janela.TITULO_BOLINHA else 0, raising=False)
    monkeypatch.setattr(win32, "mover_com_mouse", lambda hwnd: movidas.append(hwnd))
    janela.PonteBolinha().mover()
    assert movidas == [777]


@pytest.mark.parametrize("ligada,esperado", [("1", 1), ("0", 0)])
def test_ao_abrir_a_janela_a_bolinha_nasce_se_a_opcao_estiver_ligada(webview_falso, monkeypatch, ligada, esperado):
    monkeypatch.setenv("STARK_BOLINHA", ligada)
    monkeypatch.setattr(janela, "iniciar_icone", lambda: None)
    monkeypatch.setattr(win32, "AtalhoGlobal", lambda *a: types.SimpleNamespace(iniciar=lambda: None), raising=False)
    monkeypatch.setattr(janela, "janela", None)
    janela.abrir_janela("http://127.0.0.1:8787/", escondida=True)
    titulos = [j.titulo for j in webview_falso.janelas]
    assert titulos.count(janela.TITULO_BOLINHA) == esperado
    assert webview_falso.iniciou
    assert webview_falso.janelas[0].titulo == janela.TITULO, "a janela principal continua sendo a primeira"


# --- opção nas configurações -----------------------------------------------------


def test_opcao_da_bolinha_vale_na_hora_e_so_aceita_0_ou_1():
    padrao, regra, vale_na_hora = configuracoes.CAMPOS["STARK_BOLINHA"]
    assert padrao == "1" and vale_na_hora
    assert regra.match("0") and regra.match("1") and not regra.match("2") and not regra.match("sim")


def test_salvar_a_opcao_liga_e_desliga_a_bolinha_na_hora(monkeypatch, tmp_path):
    monkeypatch.setattr(configuracoes, "ARQUIVO_CHAVES", tmp_path / "chaves.env")
    monkeypatch.setenv("STARK_BOLINHA", "1")
    pedidos = []
    monkeypatch.setattr(servidor, "ao_bolinha", pedidos.append)
    cliente = TestClient(servidor.app)
    assert cliente.post("/configuracoes", json={"STARK_BOLINHA": "0"}).status_code == 200
    assert cliente.post("/configuracoes", json={"STARK_BOLINHA": "1"}).status_code == 200
    assert pedidos == [False, True]
    assert cliente.post("/configuracoes", json={"STARK_BOLINHA": "talvez"}).status_code == 400
    assert pedidos == [False, True], "valor inválido não pode mexer na bolinha"
    assert "STARK_BOLINHA=1" in (tmp_path / "chaves.env").read_text(encoding="utf-8")


def test_salvar_outra_coisa_nao_mexe_na_bolinha(monkeypatch, tmp_path):
    monkeypatch.setattr(configuracoes, "ARQUIVO_CHAVES", tmp_path / "chaves.env")
    pedidos = []
    monkeypatch.setattr(servidor, "ao_bolinha", pedidos.append)
    assert TestClient(servidor.app).post("/configuracoes", json={"STARK_CIDADE": "Santos"}).status_code == 200
    assert pedidos == []
    os.environ.pop("STARK_CIDADE", None)


def test_a_tela_de_configuracoes_tem_a_caixa_da_bolinha():
    html = (INTERFACE / "index.html").read_text(encoding="utf-8")
    js = (INTERFACE / "app.js").read_text(encoding="utf-8")
    assert 'name="STARK_BOLINHA"' in html
    assert "form.STARK_BOLINHA.checked = c.STARK_BOLINHA" in js, "a tela precisa ler a opção"
    assert "STARK_BOLINHA: form.STARK_BOLINHA.checked" in js, "e salvar"


# --- recorte redondo e canto da tela, com peças falsas ---------------------------


class FalsoGdi:
    def __init__(self) -> None:
        self.elipses = []

    def CreateEllipticRgn(self, *caixa):
        self.elipses.append(caixa)
        return len(self.elipses)


class FalsoUser32:
    def __init__(self) -> None:
        self.regioes, self.posicoes = [], []

    def SetWindowRgn(self, hwnd, regiao, _redesenhar):
        self.regioes.append((hwnd, regiao))
        return 1

    def GetDpiForWindow(self, _hwnd):
        return 144  # tela com escala de 150%

    def SetWindowPos(self, hwnd, ordem, x, y, w, h, marcas):
        self.posicoes.append((hwnd, ordem, x, y, w, h, marcas))


def test_recorte_e_uma_elipse_do_tamanho_da_janela_e_vale_nas_filhas(monkeypatch):
    user, gdi = FalsoUser32(), FalsoGdi()
    monkeypatch.setattr(win32, "user32", user, raising=False)
    monkeypatch.setattr(win32, "gdi32", gdi, raising=False)
    retangulos = {10: (1000, 500, 1088, 588), 11: (1004, 504, 1084, 584)}  # a filha (WebView2) fica 4 px para dentro
    monkeypatch.setattr(win32, "retangulo", lambda hwnd: retangulos[hwnd])
    monkeypatch.setattr(win32, "filhas", lambda hwnd: [11])
    assert win32.recortar_elipse(10) == 1
    assert gdi.elipses[0] == (0, 0, 88, 88)
    assert gdi.elipses[1] == (-4, -4, 84, 84), "na filha, o círculo da janela de fora começa 4 px antes"
    assert [h for h, _ in user.regioes] == [10, 11]


def test_encosta_no_canto_inferior_direito_acima_da_barra_de_tarefas(monkeypatch):
    user = FalsoUser32()
    monkeypatch.setattr(win32, "user32", user, raising=False)
    monkeypatch.setattr(win32, "retangulo", lambda hwnd: (-30000, -30000, -29912, -29912))
    monkeypatch.setattr(win32, "area_do_monitor", lambda hwnd, inteira=False: (0, 0, 1920, 1040))  # 1080 menos a barra
    x, y = win32.encostar_no_canto(10, 5, margem=24)
    assert (x, y) == (1920 - 88 - 36, 1040 - 88 - 36), "24 px de margem viram 36 com escala de 150%"
    _, ordem, px, py, w, h, marcas = user.posicoes[-1]
    assert ordem == win32.HWND_TOPMOST and (px, py) == (x, y) and (w, h) == (0, 0)
    assert marcas & win32.SWP_NOSIZE and marcas & win32.SWP_NOACTIVATE, "não pode mudar o tamanho nem roubar o foco"


# --- a página, no navegador --------------------------------------------------------

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def endereco():
    import uvicorn

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    web = uvicorn.Server(uvicorn.Config(servidor.app, host="127.0.0.1", port=porta, log_level="warning"))
    threading.Thread(target=web.run, daemon=True).start()
    while not web.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{porta}"
    web.should_exit = True


@pytest.fixture
def pagina(endereco):
    with playwright.sync_playwright() as p:
        try:
            navegador = p.chromium.launch()
        except Exception:
            chrome = shutil.which("google-chrome") or shutil.which("chromium")
            if not chrome:
                pytest.skip("sem navegador para testar")
            navegador = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        pg = navegador.new_page(viewport={"width": 88, "height": 88})
        pg.add_init_script("""
            window.__chamadas = [];
            window.pywebview = { api: new Proxy({}, { get: (_, nome) => (...a) => { window.__chamadas.push(nome); return Promise.resolve(); } }) };
        """)
        yield pg, endereco
        navegador.close()


def _com_estado(pg, modo="parado", mudo=False):
    pg.route("**/estado", lambda rota: rota.fulfill(json={"modo": modo, "mudo": mudo, "microfone": True, "som": True}))


@pytest.mark.parametrize("modo", ["parado", "ouvindo", "pensando", "falando"])
def test_a_bolinha_acompanha_o_estado_do_stark(pagina, modo):
    pg, endereco = pagina
    _com_estado(pg, modo)
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function(f"document.body.dataset.modo === '{modo}'", timeout=3000)
    assert pg.evaluate("document.body.classList.contains('mudo')") is False


def test_microfone_mudo_aparece_na_bolinha(pagina):
    pg, endereco = pagina
    _com_estado(pg, "parado", mudo=True)
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function("document.body.classList.contains('mudo')", timeout=3000)


def test_sem_sinal_do_nucleo_a_bolinha_apaga(pagina):
    pg, endereco = pagina
    pg.route("**/estado", lambda rota: rota.abort())
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function("document.body.classList.contains('sem-sinal')", timeout=3000)


def test_clique_abre_e_arrastar_move_sem_abrir(pagina):
    pg, endereco = pagina
    _com_estado(pg)
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_timeout(300)
    pg.mouse.move(44, 44)
    pg.mouse.down()
    pg.mouse.up()
    assert pg.evaluate("window.__chamadas") == ["abrir"]
    pg.evaluate("window.__chamadas.length = 0")
    pg.mouse.move(44, 44)
    pg.mouse.down()
    pg.mouse.move(60, 52)
    pg.mouse.move(70, 60)
    pg.mouse.up()
    assert pg.evaluate("window.__chamadas") == ["mover"], "arrastar chama mover uma vez e não conta como clique"


def test_botao_direito_nao_abre(pagina):
    pg, endereco = pagina
    _com_estado(pg)
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_timeout(300)
    pg.mouse.click(44, 44, button="right")
    assert pg.evaluate("window.__chamadas") == []


# --- a janela redonda de verdade (Windows) -----------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="só no Windows")
def test_janela_redonda_de_verdade_fica_no_canto_e_o_clique_nos_cantos_passa():
    import ctypes
    from ctypes import wintypes

    from test_windows import criar_janela  # a pasta tests/ entra no caminho do Python pelo pytest

    hwnd = criar_janela("Stark Teste Bolinha", x=100, y=100, w=88, h=88)
    try:
        win32.recortar_elipse(hwnd)
        x, y = win32.encostar_no_canto(hwnd, 0, margem=24)
        time.sleep(0.2)
        esq, topo, dir_, baixo = win32.retangulo(hwnd)
        _, _, area_dir, area_baixo = win32.area_do_monitor(hwnd)
        assert (esq, topo) == (x, y) and dir_ <= area_dir and baixo <= area_baixo, "tem que ficar dentro da área útil"
        assert area_dir - dir_ < 100 and area_baixo - baixo < 100, "e perto do canto inferior direito"
        regiao = ctypes.windll.gdi32.CreateRectRgn(0, 0, 0, 0)
        assert ctypes.windll.user32.GetWindowRgn(wintypes.HWND(hwnd), regiao) > 0
        gdi32 = ctypes.windll.gdi32
        gdi32.PtInRegion.argtypes = [wintypes.HRGN, ctypes.c_int, ctypes.c_int]
        assert gdi32.PtInRegion(regiao, 44, 44), "o centro é da bolinha"
        assert not gdi32.PtInRegion(regiao, 2, 2), "o canto não é"
    finally:
        ctypes.windll.user32.DestroyWindow(wintypes.HWND(hwnd))
