"""Funções do Windows (só rodam no Windows): mover, esticar e recortar janelas de verdade.
Usa janelas Win32 simples como cobaia, no lugar da janela do HUD."""

from __future__ import annotations

import sys
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="só no Windows")


def criar_janela(titulo: str, x: int = 100, y: int = 100, w: int = 400, h: int = 300) -> int:
    """Janela Win32 pura (classe STATIC) como cobaia. Sem Tkinter: o Tk do Python às vezes não abre
    (faltava um arquivo de idioma dele neste PC) e também desfaz o "sempre no topo"."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                       wintypes.HINSTANCE, wintypes.LPVOID]
    hwnd = user32.CreateWindowExW(0, "STATIC", titulo, 0x80000000 | 0x10000000, x, y, w, h, None, None, None, None)  # WS_POPUP | WS_VISIBLE
    assert hwnd, "não consegui criar a janela de teste"
    return hwnd


@pytest.fixture
def janela():
    import ctypes
    from ctypes import wintypes

    hwnd = criar_janela("Stark Teste HUD")
    yield None, hwnd
    ctypes.windll.user32.DestroyWindow(wintypes.HWND(hwnd))


def esperar(_raiz=None, segundos=0.2):
    time.sleep(segundos)


def test_acha_a_janela_pelo_titulo(janela):
    from stark.desktop import win32

    _, hwnd = janela
    assert win32.achar_janela("Stark Teste HUD", tentativas=5) == hwnd


def test_cobre_o_monitor_inteiro_mesmo_saindo_de_fora_da_tela(janela):
    """Era o bug do HUD: ele nascia em -30000 e o SetWindowPos falhava calado."""
    from stark.desktop import win32

    raiz, hwnd = janela
    win32.posicionar(hwnd, -30000, -30000, -29600, -29700)
    esperar(raiz)
    assert win32.retangulo(hwnd)[0] == -30000
    area = win32.cobrir_monitor(hwnd, 0)
    esperar(raiz)
    assert win32.retangulo(hwnd) == area
    assert area[2] - area[0] >= 800 and area[3] - area[1] >= 600


def test_fica_sempre_no_topo():
    """Janela Win32 pura (classe STATIC), sem Tkinter: o Tk controla a ordem das próprias janelas e desfaz o "no topo"."""
    import ctypes
    from ctypes import wintypes

    from stark.desktop import win32

    user32 = ctypes.windll.user32
    hwnd = criar_janela("Stark Teste Topo", 100, 100, 300, 200)
    try:
        win32.cobrir_monitor(hwnd, 0)
        assert win32.retangulo(hwnd) == win32.area_do_monitor(hwnd, inteira=True)
        assert win32.user32.GetWindowLongW(hwnd, -20) & 0x8, "não ficou sempre no topo (WS_EX_TOPMOST)"
    finally:
        user32.DestroyWindow(wintypes.HWND(hwnd))


def test_desliga_o_fundo_mica_que_deixava_o_hud_cinza():
    import ctypes
    from ctypes import wintypes

    from stark.desktop import win32

    user32 = ctypes.windll.user32
    hwnd = criar_janela("Stark Teste Mica", 100, 100, 300, 200)
    dwm = ctypes.windll.dwmapi
    valor = ctypes.c_int(2)
    dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), 38, ctypes.byref(valor), 4)  # liga o Mica, como o pywebview faz
    try:
        win32.sem_fundo_do_windows(hwnd)
        lido = ctypes.c_int(-1)
        if dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 38, ctypes.byref(lido), 4) != 0:
            pytest.skip("este Windows não informa o tipo de fundo (Windows 10)")
        assert lido.value == 1, f"fundo do Windows ainda ligado: {lido.value}"
    finally:
        user32.DestroyWindow(wintypes.HWND(hwnd))


def atender_mensagens(segundos: float) -> None:
    """Espera atendendo as mensagens do Windows, como uma janela de verdade faz. Sem isso, quem mexe na janela a partir
    de outro fio (o arrastar roda em um fio à parte) fica esperando o dono da janela responder."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    msg = wintypes.MSG()
    fim = time.perf_counter() + segundos
    while time.perf_counter() < fim:
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # 1 = PM_REMOVE
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        time.sleep(0.005)


def test_arrastar_move_a_janela_de_verdade(janela):
    """Aperta o botão do mouse, arrasta e solta: a janela tem que acompanhar, com o mesmo tamanho.
    (Mexe no seu mouse por um segundo.)"""
    import ctypes

    from stark.desktop import win32

    raiz, hwnd = janela
    user32 = ctypes.windll.user32
    esq, topo, dir_, baixo = win32.retangulo(hwnd)
    x0, y0 = esq + 50, topo + 50
    user32.SetCursorPos(x0, y0)
    atender_mensagens(0.1)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # botão esquerdo para baixo
    atender_mensagens(0.05)
    assert user32.GetAsyncKeyState(0x01) & 0x8000, "o Windows não registrou o clique simulado (algum programa em modo administrador na frente?)"
    fio = win32.mover_com_mouse(hwnd)
    try:
        for passo in range(1, 11):
            user32.SetCursorPos(x0 + 20 * passo, y0 + 10 * passo)
            atender_mensagens(0.05)
    finally:
        user32.mouse_event(0x0004, 0, 0, 0, 0)  # solta
    while fio.is_alive():
        atender_mensagens(0.05)
    novo = win32.retangulo(hwnd)
    assert novo[0] - esq >= 150 and novo[1] - topo >= 70, f"era {(esq, topo)}, ficou {novo[:2]}: a janela não acompanhou o mouse"
    assert (novo[2] - novo[0], novo[3] - novo[1]) == (dir_ - esq, baixo - topo), "mover mudou o tamanho"


def test_maximizar_e_voltar(janela):
    from stark.desktop import win32

    raiz, hwnd = janela
    antes = win32.retangulo(hwnd)
    win32.posicionar(hwnd, *win32.area_do_monitor(hwnd))
    esperar(raiz)
    assert win32.retangulo(hwnd) == win32.area_do_monitor(hwnd)
    win32.posicionar(hwnd, *antes)
    esperar(raiz)
    assert win32.retangulo(hwnd) == antes


def test_recorte_e_estilo_de_fundo(janela):
    import ctypes
    from ctypes import wintypes

    from stark.desktop import win32

    raiz, hwnd = janela
    win32.recortar(hwnd, [(0, 0, 50, 40), (100, 100, 20, 20)])
    win32.janela_de_fundo(hwnd)
    esperar(raiz)
    regiao = ctypes.windll.gdi32.CreateRectRgn(0, 0, 0, 0)
    caixa = wintypes.RECT()
    assert ctypes.windll.user32.GetWindowRgn(wintypes.HWND(hwnd), regiao) != 0  # tem recorte
    ctypes.windll.gdi32.GetRgnBox(regiao, ctypes.byref(caixa))
    assert (caixa.left, caixa.top, caixa.right, caixa.bottom) == (0, 0, 120, 120)
    estilo = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
    assert estilo & win32.WS_EX_TOOLWINDOW, "deveria sumir da barra de tarefas"
    assert not estilo & win32.WS_EX_NOACTIVATE, "o campo de chat do HUD precisa receber teclado"


def test_hud_de_verdade_abre_cobrindo_a_tela_e_recortado(monkeypatch):
    """O HUD inteiro, como no uso: pywebview + página + recorte. Abre e fecha sozinho em poucos segundos."""
    import socket
    import threading

    import uvicorn
    import webview

    from stark.desktop import janela
    from stark import servidor
    from stark.desktop import win32

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    web = uvicorn.Server(uvicorn.Config(servidor.app, host="127.0.0.1", port=porta, log_level="warning"))
    threading.Thread(target=web.run, daemon=True).start()
    while not web.started:
        time.sleep(0.05)

    # títulos próprios para não mexer no Stark de verdade, se ele estiver aberto
    monkeypatch.setattr(janela, "TITULO", "Stark Teste Principal")
    monkeypatch.setattr(janela, "TITULO_HUD", "Stark Teste HUD Real")
    monkeypatch.setattr(janela, "_url", f"http://127.0.0.1:{porta}/")
    monkeypatch.setattr(servidor, "ao_recortar_hud", janela.recortar_hud)
    resultado = {}

    def foto_do_meio():
        """Um quadrado no meio da tela, onde o HUD não tem painel: tem que aparecer o que está atrás."""
        from PIL import ImageGrab

        x, y = win32.user32.GetSystemMetrics(0) // 2, win32.user32.GetSystemMetrics(1) // 2
        return ImageGrab.grab(bbox=(x - 100, y - 100, x + 100, y + 100), all_screens=True).convert("RGB")

    def diferenca(a, b):
        from PIL import ImageChops, ImageStat

        return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3

    def roteiro():
        try:
            time.sleep(1)
            antes = foto_do_meio()
            janela.definir_hud(True)
            fim = time.time() + 20
            while time.time() < fim and not (janela._hud_hwnd["valor"] and janela._hud_hwnd["recorte"]):
                time.sleep(0.2)
            time.sleep(1.5)  # deixa o recorte e a posição assentarem
            hwnd = janela._hud_hwnd["valor"]
            resultado["hwnd"] = hwnd
            resultado["paineis"] = len(janela._hud_hwnd["recorte"])
            if hwnd:
                resultado["retangulo"] = win32.retangulo(hwnd)
                resultado["monitor"] = win32.area_do_monitor(hwnd, inteira=True)
                resultado["visivel"] = win32.visivel(hwnd)
                resultado["no_topo"] = bool(win32.user32.GetWindowLongW(hwnd, -20) & 0x8)
                resultado["filhas_recortadas"] = win32.recortar(hwnd, janela._hud_hwnd["recorte"])
                time.sleep(0.5)
                resultado["diferenca_no_meio"] = diferenca(antes, foto_do_meio())
                # o clique no meio da tela tem que ir para o programa de trás, não para o HUD
                from ctypes import wintypes

                meio = wintypes.POINT(win32.user32.GetSystemMetrics(0) // 2, win32.user32.GetSystemMetrics(1) // 2)
                win32.user32.WindowFromPoint.restype = wintypes.HWND
                win32.user32.WindowFromPoint.argtypes = [wintypes.POINT]
                win32.user32.GetAncestor.restype = wintypes.HWND
                win32.user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
                debaixo = win32.user32.WindowFromPoint(meio)
                resultado["clique_no_meio_vai_pro_hud"] = bool(debaixo) and win32.user32.GetAncestor(debaixo, 2) == hwnd
        except Exception as erro:
            resultado["erro"] = repr(erro)
        finally:
            janela.definir_hud(False)
            base.destroy()

    base = webview.create_window("Stark Teste Base", html="<p>base</p>", hidden=True)
    webview.start(roteiro)
    web.should_exit = True

    assert "erro" not in resultado, resultado
    assert resultado["hwnd"], "a janela do HUD não foi encontrada"
    assert resultado["visivel"], "o HUD ficou invisível"
    assert resultado["retangulo"] == resultado["monitor"], f"o HUD não cobriu o monitor: {resultado}"
    assert resultado["paineis"] >= 12, f"a página mandou só {resultado['paineis']} painéis"
    assert resultado["no_topo"], "o HUD não ficou sempre no topo"
    assert resultado["filhas_recortadas"] >= 1, "a janela do navegador dentro do HUD não foi recortada"
    assert not resultado["clique_no_meio_vai_pro_hud"], "o clique no meio da tela está indo para o HUD, e não para o programa de trás"
    assert resultado["diferenca_no_meio"] < 8, (
        f"o meio da tela mudou com o HUD ligado (diferença {resultado['diferenca_no_meio']:.1f}): o fundo não está aparecendo"
    )


def test_som_de_verdade_para_na_hora():
    """Toca 3 s de silêncio na placa de som e para depois de 0,3 s: tem que obedecer em menos de 0,6 s."""
    import threading

    import numpy as np
    import sounddevice as sd

    from stark.fala import voz

    if not any(d["max_output_channels"] > 0 for d in sd.query_devices()):
        pytest.skip("sem saída de som")
    parar = threading.Event()
    threading.Timer(0.3, parar.set).start()
    inicio = time.perf_counter()
    assert voz.tocar(np.zeros(24000 * 3, dtype=np.float32), 24000, parar) is False
    assert time.perf_counter() - inicio < 0.6
