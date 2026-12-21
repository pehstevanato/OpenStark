"""Janela do Stark (pywebview), o HUD em modo overlay, a bolinha no canto da tela e o ícone perto do relógio (pystray)."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from stark import servidor
from stark.desktop import win32
from stark.nucleo.estado import estado

TITULO = "Stark"
TITULO_HUD = "Stark HUD"
TITULO_BOLINHA = "Stark Bolinha"
TAMANHO_BOLINHA = 88
ITEM_ABRIR, ITEM_MUTAR, ITEM_CANTO, ITEM_ESCONDER = 1, 2, 3, 4

TAMANHO_MINIMO = (1040, 680)
ATALHO_HUD = "H"  # Ctrl+Alt+H liga e desliga o HUD
ICONE = Path(__file__).resolve().parent.parent / "recursos" / "stark.ico"

janela = None
hud = None
bolinha = None
icone = None
_saindo = False
_url = ""
_trava_hud = threading.Lock()
_trava_bolinha = threading.Lock()
_janela_estava_visivel = True
_moldura = {"estado": "normal", "antes": None}  # normal | maximizada | tela_cheia
_hud_hwnd = {"valor": 0, "recorte": [], "referencia": 0, "avisos": 0}


def recortar_hud(retangulos: list[tuple[int, int, int, int]]) -> None:
    """A página do HUD manda onde estão os painéis; a janela fica só com esses pedaços."""
    _hud_hwnd["recorte"] = retangulos
    hwnd = _hud_hwnd["valor"]
    if not hwnd or hud is None:
        return
    win32.sem_fundo_do_windows(hwnd)  # o pywebview religa o fundo Mica se o tema do Windows mudar
    filhas = win32.recortar(hwnd, retangulos)
    # se algo tirou o HUD do lugar (o pywebview às vezes reposiciona), estica de novo
    area = win32.area_do_monitor(_hud_hwnd["referencia"] or hwnd, inteira=True)
    if win32.retangulo(hwnd) != area:
        win32.cobrir_monitor(hwnd, _hud_hwnd["referencia"])
    if _hud_hwnd["avisos"] < 2:
        _hud_hwnd["avisos"] += 1
        print(f"[hud] recorte com {len(retangulos)} painéis (+{filhas} janelas de dentro); janela em {win32.retangulo(hwnd)}")


class Ponte:
    """Funções que o JavaScript da interface chama: window.pywebview.api.<nome>()."""

    def minimizar(self) -> None:
        janela.minimize()

    def esconder(self) -> None:
        janela.hide()

    def sair(self) -> None:
        sair()

    def maximizar(self) -> str:
        return alternar_moldura("maximizada")

    def tela_cheia(self) -> str:
        return alternar_moldura("tela_cheia")

    def sair_da_tela_cheia(self) -> str:
        return alternar_moldura("tela_cheia") if _moldura["estado"] == "tela_cheia" else _moldura["estado"]

    def estado_da_janela(self) -> str:
        return _moldura["estado"]

    def redimensionar(self, direcao: str) -> None:
        if _moldura["estado"] == "normal" and direcao and set(direcao) <= set("nslo"):
            win32.redimensionar_com_mouse(_hwnd(), direcao, TAMANHO_MINIMO)

    def mover(self) -> None:
        if _moldura["estado"] == "normal":
            win32.mover_com_mouse(_hwnd())

    def alternar_hud(self) -> bool:
        return alternar_hud()


class PonteBolinha:
    """O que a bolinha pode pedir: um clique silencia o microfone, dois cliques abrem o Stark,
    arrastar muda de lugar e o botão direito abre um menu."""

    def abrir(self) -> None:
        mostrar()

    def mutar(self) -> None:
        alternar_mudo()

    def mover(self) -> None:
        win32.mover_com_mouse(win32.achar_janela(TITULO_BOLINHA, tentativas=1))

    def menu(self) -> None:
        itens = [
            (ITEM_ABRIR, "Abrir o Stark"),
            (ITEM_MUTAR, "Ativar o microfone" if estado.mudo else "Silenciar o microfone"),
            None,
            (ITEM_CANTO, "Voltar para o canto"),
            (ITEM_ESCONDER, "Esconder a bolinha"),
        ]
        acoes = {ITEM_ABRIR: mostrar, ITEM_MUTAR: alternar_mudo, ITEM_CANTO: voltar_ao_canto, ITEM_ESCONDER: esconder_bolinha}
        acao = acoes.get(win32.menu_de_contexto(itens))
        if acao:
            acao()


def _hwnd() -> int:
    return win32.achar_janela(TITULO, tentativas=1)


def alternar_moldura(alvo: str) -> str:
    """Maximizar ocupa a tela sem cobrir a barra de tarefas; tela cheia cobre tudo.
    Apertar de novo volta ao tamanho de antes."""
    hwnd = _hwnd()
    if not hwnd:
        return _moldura["estado"]
    if _moldura["estado"] == alvo:
        if _moldura["antes"]:
            win32.posicionar(hwnd, *_moldura["antes"])
        _moldura.update(estado="normal", antes=None)
    else:
        if _moldura["estado"] == "normal":
            _moldura["antes"] = win32.retangulo(hwnd)
        win32.posicionar(hwnd, *win32.area_do_monitor(hwnd, inteira=alvo == "tela_cheia"))
        _moldura["estado"] = alvo
    return _moldura["estado"]


# --- HUD (modo overlay) -----------------------------------------------------------


def alternar_hud() -> bool:
    definir_hud(hud is None)
    return hud is not None


def definir_hud(ligar: bool) -> str:
    """Liga ou desliga o HUD transparente por cima da tela. A janela principal some enquanto ele está ligado."""
    global hud, _janela_estava_visivel
    import webview

    with _trava_hud:
        if ligar and hud is None:
            referencia = _hwnd()
            _janela_estava_visivel = bool(referencia and win32.user32.IsWindowVisible(referencia))
            # Nasce fora da tela e só aparece depois de esticado e com o fundo transparente.
            hud = webview.create_window(
                TITULO_HUD,
                _url + "hud.html",
                frameless=True,
                on_top=True,
                easy_drag=False,
                resizable=False,
                shadow=False,
                background_color="#140508",
                x=-30000,
                y=-30000,
                width=800,
                height=600,
            )

            def preparar() -> None:
                import time

                try:
                    hwnd = win32.achar_janela(TITULO_HUD, tentativas=150)
                    if not hwnd:
                        print("[hud] não achei a janela do HUD.")
                        return
                    # espera o pywebview terminar de mostrar a janela; antes disso ele desfaz a posição
                    for _ in range(100):
                        if win32.visivel(hwnd):
                            break
                        time.sleep(0.1)
                    time.sleep(0.3)
                    _hud_hwnd.update(valor=hwnd, referencia=referencia)
                    win32.recortar(hwnd, _hud_hwnd["recorte"])  # invisível até a página mandar os painéis
                    win32.janela_de_fundo(hwnd)
                    area = win32.cobrir_monitor(hwnd, referencia)
                    print(f"[hud] janela pronta: monitor {area}, agora em {win32.retangulo(hwnd)}")
                except Exception as erro:
                    import traceback

                    print(f"[hud] erro ao preparar: {erro}")
                    traceback.print_exc()

            threading.Thread(target=preparar, daemon=True).start()
            if janela and _janela_estava_visivel:
                janela.hide()
            estado.hud = True
            return "HUD ligado. Ctrl+Alt+H desliga."
        if not ligar and hud is not None:
            alvo, hud = hud, None
            _hud_hwnd.update(valor=0, recorte=[], avisos=0)
            estado.hud = False
            alvo.destroy()
            if janela and _janela_estava_visivel:
                mostrar()
            return "HUD desligado."
        return "O HUD já está " + ("ligado." if ligar else "desligado.")


# --- bolinha no canto da tela ------------------------------------------------------


def bolinha_ligada() -> bool:
    return bolinha is not None


def definir_bolinha(ligar: bool) -> bool:
    """Liga ou desliga a bolinha: uma janelinha redonda, sempre no topo, no canto inferior direito.
    Ela mostra o que o Stark está fazendo; clicar abre a janela e arrastar muda de lugar."""
    global bolinha
    import webview

    with _trava_bolinha:
        if ligar and bolinha is None:
            bolinha = webview.create_window(
                TITULO_BOLINHA,
                _url + "bolinha.html",
                frameless=True,
                on_top=True,
                easy_drag=False,
                resizable=False,
                shadow=False,
                focus=False,
                background_color="#07080A",
                x=-30000,
                y=-30000,
                width=TAMANHO_BOLINHA,
                height=TAMANHO_BOLINHA,
                js_api=PonteBolinha(),
            )
            threading.Thread(target=_preparar_bolinha, daemon=True, name="stark-bolinha").start()
        elif not ligar and bolinha is not None:
            alvo, bolinha = bolinha, None
            alvo.destroy()
    return bolinha is not None


def _preparar_bolinha() -> None:
    """Espera a janela aparecer, deixa redonda, tira da barra de tarefas e encosta no canto."""
    import time

    try:
        hwnd = win32.achar_janela(TITULO_BOLINHA, tentativas=150)
        if not hwnd:
            print("[bolinha] não achei a janela.")
            return
        for _ in range(100):  # antes de aparecer, o pywebview desfaz qualquer posição
            if win32.visivel(hwnd):
                break
            time.sleep(0.1)
        time.sleep(0.3)
        win32.janela_de_fundo(hwnd)
        win32.quadrar(hwnd, TAMANHO_BOLINHA)
        win32.recortar_circulo(hwnd)
        win32.encostar_no_canto(hwnd, win32.achar_janela(TITULO, tentativas=1))
        print(f"[bolinha] janela pronta em {win32.retangulo(hwnd)}")
    except Exception as erro:
        print(f"[bolinha] erro ao preparar: {erro}")


def voltar_ao_canto() -> None:
    hwnd = win32.achar_janela(TITULO_BOLINHA, tentativas=1)
    if hwnd:
        win32.encostar_no_canto(hwnd, win32.achar_janela(TITULO, tentativas=1))


def _lembrar_bolinha(ligada: bool) -> None:
    """Guarda a escolha, para a bolinha continuar escondida (ou aparecendo) na próxima vez que o Stark abrir."""
    from stark.nucleo.configuracoes import salvar_configuracoes

    try:
        salvar_configuracoes({"STARK_BOLINHA": "1" if ligada else "0"})
    except (OSError, ValueError) as erro:
        print(f"[bolinha] não consegui guardar a escolha: {erro}")


def esconder_bolinha() -> None:
    _lembrar_bolinha(False)
    definir_bolinha(False)


def alternar_bolinha() -> None:
    ligar = bolinha is None
    _lembrar_bolinha(ligar)
    definir_bolinha(ligar)


# --- janela principal e bandeja ----------------------------------------------------


def mostrar() -> None:
    janela.show()
    janela.restore()


def alternar_mudo() -> None:
    from stark.fala.assistente import definir_mudo

    definir_mudo(not estado.mudo)


def alternar_som() -> None:
    from stark.fala.assistente import definir_som

    definir_som(not estado.som)


def sair() -> None:
    global _saindo
    _saindo = True
    if icone:
        icone.stop()
    if hud is not None:
        hud.destroy()
    if bolinha is not None:
        bolinha.destroy()
    janela.destroy()


def ao_fechar() -> bool:
    """Fechar a janela só esconde: o Stark continua rodando perto do relógio."""
    if _saindo:
        return True
    threading.Thread(target=janela.hide, daemon=True).start()
    return False


def desenhar_icone():
    from PIL import Image, ImageDraw

    if ICONE.exists():
        return Image.open(ICONE)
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
            pystray.MenuItem("Modo overlay (Ctrl+Alt+H)", lambda: alternar_hud(), checked=lambda _item: hud is not None),
            pystray.MenuItem("Bolinha no canto", lambda: alternar_bolinha(), checked=lambda _item: bolinha is not None),
            pystray.MenuItem("Silenciar microfone", lambda: alternar_mudo(), checked=lambda _item: estado.mudo),
            pystray.MenuItem("Som (fala) ligado", lambda: alternar_som(), checked=lambda _item: estado.som),
            pystray.MenuItem("Sair", lambda: sair()),
        ),
    )
    icone.run_detached()


def abrir_janela(url: str, depurar: bool = False, escondida: bool = False) -> None:
    """Abre a janela e fica aqui até o Stark ser encerrado. Escondida: só o ícone da bandeja (início com o Windows)."""
    global janela, _url
    import webview

    _url = url
    janela = webview.create_window(
        TITULO,
        url,
        width=1280,
        height=800,
        min_size=TAMANHO_MINIMO,
        frameless=True,
        easy_drag=False,  # mover é pela barra de cima: o JavaScript chama Ponte.mover
        hidden=escondida,
        background_color="#07080A",
        js_api=Ponte(),
    )
    janela.events.closing += ao_fechar
    servidor.ao_mostrar = mostrar
    servidor.ao_recortar_hud = recortar_hud
    servidor.ao_bolinha = definir_bolinha
    if os.environ.get("STARK_BOLINHA", "1") == "1":
        definir_bolinha(True)  # nasce junto, antes do webview.start
    try:
        iniciar_icone()
    except Exception as erro:
        print(f"[janela] sem ícone na bandeja: {erro}")
    win32.AtalhoGlobal(ATALHO_HUD, alternar_hud).iniciar()
    webview.start(debug=depurar, icon=str(ICONE) if ICONE.exists() else None)
