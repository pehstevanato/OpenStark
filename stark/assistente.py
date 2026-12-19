"""O ciclo de voz do Stark: ouvir "Stark", entender o pedido, responder falando."""

from __future__ import annotations

import re
import threading
import unicodedata

from . import lembretes, voz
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


class Assistente:
    def __init__(self, cerebro: Cerebro) -> None:
        self.cerebro = cerebro
        self.ouvido: Ouvido | None = None

    def falar(self, texto: str) -> None:
        """Fala sem se ouvir: pausa o microfone e descarta o eco depois."""
        assert self.ouvido
        self.ouvido.pausado.set()
        try:
            voz.falar(texto)
        except Exception as erro:  # sem internet, voz inválida...
            print(f"[voz] não consegui falar: {erro}")
        finally:
            self.ouvido.limpar()
            self.ouvido.pausado.clear()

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
        print('[voz] pronto. Diga "Stark" e o seu pedido.')

        while True:
            audio = self.ouvido.proxima_fala()
            texto = self.ouvido.transcrever(audio)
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


def iniciar_voz(cerebro: Cerebro) -> None:
    """Roda o ciclo de voz em segundo plano, sem travar o servidor."""

    def rodar_com_seguranca() -> None:
        try:
            Assistente(cerebro).rodar()
        except Exception as erro:
            print(f"[voz] desligada por erro: {erro}. O chat continua funcionando.")

    threading.Thread(target=rodar_com_seguranca, name="stark-voz", daemon=True).start()
