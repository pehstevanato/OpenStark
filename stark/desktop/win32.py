"""Truques do Windows que o pywebview não faz sozinho: mover e redimensionar a janela sem borda,
maximizar respeitando a barra de tarefas, e deixar o HUD transparente ao clique."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes

NO_WINDOWS = sys.platform == "win32"

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x80
WS_EX_NOACTIVATE = 0x8000000
WS_EX_APPWINDOW = 0x40000
LWA_COLORKEY = 0x1
LWA_ALPHA = 0x2
SWP_NOSIZE = 0x1
SWP_NOMOVE = 0x2
SWP_NOZORDER = 0x4
SWP_NOACTIVATE = 0x10
SWP_SHOWWINDOW = 0x40
SWP_FRAMECHANGED = 0x20
HWND_TOPMOST = -1
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
VK_LBUTTON = 0x01
MONITOR_DEFAULTTONEAREST = 2

if NO_WINDOWS:
    # Tipos declarados: sem isso o ctypes passa números de 32 bits, e valores como HWND_TOPMOST (-1)
    # chegam errados no Windows de 64 bits (o SetWindowPos falhava calado e o HUD ficava fora da tela).
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongW.restype = ctypes.c_long
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowRgn.restype = ctypes.c_int
    user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
    user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                       wintypes.HINSTANCE, wintypes.LPVOID]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
    user32.TrackPopupMenu.restype = ctypes.c_int
    user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
    gdi32.CreateRectRgn.restype = wintypes.HRGN
    gdi32.CreateRectRgn.argtypes = [ctypes.c_int] * 4
    gdi32.CreateEllipticRgn.restype = wintypes.HRGN
    gdi32.CreateEllipticRgn.argtypes = [ctypes.c_int] * 4
    gdi32.CombineRgn.argtypes = [wintypes.HRGN, wintypes.HRGN, wintypes.HRGN, ctypes.c_int]
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    dwmapi = ctypes.windll.dwmapi
    dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    PROCURAR_FILHAS = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumChildWindows.argtypes = [wintypes.HWND, PROCURAR_FILHAS, wintypes.LPARAM]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def achar_janela(titulo: str, tentativas: int = 50) -> int:
    """O identificador (HWND) da janela pelo título. Espera ela aparecer, se preciso."""
    for _ in range(tentativas):
        hwnd = user32.FindWindowW(None, titulo)
        if hwnd:
            return hwnd
        time.sleep(0.1)
    return 0


def retangulo(hwnd: int) -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def area_do_monitor(hwnd: int, inteira: bool = False) -> tuple[int, int, int, int]:
    """Área do monitor onde a janela está. inteira=False desconta a barra de tarefas."""
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST), ctypes.byref(info))
    r = info.rcMonitor if inteira else info.rcWork
    return r.left, r.top, r.right, r.bottom


def posicionar(hwnd: int, esquerda: int, topo: int, direita: int, baixo: int) -> None:
    user32.SetWindowPos(hwnd, None, esquerda, topo, direita - esquerda, baixo - topo, SWP_NOZORDER | SWP_NOACTIVATE)


def redimensionar_com_mouse(hwnd: int, direcao: str, minimo: tuple[int, int]) -> None:
    """Segue o mouse enquanto o botão esquerdo estiver apertado, puxando a borda escolhida.
    direcao: combinação de 'n', 's', 'l' (leste/direita), 'o' (oeste/esquerda)."""

    def seguir() -> None:
        inicio = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(inicio))
        esquerda, topo, direita, baixo = retangulo(hwnd)
        escala = user32.GetDpiForWindow(hwnd) / 96 if hasattr(user32, "GetDpiForWindow") else 1
        largura_min, altura_min = int(minimo[0] * escala), int(minimo[1] * escala)
        ponto = wintypes.POINT()
        while user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000:
            user32.GetCursorPos(ctypes.byref(ponto))
            dx, dy = ponto.x - inicio.x, ponto.y - inicio.y
            e, t, d, b = esquerda, topo, direita, baixo
            if "l" in direcao:
                d = max(direita + dx, e + largura_min)
            if "o" in direcao:
                e = min(esquerda + dx, d - largura_min)
            if "s" in direcao:
                b = max(baixo + dy, t + altura_min)
            if "n" in direcao:
                t = min(topo + dy, b - altura_min)
            posicionar(hwnd, e, t, d, b)
            time.sleep(1 / 120)

    threading.Thread(target=seguir, daemon=True).start()


def mover_com_mouse(hwnd: int) -> threading.Thread:
    """Arrasta a janela enquanto o botão esquerdo estiver apertado (a janela não tem a barra do Windows)."""

    def seguir() -> None:
        inicio = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(inicio))
        esquerda, topo, _, _ = retangulo(hwnd)
        ponto = wintypes.POINT()
        while user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000:
            user32.GetCursorPos(ctypes.byref(ponto))
            user32.SetWindowPos(hwnd, None, esquerda + ponto.x - inicio.x, topo + ponto.y - inicio.y, 0, 0,
                                SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
            time.sleep(1 / 120)

    fio = threading.Thread(target=seguir, daemon=True, name="stark-mover")
    fio.start()
    return fio


def janela_de_fundo(hwnd: int) -> None:
    """Tira o HUD da barra de tarefas e do Alt+Tab.
    (Sem WS_EX_LAYERED: com ele o WebView2 não desenha nada. Sem WS_EX_NOACTIVATE: o campo de chat precisa de teclado.)"""
    estilo = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    novo = (estilo | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW & ~WS_EX_NOACTIVATE
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, novo)
    sem_fundo_do_windows(hwnd)


def sem_fundo_do_windows(hwnd: int) -> None:
    """No tema escuro, o pywebview liga o fundo Mica do Windows 11 (DWMWA_SYSTEMBACKDROP_TYPE = 2).
    Esse fundo cinza (#202020) é pintado pelo Windows na janela inteira, por cima do recorte:
    era a "tela cinza" do HUD. Aqui ele é desligado (DWMSBT_NONE = 1)."""
    for atributo, valor in ((38, 1), (20, 0)):  # tipo do fundo: nenhum; barra escura: desligada
        v = ctypes.c_int(valor)
        dwmapi.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(v), ctypes.sizeof(v))


def _regiao(retangulos, dx: int = 0, dy: int = 0):
    regiao = gdi32.CreateRectRgn(0, 0, 0, 0)
    for x, y, w, h in retangulos:
        if w > 0 and h > 0:
            pedaco = gdi32.CreateRectRgn(x - dx, y - dy, x - dx + w, y - dy + h)
            gdi32.CombineRgn(regiao, regiao, pedaco, 2)  # RGN_OR
            gdi32.DeleteObject(pedaco)
    return regiao


def filhas(hwnd: int) -> list[int]:
    """Todas as janelas dentro do HUD, inclusive a do navegador (WebView2), que é de outro processo."""
    achadas: list[int] = []

    def anotar(filha, _):
        achadas.append(filha)
        return True

    user32.EnumChildWindows(hwnd, PROCURAR_FILHAS(anotar), 0)
    return achadas


def recortar(hwnd: int, retangulos: list[tuple[int, int, int, int]]) -> int:
    """Recorta a janela no formato dos painéis do HUD: fora deles a janela não existe,
    então ali aparece (e recebe o clique) o que estiver atrás. retangulos = (x, y, largura, altura).

    O recorte vai também em cada janela de dentro: o WebView2 desenha a página numa janela filha
    (pela composição da placa de vídeo), e o recorte só da janela de fora não esconde essa pintura."""
    user32.SetWindowRgn(hwnd, _regiao(retangulos), True)  # o Windows passa a ser dono da região
    esquerda, topo, _, _ = retangulo(hwnd)
    recortadas = 0
    for filha in filhas(hwnd):
        e, t, _, _ = retangulo(filha)
        if user32.SetWindowRgn(filha, _regiao(retangulos, e - esquerda, t - topo), True):
            recortadas += 1
    return recortadas


def recortar_circulo(hwnd: int) -> int:
    """Deixa a janela redonda (a bolinha): um círculo do tamanho do lado menor, no meio da janela.
    O que fica fora dele não existe, nem para o clique. Se a janela vier mais larga que alta (ou o contrário),
    sobra um círculo e não uma elipse. Vale também nas janelas de dentro, pelo mesmo motivo do recorte do HUD."""
    esquerda, topo, direita, baixo = retangulo(hwnd)
    largura, altura = direita - esquerda, baixo - topo
    lado = min(largura, altura)
    x0, y0 = (largura - lado) // 2, (altura - lado) // 2
    user32.SetWindowRgn(hwnd, gdi32.CreateEllipticRgn(x0, y0, x0 + lado, y0 + lado), True)
    recortadas = 0
    for filha in filhas(hwnd):
        e, t, _, _ = retangulo(filha)
        dx, dy = esquerda - e + x0, topo - t + y0  # o mesmo círculo, visto da janela de dentro
        if user32.SetWindowRgn(filha, gdi32.CreateEllipticRgn(dx, dy, dx + lado, dy + lado), True):
            recortadas += 1
    return recortadas


def quadrar(hwnd: int, lado_dip: int) -> tuple[int, int]:
    """Força a janela a ser um quadrado (o Windows ou o pywebview às vezes entregam outro tamanho).
    lado_dip vem em pixels de uma tela de 96 dpi e cresce com a escala do Windows."""
    escala = user32.GetDpiForWindow(hwnd) / 96 if hasattr(user32, "GetDpiForWindow") else 1
    lado = round(lado_dip * escala)
    user32.SetWindowPos(hwnd, None, 0, 0, lado, lado, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE)
    return lado, lado


def menu_de_contexto(itens: list[tuple[int, str] | None]) -> int:
    """Mostra um menu do botão direito junto do mouse e devolve o número do item escolhido (0 = nenhum).
    itens: (número, texto), ou None para uma linha separadora. Abre para cima e para a esquerda do mouse
    (a bolinha mora no canto de baixo da tela). Usa uma janela invisível própria deste fio como dona do menu."""
    MF_SEPARATOR, TPM_BOTTOMALIGN, TPM_RIGHTALIGN, TPM_NONOTIFY, TPM_RETURNCMD = 0x800, 0x20, 0x8, 0x80, 0x100
    dono = user32.CreateWindowExW(0, "STATIC", "Stark menu", 0x80000000, 0, 0, 0, 0, None, None, None, None)  # WS_POPUP
    if not dono:
        return 0
    menu = user32.CreatePopupMenu()
    try:
        for item in itens:
            if item is None:
                user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            else:
                user32.AppendMenuW(menu, 0, item[0], item[1])
        ponto = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(ponto))
        user32.SetForegroundWindow(dono)  # sem isso o menu não fecha ao clicar fora
        escolha = user32.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_NONOTIFY | TPM_BOTTOMALIGN | TPM_RIGHTALIGN, ponto.x, ponto.y, 0, dono, None)
        user32.PostMessageW(dono, 0, 0, 0)  # WM_NULL: ensina o Windows a fechar o menu direito
        return int(escolha)
    finally:
        user32.DestroyMenu(menu)
        user32.DestroyWindow(dono)


def encostar_no_canto(hwnd: int, referencia: int = 0, margem: int = 24) -> tuple[int, int]:
    """Põe a janela no canto inferior direito da área útil do monitor (acima da barra de tarefas), sempre no topo.
    A margem vem em pixels de uma tela de 96 dpi e cresce com a escala do Windows."""
    escala = user32.GetDpiForWindow(hwnd) / 96 if hasattr(user32, "GetDpiForWindow") else 1
    esquerda, topo, direita, baixo = retangulo(hwnd)
    _, _, area_direita, area_baixo = area_do_monitor(referencia or hwnd)
    x = area_direita - (direita - esquerda) - int(margem * escala)
    y = area_baixo - (baixo - topo) - int(margem * escala)
    user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
    return x, y


def cobrir_monitor(hwnd: int, referencia: int) -> tuple[int, int, int, int]:
    """Estica o HUD sobre o monitor inteiro onde está a janela de referência, sempre no topo."""
    e, t, d, b = area_do_monitor(referencia or hwnd, inteira=True)
    user32.SetWindowPos(hwnd, HWND_TOPMOST, e, t, d - e, b - t, SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_FRAMECHANGED)
    return e, t, d, b


def visivel(hwnd: int) -> bool:
    return bool(user32.IsWindowVisible(hwnd))


class AtalhoGlobal:
    """Um atalho de teclado que funciona com qualquer programa em foco (RegisterHotKey)."""

    MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000

    def __init__(self, tecla: str, acao) -> None:
        self.tecla = tecla
        self.acao = acao

    def iniciar(self) -> None:
        threading.Thread(target=self._ouvir, daemon=True, name="atalho").start()

    def _ouvir(self) -> None:
        if not user32.RegisterHotKey(None, 1, self.MOD_CONTROL | self.MOD_ALT | self.MOD_NOREPEAT, ord(self.tecla)):
            print(f"[janela] não consegui reservar Ctrl+Alt+{self.tecla} (outro programa já usa).")
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                threading.Thread(target=self.acao, daemon=True).start()
