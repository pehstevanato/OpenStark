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


def test_clicar_na_bolinha_alterna_o_microfone(monkeypatch):
    chamadas = []
    monkeypatch.setattr(janela, "alternar_mudo", lambda: chamadas.append("mudo"))
    janela.PonteBolinha().mutar()
    assert chamadas == ["mudo"]


@pytest.mark.parametrize("escolha,esperado", [(janela.ITEM_ABRIR, "abrir"), (janela.ITEM_MUTAR, "mudo"), (janela.ITEM_CANTO, "canto"),
                                              (janela.ITEM_ESCONDER, "esconder"), (0, None)])
def test_menu_da_bolinha_faz_o_que_o_item_diz(monkeypatch, escolha, esperado):
    feito = []
    monkeypatch.setattr(janela, "mostrar", lambda: feito.append("abrir"))
    monkeypatch.setattr(janela, "alternar_mudo", lambda: feito.append("mudo"))
    monkeypatch.setattr(janela, "voltar_ao_canto", lambda: feito.append("canto"))
    monkeypatch.setattr(janela, "esconder_bolinha", lambda: feito.append("esconder"))
    vistos = []
    monkeypatch.setattr(win32, "menu_de_contexto", lambda itens: vistos.append(itens) or escolha, raising=False)
    janela.PonteBolinha().menu()
    assert feito == ([esperado] if esperado else [])
    textos = [i[1] for i in vistos[0] if i]
    assert "Esconder a bolinha" in textos and "Voltar para o canto" in textos and None in vistos[0], "tem separador e os dois itens pedidos"


def test_o_texto_do_menu_acompanha_o_estado_do_microfone(monkeypatch):
    from stark.nucleo.estado import estado

    textos = {}
    monkeypatch.setattr(win32, "menu_de_contexto", lambda itens: textos.setdefault(estado.mudo, [i[1] for i in itens if i]) and 0, raising=False)
    monkeypatch.setattr(estado, "mudo", False)
    janela.PonteBolinha().menu()
    monkeypatch.setattr(estado, "mudo", True)
    janela.PonteBolinha().menu()
    assert "Silenciar o microfone" in textos[False] and "Ativar o microfone" in textos[True]


def test_esconder_pelo_menu_ou_pela_bandeja_guarda_a_escolha(webview_falso, monkeypatch, tmp_path):
    monkeypatch.setattr(configuracoes, "ARQUIVO_CHAVES", tmp_path / "chaves.env")
    monkeypatch.setenv("STARK_BOLINHA", "1")
    janela.definir_bolinha(True)
    janela.esconder_bolinha()
    assert not janela.bolinha_ligada() and webview_falso.janelas[0].destruida
    assert "STARK_BOLINHA=0" in (tmp_path / "chaves.env").read_text(encoding="utf-8")
    assert os.environ["STARK_BOLINHA"] == "0", "vale na hora e na próxima vez que o Stark abrir"
    janela.alternar_bolinha()  # pela bandeja, de novo
    assert janela.bolinha_ligada() and os.environ["STARK_BOLINHA"] == "1"
    assert "STARK_BOLINHA=1" in (tmp_path / "chaves.env").read_text(encoding="utf-8")


def test_voltar_ao_canto_usa_a_janela_da_bolinha(monkeypatch):
    movidas = []
    monkeypatch.setattr(win32, "achar_janela", lambda titulo, tentativas=50: {janela.TITULO_BOLINHA: 777, janela.TITULO: 5}.get(titulo, 0), raising=False)
    monkeypatch.setattr(win32, "encostar_no_canto", lambda hwnd, ref=0, margem=24: movidas.append((hwnd, ref)), raising=False)
    janela.voltar_ao_canto()
    assert movidas == [(777, 5)]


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


def test_estado_diz_quando_esta_captando_a_sua_fala(monkeypatch):
    from stark.nucleo.estado import estado

    cliente = TestClient(servidor.app)
    monkeypatch.setattr(estado, "captando", False)
    assert cliente.get("/estado").json()["captando"] is False
    monkeypatch.setattr(estado, "captando", True)
    assert cliente.get("/estado").json()["captando"] is True


def test_ouvido_avisa_no_instante_em_que_alguem_comeca_a_falar():
    import queue

    import numpy as np

    from stark.fala.ouvido import QUADRO, Ouvido

    ouvido = object.__new__(Ouvido)  # sem carregar o Whisper
    ouvido.fila, ouvido.limiar_minimo = queue.Queue(), 0.01

    class Detector:  # o de verdade reconhece voz, e aqui a "fala" é só um sinal alto
        def zerar(self):
            pass

        def __call__(self, quadro):
            return float(quadro.max() > 0.1)

    ouvido.detector = Detector()
    ouvido._adiantar = lambda audio, anteriores: None  # sem transcrever
    for _ in range(20):
        ouvido.fila.put(np.zeros(QUADRO, dtype="float32"))  # silêncio
    for _ in range(40):
        ouvido.fila.put(np.full(QUADRO, 0.3, dtype="float32"))  # fala
    for _ in range(40):
        ouvido.fila.put(np.zeros(QUADRO, dtype="float32"))  # silêncio de novo: acabou
    avisos = []
    audio = ouvido.proxima_fala(ao_comecar=lambda: avisos.append(ouvido.fila.qsize()))
    assert audio is not None and len(avisos) == 1, "avisa uma vez só, quando a fala começa"
    assert avisos[0] > 40, "avisou no começo da fala, e não só no fim"


def test_o_assistente_liga_captando_ao_ouvir_e_desliga_depois_de_transcrever(monkeypatch):
    from stark.fala import assistente
    from stark.nucleo.estado import estado

    visto = {}

    class OuvidoFalso:
        chamadas = 0

        def iniciar(self):
            pass

        def proxima_fala(self, ao_comecar=None, **_):
            OuvidoFalso.chamadas += 1
            if OuvidoFalso.chamadas > 1:
                raise KeyboardInterrupt  # encerra o ciclo do teste
            ao_comecar()
            visto["ao_ouvir"] = estado.captando
            return b"audio"

        def transcrever(self, _audio):
            visto["ao_transcrever"] = estado.captando  # ainda captando enquanto transcreve
            return ""  # nada entendido

    monkeypatch.setattr(assistente, "Ouvido", OuvidoFalso)
    monkeypatch.setattr(assistente, "assistente_atual", None)
    monkeypatch.setattr(estado, "captando", False)
    with pytest.raises(KeyboardInterrupt):
        assistente.Assistente(types.SimpleNamespace()).rodar()
    assert visto == {"ao_ouvir": True, "ao_transcrever": True}
    assert estado.captando is False, "depois de transcrever, volta para a espera"


def test_cor_da_bolinha_so_aceita_dourado_ou_vermelho_e_chega_na_pagina(monkeypatch, tmp_path):
    padrao, regra, vale_na_hora = configuracoes.CAMPOS["STARK_COR_BOLINHA"]
    assert padrao == "misto" and vale_na_hora
    assert all(regra.match(c) for c in ("misto", "dourado", "vermelho")) and not regra.match("verde") and not regra.match("#fff")
    monkeypatch.setattr(configuracoes, "ARQUIVO_CHAVES", tmp_path / "chaves.env")
    cliente = TestClient(servidor.app)
    assert cliente.post("/configuracoes", json={"STARK_COR_BOLINHA": "vermelho"}).status_code == 200
    assert cliente.get("/estado").json()["cor_bolinha"] == "vermelho"
    assert cliente.post("/configuracoes", json={"STARK_COR_BOLINHA": "misto"}).status_code == 200
    assert cliente.post("/configuracoes", json={"STARK_COR_BOLINHA": "verde"}).status_code == 400
    monkeypatch.delenv("STARK_COR_BOLINHA")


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
    assert 'name="STARK_COR_BOLINHA"' in html and "STARK_COR_BOLINHA: form.STARK_COR_BOLINHA.value" in js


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


def test_recorte_e_um_circulo_do_tamanho_da_janela_e_vale_nas_filhas(monkeypatch):
    user, gdi = FalsoUser32(), FalsoGdi()
    monkeypatch.setattr(win32, "user32", user, raising=False)
    monkeypatch.setattr(win32, "gdi32", gdi, raising=False)
    retangulos = {10: (1000, 500, 1088, 588), 11: (1004, 504, 1084, 584)}  # a filha (WebView2) fica 4 px para dentro
    monkeypatch.setattr(win32, "retangulo", lambda hwnd: retangulos[hwnd])
    monkeypatch.setattr(win32, "filhas", lambda hwnd: [11])
    assert win32.recortar_circulo(10) == 1
    assert gdi.elipses[0] == (0, 0, 88, 88)
    assert gdi.elipses[1] == (-4, -4, 84, 84), "na filha, o círculo da janela de fora começa 4 px antes"
    assert [h for h, _ in user.regioes] == [10, 11]


def test_janela_mais_larga_que_alta_ainda_vira_um_circulo_no_meio(monkeypatch):
    """Era a bolinha oval: a janela veio com 132 x 88 e o recorte esticava para as duas medidas."""
    user, gdi = FalsoUser32(), FalsoGdi()
    monkeypatch.setattr(win32, "user32", user, raising=False)
    monkeypatch.setattr(win32, "gdi32", gdi, raising=False)
    monkeypatch.setattr(win32, "retangulo", lambda hwnd: (1000, 500, 1132, 588))
    monkeypatch.setattr(win32, "filhas", lambda hwnd: [])
    win32.recortar_circulo(10)
    x0, y0, x1, y1 = gdi.elipses[0]
    assert (x1 - x0, y1 - y0) == (88, 88) and (x0, y0) == (22, 0), "círculo de 88 centrado nos 132 de largura"


def test_quadrar_forca_lados_iguais_com_a_escala_do_windows(monkeypatch):
    user = FalsoUser32()
    monkeypatch.setattr(win32, "user32", user, raising=False)
    assert win32.quadrar(10, 88) == (132, 132)  # escala de 150%
    _, _, _, _, w, h, marcas = user.posicoes[-1]
    assert (w, h) == (132, 132) and marcas & win32.SWP_NOMOVE and marcas & win32.SWP_NOACTIVATE


class FalsoMenu(FalsoUser32):
    def __init__(self, escolha) -> None:
        super().__init__()
        self.escolha, self.itens, self.fechou = escolha, [], []

    def CreateWindowExW(self, *a):
        return 55

    def CreatePopupMenu(self):
        return 66

    def AppendMenuW(self, menu, marcas, numero, texto):
        self.itens.append((marcas, numero, texto))

    def GetCursorPos(self, ponteiro):
        ponteiro._obj.x, ponteiro._obj.y = 1800, 1000

    def SetForegroundWindow(self, _h):
        pass

    def TrackPopupMenu(self, menu, marcas, x, y, _zero, dono, _nulo):
        self.aberto = (marcas, x, y, dono)
        return self.escolha

    def PostMessageW(self, *a):
        pass

    def DestroyMenu(self, menu):
        self.fechou.append("menu")

    def DestroyWindow(self, hwnd):
        self.fechou.append("janela")


def test_menu_devolve_o_item_escolhido_e_limpa_tudo(monkeypatch):
    falso = FalsoMenu(escolha=3)
    monkeypatch.setattr(win32, "user32", falso, raising=False)
    assert win32.menu_de_contexto([(1, "Abrir"), None, (3, "Esconder")]) == 3
    assert [i[1:] for i in falso.itens] == [(1, "Abrir"), (0, None), (3, "Esconder")]
    marcas, x, y, dono = falso.aberto
    assert (x, y, dono) == (1800, 1000, 55) and marcas & 0x100, "pede o número do item (TPM_RETURNCMD) junto do mouse"
    assert falso.fechou == ["menu", "janela"], "sem vazar o menu nem a janela dona"


def test_menu_fechado_sem_escolher_devolve_zero(monkeypatch):
    monkeypatch.setattr(win32, "user32", FalsoMenu(escolha=0), raising=False)
    assert win32.menu_de_contexto([(1, "Abrir")]) == 0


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


def _com_estado(pg, modo="parado", mudo=False, **resto):
    pg.route("**/estado", lambda rota: rota.fulfill(json={"modo": modo, "mudo": mudo, "microfone": True, "som": True, **resto}))


@pytest.mark.parametrize("estado_do_stark,aparencia", [
    ({"modo": "ouvindo", "captando": False}, "espera"),  # microfone aberto esperando o "Stark": é a espera, não o azul
    ({"modo": "ouvindo"}, "espera"),
    ({"modo": "ouvindo", "captando": True}, "ouvindo"),  # alguém falando de verdade
    ({"modo": "parado"}, "parado"),  # voz desligada
    ({"modo": "pensando"}, "pensando"),
    ({"modo": "falando"}, "falando"),
    ({"modo": "algo-novo"}, "parado"),
])
def test_a_bolinha_acompanha_o_estado_do_stark(pagina, estado_do_stark, aparencia):
    pg, endereco = pagina
    _com_estado(pg, **estado_do_stark)
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function(f"document.body.dataset.modo === '{aparencia}'", timeout=3000)
    assert pg.evaluate("document.body.classList.contains('mudo')") is False


def test_na_espera_a_bolinha_usa_a_cor_escolhida_e_nao_o_azul(pagina):
    """Era o bug: com a voz ligada o Stark fica o tempo todo em "ouvindo", e a bolinha ficava azul parada."""
    pg, endereco = pagina
    _com_estado(pg, modo="ouvindo", captando=False, cor_bolinha="dourado")
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function("document.body.dataset.modo === 'espera'", timeout=3000)
    pg.wait_for_timeout(450)
    assert pg.evaluate("getComputedStyle(document.querySelector('.anel')).borderTopColor") == "rgb(242, 198, 97)"
    assert pg.evaluate("getComputedStyle(document.querySelector('.nucleo')).animationName") == "respira"


def test_voz_desligada_deixa_a_bolinha_apagada(pagina):
    pg, endereco = pagina
    _com_estado(pg, modo="parado")
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function("document.body.dataset.modo === 'parado'", timeout=3000)
    assert float(pg.evaluate("getComputedStyle(document.querySelector('.bola')).opacity")) < 0.6
    assert pg.evaluate("getComputedStyle(document.querySelector('.nucleo')).animationName") == "none"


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


def test_um_clique_silencia_o_microfone(pagina):
    pg, endereco = pagina
    _com_estado(pg)
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_timeout(300)
    pg.mouse.move(44, 44)
    pg.mouse.down()
    pg.mouse.up()
    assert pg.evaluate("window.__chamadas") == [], "espera um pouco para ver se vem o segundo clique"
    pg.wait_for_timeout(450)
    assert pg.evaluate("window.__chamadas") == ["mutar"]


def test_duplo_clique_abre_o_stark_e_nao_muta(pagina):
    pg, endereco = pagina
    _com_estado(pg)
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_timeout(300)
    pg.mouse.move(44, 44)
    pg.mouse.down()
    pg.mouse.up()
    pg.wait_for_timeout(80)
    pg.mouse.down()
    pg.mouse.up()
    pg.wait_for_timeout(450)
    assert pg.evaluate("window.__chamadas") == ["abrir"], "o primeiro clique não pode ter mutado"


def test_arrastar_move_sem_mutar_nem_abrir(pagina):
    pg, endereco = pagina
    _com_estado(pg)
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_timeout(300)
    pg.mouse.move(44, 44)
    pg.mouse.down()
    pg.mouse.move(60, 52)
    pg.mouse.move(70, 60)
    pg.mouse.up()
    pg.wait_for_timeout(450)
    assert pg.evaluate("window.__chamadas") == ["mover"]


def test_botao_direito_abre_o_menu_e_nao_o_do_navegador(pagina):
    pg, endereco = pagina
    _com_estado(pg)
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_timeout(300)
    pg.mouse.click(44, 44, button="right")
    pg.wait_for_timeout(450)
    assert pg.evaluate("window.__chamadas") == ["menu"]


@pytest.mark.parametrize("cor,esperado", [("vermelho", "vermelho"), ("dourado", "dourado"), ("misto", "misto"), ("qualquer", "misto")])
def test_a_cor_escolhida_chega_na_bolinha(pagina, cor, esperado):
    pg, endereco = pagina
    pg.route("**/estado", lambda rota: rota.fulfill(json={"modo": "parado", "mudo": False, "cor_bolinha": cor}))
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function(f"document.body.dataset.cor === '{esperado}'", timeout=3000)
    # a cor que aparece de verdade no anel (e não só a variável): a variável sozinha enganou uma vez
    pg.wait_for_timeout(450)  # o anel troca de cor aos poucos (0,3 s)
    anel = pg.evaluate("getComputedStyle(document.querySelector('.anel')).borderTopColor")
    assert anel == ("rgb(255, 74, 79)" if esperado == "vermelho" else "rgb(242, 198, 97)")  # misto parado = dourado


@pytest.mark.parametrize("modo,captando,cor_do_anel", [
    ("ouvindo", False, "rgb(242, 198, 97)"),   # espera: dourado
    ("pensando", False, "rgb(255, 74, 79)"),   # pensando: vermelho
    ("falando", False, "rgb(255, 74, 79)"),    # falando: vermelho
    ("ouvindo", True, "rgb(127, 215, 255)"),   # ouvindo você: azul, como sempre
])
def test_cor_mista_dourado_na_espera_e_vermelho_ao_pensar_e_falar(pagina, modo, captando, cor_do_anel):
    pg, endereco = pagina
    pg.route("**/estado", lambda rota: rota.fulfill(json={"modo": modo, "captando": captando, "mudo": False, "cor_bolinha": "misto"}))
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function("document.body.dataset.cor === 'misto'", timeout=3000)
    pg.wait_for_timeout(450)
    assert pg.evaluate("getComputedStyle(document.querySelector('.anel')).borderTopColor") == cor_do_anel


def test_cor_mista_no_mudo_continua_cinza(pagina):
    pg, endereco = pagina
    pg.route("**/estado", lambda rota: rota.fulfill(json={"modo": "falando", "mudo": True, "cor_bolinha": "misto"}))
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function("document.body.classList.contains('mudo')", timeout=3000)
    pg.wait_for_timeout(450)
    assert pg.evaluate("getComputedStyle(document.querySelector('.anel')).borderTopColor") == "rgb(138, 143, 151)"


@pytest.mark.parametrize("modo,cor,esperado", [("ouvindo", "vermelho", "rgb(127, 215, 255)"), ("falando", "vermelho", "rgb(255, 74, 79)"),
                                               ("pensando", "dourado", "rgb(242, 198, 97)")])
def test_so_o_ouvindo_e_o_mudo_fogem_da_cor_escolhida(pagina, modo, cor, esperado):
    pg, endereco = pagina
    pg.route("**/estado", lambda rota: rota.fulfill(json={"modo": modo, "mudo": False, "cor_bolinha": cor, "captando": modo == "ouvindo"}))
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function(f"document.body.dataset.modo === '{modo}' && document.body.dataset.cor === '{cor}'", timeout=3000)
    pg.wait_for_timeout(450)  # o anel troca de cor aos poucos (0,3 s)
    assert pg.evaluate("getComputedStyle(document.querySelector('.anel')).borderTopColor") == esperado


def test_mudo_fica_cinza_em_qualquer_cor(pagina):
    pg, endereco = pagina
    pg.route("**/estado", lambda rota: rota.fulfill(json={"modo": "parado", "mudo": True, "cor_bolinha": "vermelho"}))
    pg.goto(f"{endereco}/bolinha.html")
    pg.wait_for_function("document.body.classList.contains('mudo')", timeout=3000)
    pg.wait_for_timeout(450)  # o anel troca de cor aos poucos (0,3 s)
    assert pg.evaluate("getComputedStyle(document.querySelector('.anel')).borderTopColor") == "rgb(138, 143, 151)"


@pytest.mark.parametrize("largura,altura", [(88, 88), (132, 88), (88, 132), (200, 120)])
def test_a_bolinha_e_sempre_um_quadrado_mesmo_com_a_janela_torta(endereco, largura, altura):
    """Era a bolinha oval: o círculo seguia o tamanho da janela, que não era quadrada."""
    with playwright.sync_playwright() as p:
        try:
            navegador = p.chromium.launch()
        except Exception:
            chrome = shutil.which("google-chrome") or shutil.which("chromium")
            if not chrome:
                pytest.skip("sem navegador para testar")
            navegador = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        pg = navegador.new_page(viewport={"width": largura, "height": altura})
        pg.goto(f"{endereco}/bolinha.html")
        caixa = pg.evaluate("(() => { const r = document.querySelector('.bola').getBoundingClientRect(); return [r.width, r.height, r.left + r.width / 2, r.top + r.height / 2]; })()")
        navegador.close()
    assert abs(caixa[0] - caixa[1]) < 0.5 and abs(caixa[0] - min(largura, altura)) < 0.5, caixa
    assert abs(caixa[2] - largura / 2) < 0.5 and abs(caixa[3] - altura / 2) < 0.5, "e no meio"


# --- a janela redonda de verdade (Windows) -----------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="só no Windows")
def test_janela_redonda_de_verdade_fica_no_canto_e_o_clique_nos_cantos_passa():
    import ctypes
    from ctypes import wintypes

    from test_windows import criar_janela  # a pasta tests/ entra no caminho do Python pelo pytest

    hwnd = criar_janela("Stark Teste Bolinha", x=100, y=100, w=88, h=88)
    try:
        win32.quadrar(hwnd, 88)
        win32.recortar_circulo(hwnd)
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
        lado = win32.retangulo(hwnd)[2] - win32.retangulo(hwnd)[0]
        assert lado == win32.retangulo(hwnd)[3] - win32.retangulo(hwnd)[1], "a janela tem que ser quadrada, senão a bolinha fica oval"
    finally:
        ctypes.windll.user32.DestroyWindow(wintypes.HWND(hwnd))


@pytest.mark.skipif(sys.platform != "win32", reason="só no Windows")
def test_menu_de_verdade_abre_e_fecha_com_esc():
    """Abre o menu do Windows e aperta Esc: tem que voltar 0 (nenhum item) e não ficar preso."""
    import ctypes

    resultado = []
    fio = threading.Thread(target=lambda: resultado.append(win32.menu_de_contexto([(1, "Um"), None, (2, "Dois")])), daemon=True)
    fio.start()
    time.sleep(0.6)
    for acao in (0, 2):  # Esc para baixo e para cima
        ctypes.windll.user32.keybd_event(0x1B, 0, acao, 0)
        time.sleep(0.05)
    fio.join(timeout=3)
    assert not fio.is_alive(), "o menu ficou preso"
    assert resultado == [0]
