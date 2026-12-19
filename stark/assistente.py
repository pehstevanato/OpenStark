"""O ciclo de voz do Stark: ouvir "Stark", entender o pedido, responder falando."""

from __future__ import annotations

import re
import threading
import time
import unicodedata

from . import lembretes, voz
from .estado import estado
from .cerebro import Cerebro
from .ouvido import Ouvido

# Como o Whisper costuma escrever "Stark" em português
PADRAO_ATIVACAO = re.compile(r"\b(?:e?i?s?tar(?:k|ke|que|qui|c)|stark?)\b")
ESPERA_PELO_PEDIDO = 8  # segundos esperando o pedido depois de "Stark" sozinho
JANELA_DE_CONVERSA = 10  # depois de responder, a próxima fala nesse tempo dispensa dizer "Stark"


def bipe() -> None:
    """Dois tons curtos e subindo: "estou ouvindo". Sai na hora, sem precisar de internet."""
    import numpy as np
    import sounddevice as sd

    taxa = 24000
    partes = []
    for freq in (880, 1320):
        t = np.arange(int(taxa * 0.07)) / taxa
        envelope = np.minimum(1, np.minimum(t, t[::-1]) * 120)
        partes.append(0.25 * np.sin(2 * np.pi * freq * t) * envelope)
    sd.play(np.concatenate(partes).astype(np.float32), taxa)
    sd.wait()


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
        self.conversa_ate = 0.0  # até quando dá para continuar a conversa sem dizer "Stark"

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
        self.conversa_ate = time.time() + JANELA_DE_CONVERSA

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
            if texto:
                print(f"[ouvido] {texto}")  # tudo o que ele entendeu, para ajustar a palavra "Stark" se precisar
            if self.ouvir_agora.is_set():  # pediu pelo botão: não precisa dizer "Stark"
                self.ouvir_agora.clear()
                if texto:
                    self.atender(texto)
                continue
            pedido = separar_pedido(texto)
            if pedido is None and texto and time.time() < self.conversa_ate:
                pedido = texto  # continuação da conversa: não precisa repetir "Stark"
            if pedido is None:
                if texto:  # a tela avisa que ouviu, mas faltou chamar pelo nome
                    estado.ignorado, estado.ignorado_em = texto, time.time()
                continue
            if not pedido:
                self.ouvido.pausado.set()
                bipe()
                self.ouvido.limpar()
                self.ouvido.pausado.clear()
                audio = self.ouvido.proxima_fala(espera=ESPERA_PELO_PEDIDO)
                if audio is None:
                    continue
                pedido = self.ouvido.transcrever(audio)
                print(f"[ouvido] {pedido}")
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


def falar_resposta(texto: str) -> None:
    """Respostas do chat digitado também são faladas, quando a voz está ligada."""
    if assistente_atual and assistente_atual.ouvido:
        threading.Thread(target=assistente_atual.falar, args=(texto,), daemon=True).start()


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
