"""O ciclo de voz do Stark: ouvir "Stark", entender o pedido, responder falando."""

from __future__ import annotations

import re
import threading
import unicodedata

from . import lembretes, voz
from .estado import estado
from .cerebro import Cerebro
from .ouvido import Ouvido

# Como o Whisper costuma escrever "Stark" em português
PADRAO_ATIVACAO = re.compile(r"\b(?:e?i?s?tar(?:k|ke|que|qui|c)|stark?)\b")
ESPERA_PELO_PEDIDO = 6  # segundos esperando o pedido depois de "Stark" sozinho


def sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def separar_pedido(texto: str) -> str | None:
    """Se a fala chama o Stark, devolve o pedido que vem depois ("" se não tem nada).

    Devolve None se ninguém chamou o Stark.
    """
    normal = sem_acentos(texto.lower())
    achado = PADRAO_ATIVACAO.search(normal)
    if not achado:
        return None
    resto = texto[achado.end():]  # mesmo tamanho: só tiramos acentos, sem remover letras
    return resto.strip(" ,.!?;:-")


assistente_atual: "Assistente | None" = None  # a interface usa para o botão de microfone


class Assistente:
    def __init__(self, cerebro: Cerebro) -> None:
        self.cerebro = cerebro
        self.ouvido: Ouvido | None = None
        self.ouvir_agora = threading.Event()  # botão de microfone: a próxima fala já é o pedido

    def falar(self, texto: str) -> None:
        """Fala sem se ouvir: pausa o microfone e descarta o eco depois."""
        assert self.ouvido
        self.ouvido.pausado.set()
        estado.definir_modo("falando")
        try:
            voz.falar(texto)
        except Exception as erro:  # sem internet, voz inválida...
            print(f"[voz] não consegui falar: {erro}")
        finally:
            self.ouvido.limpar()
            self.ouvido.pausado.clear()
            estado.definir_modo("ouvindo")

    def atender(self, pedido: str) -> None:
        print(f"Você: {pedido}")
        try:
            resposta = self.cerebro.responder(pedido)
        except RuntimeError as erro:
            resposta = str(erro)
        print(f"Stark: {resposta}")
        self.falar(resposta)

    def rodar(self) -> None:
        print("[voz] carregando o ouvido...")
        self.ouvido = Ouvido()
        self.ouvido.iniciar()
        lembretes.falar_em_voz = self.falar  # lembretes também são falados
        global assistente_atual
        assistente_atual = self
        estado.microfone = True
        estado.definir_modo("ouvindo")
        print('[voz] pronto. Diga "Stark" e o seu pedido.')

        while True:
            audio = self.ouvido.proxima_fala()
            texto = self.ouvido.transcrever(audio)
            if self.ouvir_agora.is_set():  # pediu pelo botão: não precisa dizer "Stark"
                self.ouvir_agora.clear()
                if texto:
                    self.atender(texto)
                continue
            pedido = separar_pedido(texto)
            if pedido is None:
                continue  # conversa que não era com o Stark
            if not pedido:
                self.falar("Pois não?")
                audio = self.ouvido.proxima_fala(espera=ESPERA_PELO_PEDIDO)
                if audio is None:
                    continue
                pedido = self.ouvido.transcrever(audio)
                if not pedido:
                    continue
            self.atender(pedido)


def definir_mudo(mudo: bool) -> bool:
    """Botão de mudo: com o microfone silenciado, o Stark não escuta nem a palavra "Stark"."""
    estado.mudo = mudo
    if not assistente_atual or not assistente_atual.ouvido:
        return False
    if mudo:
        assistente_atual.ouvido.mudo.set()
        assistente_atual.ouvir_agora.clear()
    else:
        assistente_atual.ouvido.limpar()
        assistente_atual.ouvido.mudo.clear()
    return True


def escutar_pelo_botao() -> bool:
    """Botão de microfone da interface: avisa que está ouvindo e trata a próxima fala como pedido."""
    if not assistente_atual or estado.mudo:
        return False
    assistente_atual.ouvir_agora.set()
    threading.Thread(target=assistente_atual.falar, args=("Pode falar.",), daemon=True).start()
    return True


def iniciar_voz(cerebro: Cerebro) -> None:
    """Roda o ciclo de voz em segundo plano, sem travar o servidor."""

    def rodar_com_seguranca() -> None:
        try:
            Assistente(cerebro).rodar()
        except Exception as erro:
            print(f"[voz] desligada por erro: {erro}. O chat continua funcionando.")
            estado.microfone = False
            estado.definir_modo("parado")

    threading.Thread(target=rodar_com_seguranca, name="stark-voz", daemon=True).start()
