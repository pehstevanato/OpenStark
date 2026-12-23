"""O ciclo de voz do Stark: ouvir "Stark" (ou "Hey Stark"), entender o pedido, responder falando.

Enquanto ele fala, dá para interromper só falando por cima (com fone de ouvido, para ele não se ouvir),
pelo botão de parar ou pela tecla Esc.
"""

from __future__ import annotations

import os
import re
import threading
import time
import unicodedata
from collections import deque
from difflib import SequenceMatcher

from stark.ferramentas import lembretes
from stark.fala import vocabulario, voz
from stark.nucleo import versoes
from stark.nucleo.estado import estado
from stark.cerebro import Cerebro
from stark.fala.ouvido import Ouvido

# Como o Whisper costuma escrever "Stark" e "Hey Stark" em português
PADRAO_ATIVACAO = re.compile(
    r"\b(?:(?:h?e[iy]|hei)[\s,!]*)?(?:e?i?s?tar(?:k|ke|ki|que|qui|c)|stark?)\b"
    r"|\b(?:h?e[iy])s?tar(?:k|ke|ki|que|c)\b"  # tudo junto: "heystark", "eistark"
)
FATOR_DURANTE_FALA = 2.5  # enquanto o Stark fala, só conta voz mais alta que o eco dele
ESPERA_PELO_PEDIDO = 8  # segundos esperando o pedido depois de "Stark" sozinho
JANELA_DE_CONVERSA = 10  # depois de responder, a próxima fala nesse tempo dispensa dizer "Stark"
ESPERA_PELO_RESTO = 1.5  # segundos a mais quando a fala parou no meio ("o nome dele é...")

# Fala que só mostra que a pessoa está ouvindo: o Stark continua de onde parou
SO_ACOMPANHANDO = re.compile(r"(?:(?:a?ham|u?hum|h[mu]+m*|ah+|oh+|sei|t[aá]|ok|okay|certo|entendi|isso|legal|sim|é|e aí)[\s,.!]*)+")
# Pedido só para calar: não vira pergunta para o cérebro
SO_PARAR = re.compile(
    r"(?:(?:para|pare|p[aá]ra|parou|chega|sil[eê]ncio|quieto|calma|espera|espera a[ií]|pera|pera a[ií]|stop|"
    r"cala a boca|pode parar|para de falar|t[aá] bom|j[aá] deu)[\s,.!]*)+"
)
LIGACOES = set("a o as os e é ou um uma de do da dos das no na em por para pra pro com sem que se mas porque como qual quando meu minha".split())
SOLETRANDO = re.compile(r"(?<!\w)(?<![,\-] )(?!é)(?:[^\W\d_][\s,.\-]+){2,}[^\W\d_](?!\w)")


def parece_incompleta(texto: str) -> bool:
    """A pessoa parou para pensar, ou está soletrando: vale esperar o resto antes de responder."""
    texto = texto.strip()
    if not texto or texto.endswith("?"):
        return False
    if texto.endswith(("...", "…", ",", "-")):
        return True
    palavras = re.findall(r"\w+", texto.lower())
    if not palavras or palavras[-1] in LIGACOES:
        return bool(palavras)
    if len(palavras[-1]) == 1 and palavras[-1].isalpha():  # letra solta no fim
        return True
    return bool(re.search(r"\b(?:soletr\w*|(?:nome|escreve|chama)\b.{0,20}\bé \w{1,3})\W*$", texto.lower()))


def juntar_letras(texto: str) -> str:
    """"O nome é L, O, C, K, E" vira "O nome é Locke"."""

    def junta(achado: re.Match) -> str:
        trecho = achado.group()
        if re.match(r"[a-z]\s+[A-Z]", trecho):  # "com o L, O, C...": o primeiro "o" é da frase
            resto = SOLETRANDO.sub(junta, trecho[1:].lstrip())
            return f"{trecho[0]} {resto}"
        letras = re.findall(r"\w", trecho)
        if not any(sem_acentos(x.lower()) not in "aeiou" for x in letras):  # "e a o" não é soletrar
            return trecho
        return "".join(letras).capitalize()

    return SOLETRANDO.sub(junta, texto)


def e_eco(ouvido: str, falado: str) -> bool:
    """O microfone pegou a voz do próprio Stark (caixa de som em vez de fone)?"""
    palavras = re.findall(r"\w+", sem_acentos(ouvido.lower()))
    ditas = re.findall(r"\w+", sem_acentos(falado.lower()))
    # Só vale a mesma sequência: quem corrige ("não é vários, é Varus") também repete palavras da resposta
    igual = SequenceMatcher(None, palavras, ditas, autojunk=False).find_longest_match().size
    return len(palavras) >= 5 and igual / len(palavras) >= 0.8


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

    Devolve None se ninguém chamou. Cada versão atende pelo próprio nome.
    """
    nome = versoes.nome()
    if nome == "Stark":  # palavra que o Whisper confunde muito: tem um padrão só dela
        achado = PADRAO_ATIVACAO.search(sem_acentos(texto.lower()))
        fim = achado.end() if achado else None  # mesmo tamanho: só tiramos acentos, sem remover letras
    else:
        fim = versoes.fim_do_chamado(texto, nome)
    if fim is None:
        return None
    resto = texto[fim:]
    return resto.strip(" ,.!?;:-")


assistente_atual: "Assistente | None" = None  # a interface usa para o botão de microfone


class Assistente:
    def __init__(self, cerebro: Cerebro) -> None:
        self.cerebro = cerebro
        self.ouvido: Ouvido | None = None
        self.ouvir_agora = threading.Event()  # botão de microfone: a próxima fala já é o pedido
        self.conversa_ate = 0.0  # até quando dá para continuar a conversa sem dizer "Stark"
        self.parar_fala = threading.Event()  # botão de parar, Esc ou "Stark" no meio da fala
        self.pendente: str | None = None  # pedido feito interrompendo a fala ("Stark, para e me diz...")
        self.trocas: deque[str] = deque(maxlen=4)  # as últimas perguntas e respostas por voz
        self._trava_fala = threading.Lock()

    def interromper(self) -> bool:
        """Para a fala na hora. Devolve True se ele estava falando."""
        falando = estado.modo == "falando"
        self.parar_fala.set()
        return falando

    def falar(self, texto: str, vigiar: bool = False) -> bool:
        """Fala o texto. Devolve False se foi interrompido.

        Sem `vigiar` (chat digitado, lembretes), o microfone fica pausado: ele não se ouve.
        Com `vigiar` (conversa por voz), o microfone continua ligado: falar por cima interrompe.
        """
        assert self.ouvido
        if not voz.som_ligado():
            return True
        with self._trava_fala:
            self.parar_fala.clear()
            voz.pausa.clear()
            vigiar = vigiar and interromper_por_voz() and not estado.mudo
            fim = threading.Event()
            vigia = None
            if vigiar:
                vigia = threading.Thread(target=self._vigiar, args=(fim, texto), daemon=True, name="stark-vigia")
                vigia.start()
            else:
                self.ouvido.pausado.set()
            estado.definir_modo("falando")
            completo = True
            try:
                completo = voz.falar(texto, self.parar_fala)
            except Exception as erro:  # sem internet e sem voz local, por exemplo
                print(f"[voz] não consegui falar: {erro}")
            finally:
                fim.set()
                estado.definir_modo("ouvindo")
                if vigia:
                    vigia.join(timeout=60)  # se a pessoa começou a falar no finzinho, espera ela terminar
                voz.pausa.clear()
                self.ouvido.limpar()
                self.ouvido.pausado.clear()
            if not completo:
                print("[voz] fala interrompida.")
            return completo

    def _segurar_fala(self) -> None:
        estado.captando = True
        voz.pausa.set()

    @staticmethod
    def _soltar_fala() -> None:
        estado.captando = False
        voz.pausa.clear()

    def _vigiar(self, fim: threading.Event, falado: str) -> None:
        """Enquanto o Stark fala: se alguém falar por cima, ele se cala na hora e escuta.

        Se era um pedido ou uma correção, larga a resposta e atende. Se era só um "aham", barulho ou o eco
        dele mesmo, continua de onde parou.
        """
        assert self.ouvido
        so_pelo_nome = False  # ouviu o próprio eco: está sem fone, então volta a exigir o nome
        while not fim.is_set():
            audio = self.ouvido.proxima_fala(
                cancelar=fim, fator=FATOR_DURANTE_FALA,
                ao_comecar=None if so_pelo_nome else self._segurar_fala, ao_desistir=self._soltar_fala,
            )
            if audio is None:
                return
            try:
                texto = self._transcrever_ate_o_fim(audio)
                pedido = separar_pedido(texto)
                if pedido is None and texto and not so_pelo_nome:
                    if e_eco(texto, falado):
                        print(f"[ouvido] ouvi a mim mesmo ({texto}); nesta fala só paro pelo nome. Com fone isso não acontece.")
                        so_pelo_nome = True
                    elif self._e_resposta(fim, falado) or not SO_ACOMPANHANDO.fullmatch(texto.lower().strip()):
                        pedido = texto
                if pedido is None:
                    continue
                print(f"[ouvido] interrompeu: {texto}")
                if not SO_PARAR.fullmatch(pedido.lower().strip()):
                    self.pendente = pedido
                self.parar_fala.set()
                return
            finally:
                self._soltar_fala()

    @staticmethod
    def _e_resposta(fim: threading.Event, falado: str) -> bool:
        """Um "sim" no meio da fala é só acompanhamento; no fim dela, ou na pergunta que a encerra, é resposta."""
        falado, ditas = " ".join(falado.split()), voz.locutor.ditas
        return fim.is_set() or (falado.endswith("?") and bool(ditas) and falado.endswith(ditas[-1]))

    def _transcrever_ate_o_fim(self, audio) -> str:
        """Transcreve; se a frase parou no meio, espera o resto."""
        assert self.ouvido
        texto = self.ouvido.transcrever(audio)
        for _ in range(4):
            if not parece_incompleta(texto):
                break
            resto = self.ouvido.proxima_fala(espera=ESPERA_PELO_RESTO)
            if resto is None:
                break
            texto = f"{texto} {self.ouvido.transcrever(resto)}".strip()
        return juntar_letras(texto)

    def atender(self, pedido: str) -> None:
        print(f"Você: {pedido}")
        try:
            resposta = self.cerebro.responder(pedido, por_voz=True)
        except RuntimeError as erro:
            resposta = str(erro)
        print(f"Stark: {resposta}")
        self.ouvido.contexto = resposta[-120:]
        self.trocas.append(f"{pedido} {resposta}")
        self.ouvido.assunto = " ".join(self.trocas)
        vocabulario.acompanhar(self.ouvido.assunto, getattr(self.cerebro, "modelo", None))
        if not self.falar(resposta, vigiar=True):
            self.cerebro.cortada = " ".join(voz.locutor.ditas)
        self.conversa_ate = time.time() + JANELA_DE_CONVERSA

    def pedir_e_atender(self, pedido: str) -> None:
        """Atende um pedido; se veio só "Stark", apita e espera o pedido."""
        assert self.ouvido
        if not pedido:
            self.ouvido.pausado.set()
            if voz.som_ligado():
                bipe()
            self.ouvido.limpar()
            self.ouvido.pausado.clear()
            audio = self.ouvido.proxima_fala(espera=ESPERA_PELO_PEDIDO)
            if audio is None:
                return
            pedido = self._transcrever_ate_o_fim(audio)
            print(f"[ouvido] {pedido}")
            if not pedido:
                return
        self.atender(pedido)

    @staticmethod
    def _comecou_a_ouvir() -> None:
        estado.captando = True  # a bolinha mostra que ele está te ouvindo

    @staticmethod
    def _parou_de_ouvir() -> None:
        estado.captando = False

    def rodar(self) -> None:
        print("[voz] carregando o ouvido...")
        self.ouvido = Ouvido()
        self.ouvido.iniciar()
        lembretes.falar_em_voz = self.falar  # lembretes também são falados
        global assistente_atual
        assistente_atual = self
        estado.microfone = True
        estado.definir_modo("ouvindo")
        print(f'[voz] pronto. Diga "{versoes.nome()}" e o seu pedido.')

        while True:
            if self.pendente is not None:  # interrompeu a fala com um pedido novo
                pedido, self.pendente = self.pendente, None
                self.pedir_e_atender(pedido)
                continue
            audio = self.ouvido.proxima_fala(ao_comecar=self._comecou_a_ouvir, ao_desistir=self._parou_de_ouvir)
            try:
                texto = self._transcrever_ate_o_fim(audio)
            finally:
                estado.captando = False  # a bolinha volta para a espera (ou vai para "pensando")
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
            self.pedir_e_atender(pedido)


def interromper_por_voz() -> bool:
    """STARK_INTERROMPER=0 desliga a interrupção por voz (útil com caixa de som alta, sem fone)."""
    return os.environ.get("STARK_INTERROMPER", "1") != "0"


def interromper_fala() -> bool:
    """Botão de parar / Esc. Devolve True se ele estava falando."""
    return bool(assistente_atual) and assistente_atual.interromper()


def definir_som(ligado: bool) -> None:
    """Botão de som: desligado, ele para de falar na hora e passa a responder só por texto."""
    from stark.nucleo.configuracoes import salvar_configuracoes

    salvar_configuracoes({"STARK_SOM": "1" if ligado else "0"})
    estado.som = ligado
    if not ligado:
        interromper_fala()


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
    if voz.som_ligado():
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
