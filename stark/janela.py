"""Janela do Stark (pywebview) e o ícone perto do relógio (pystray)."""

from __future__ import annotations

import threading

from . import servidor
from .estado import estado

janela = None
icone = None
_saindo = False


class Ponte:
    """Funções que o JavaScript da interface chama: window.pywebview.api.<nome>()."""

    def minimizar(self) -> None:
        janela.minimize()

    def esconder(self) -> None:
        janela.hide()

    def sair(self) -> None:
        sair()


def mostrar() -> None:
    janela.show()
    janela.restore()


def alternar_mudo() -> None:
    from .assistente import definir_mudo

    definir_mudo(not estado.mudo)


def sair() -> None:
    global _saindo
    _saindo = True
    if icone:
        icone.stop()
    janela.destroy()


def ao_fechar() -> bool:
    """Fechar a janela só esconde: o Stark continua rodando perto do relógio."""
    if _saindo:
        return True
    threading.Thread(target=janela.hide, daemon=True).start()
    return False


def desenhar_icone():
    from PIL import Image, ImageDraw

    imagem = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(imagem)
    d.ellipse((2, 2, 62, 62), outline=(227, 184, 90, 255), width=4)
    d.ellipse((12, 12, 52, 52), outline=(179, 38, 30, 255), width=6)
    d.ellipse((22, 22, 42, 42), fill=(205, 231, 242, 255))
    return imagem


def iniciar_icone() -> None:
    global icone
    import pystray

    icone = pystray.Icon(
        "stark",
        desenhar_icone(),
        "Stark",
        menu=pystray.Menu(
            pystray.MenuItem("Abrir Stark", lambda: mostrar(), default=True),
            pystray.MenuItem("Silenciar microfone", lambda: alternar_mudo(), checked=lambda _item: estado.mudo),
            pystray.MenuItem("Sair", lambda: sair()),
        ),
    )
    icone.run_detached()


def abrir_janela(url: str, depurar: bool = False) -> None:
    """Abre a janela e fica aqui até o Stark ser encerrado."""
    global janela
    import webview

    janela = webview.create_window(
        "Stark",
        url,
        width=1280,
        height=800,
        min_size=(1040, 680),
        frameless=True,
        easy_drag=False,  # arrasta só pela barra de cima (classe pywebview-drag-region)
        background_color="#07080A",
        js_api=Ponte(),
    )
    janela.events.closing += ao_fechar
    servidor.ao_mostrar = mostrar
    try:
        iniciar_icone()
    except Exception as erro:
        print(f"[janela] sem ícone na bandeja: {erro}")
    webview.start(debug=depurar)
