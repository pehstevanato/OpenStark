"""Voz do Stark: transforma texto em fala, frase por frase, e toca enquanto prepara a próxima.

Três motores, todos gratuitos:
  - edge  (padrão): vozes neurais da Microsoft pelo edge-tts. Mais naturais; precisam de internet.
  - piper (local):  Piper, roda no próprio PC, sem internet. Na primeira vez baixa a voz (~60 MB)
                    para ~/.stark/vozes.
  - xtts  (local, opcional): XTTS-v2 (modelo de ~2 GB, uso NÃO comercial, licença CPML). Fala com
                    uma das vozes que já vêm no modelo, ou imita uma gravação sua em
                    ~/.stark/referencias (só use voz de quem autorizou). Em CPU é pesado.
  - fish  (online, opcional): API do Fish Audio, modelo GRATUITO s3-pro-free (limites de uso justo, sem garantia
                    de latência). Precisa de FISH_API_KEY no ~/.stark/chaves.env. Nunca usa modelo pago sozinho.
Se o Edge, o XTTS ou o Fish falharem, o Stark cai para o Piper sozinho.

Teste:
  uv run python -m stark.fala.voz "Olá, eu sou o Stark."
  uv run python -m stark.fala.voz --motor piper "Agora rodando local."
  uv run python -m stark.fala.voz --listar        (vozes do Edge que falam português)
  uv run python -m stark.fala.comparar_vozes      (gera as mesmas frases em cada voz, para você ouvir)
"""

from __future__ import annotations

import os
import queue
import re
import sys
import threading
import time
from typing import Callable

import numpy as np

# Os motores ficam em stark/fala/motores/. Os nomes abaixo são reexportados aqui para o resto do Stark
# (e os testes) continuarem usando `voz.sintetizar_fish`, `voz.VOZES_PIPER` etc.
from stark.fala.motores.edge import TAXA_VOZ, VOZ_PADRAO, listar_vozes, sintetizar_edge, voz_atual  # noqa: F401
from stark.fala.motores.fish import (  # noqa: F401
    estilo_fish, listar_vozes_fish, modelo_fish, sintetizar_fish, voz_fish_atual,
)
from stark.fala.motores.piper import (  # noqa: F401
    VOZ_PIPER_PADRAO, VOZES_PIPER, carregar_piper, sintetizar_piper, voz_piper_atual,
)
from stark.fala.motores.xtts import carregar_xtts, sintetizar_xtts, voz_xtts_atual, xtts_licenca_aceita  # noqa: F401

MOTORES = ("edge", "piper", "xtts", "fish")
BLOCO = 1024  # amostras por escrita na placa de som (~45 ms): dá para parar quase na hora
_avisou_motor: dict[str, bool] = {}
pausa = threading.Event()  # ligada, a fala congela onde está (alguém começou a falar por cima)


# --- preferências ----------------------------------------------------------------


def motor_atual() -> str:
    motor = os.environ.get("STARK_MOTOR_VOZ", "edge")
    return motor if motor in MOTORES else "edge"


def nome_da_voz() -> str:
    """Texto curto para o painel: a voz do motor que está valendo (e não sempre a do Edge)."""
    motor = motor_atual()
    if motor == "edge":
        return voz_atual()
    if motor == "piper":
        return f"Piper · {voz_piper_atual()}"
    if motor == "xtts":
        return f"XTTS · {voz_xtts_atual()}"
    apelido = os.environ.get("STARK_NOME_VOZ", "").strip()
    return f"Fish · {apelido}" if apelido else ("Fish Audio" if voz_fish_atual() else "Fish · voz padrão")


def som_ligado() -> bool:
    """Botão de som: desligado, o Stark só responde por texto."""
    return os.environ.get("STARK_SOM", "1") != "0"


# --- frases ------------------------------------------------------------------------


def dividir_em_frases(texto: str, maximo: int = 220) -> list[str]:
    """Quebra a resposta em frases para começar a falar a primeira enquanto as outras são geradas.
    Frases curtinhas ("Pronto.") são juntadas à seguinte, para não picotar a fala."""
    texto = re.sub(r"\s+", " ", texto).strip()
    if not texto:
        return []
    pedacos = re.split(r"(?<=[.!?…;:])\s+", texto)
    frases: list[str] = []
    for pedaco in pedacos:
        while len(pedaco) > maximo:  # frase enorme: corta na última vírgula antes do limite
            corte = pedaco.rfind(", ", 0, maximo)
            corte = corte + 1 if corte > 40 else maximo
            frases.append(pedaco[:corte].strip())
            pedaco = pedaco[corte:].strip()
        if pedaco:
            frases.append(pedaco)
    juntas: list[str] = []
    for frase in frases:
        if juntas and len(juntas[-1]) < 14:
            juntas[-1] = f"{juntas[-1]} {frase}"
        else:
            juntas.append(frase)
    return juntas


def sintetizar_frase(frase: str) -> tuple[np.ndarray, int]:
    """Usa o motor escolhido; se o Edge ou o XTTS falharem, tenta o Piper local."""
    motor = motor_atual()
    if motor == "piper":
        return sintetizar_piper(frase)
    if motor in ("xtts", "fish"):
        try:
            return sintetizar_xtts(frase) if motor == "xtts" else sintetizar_fish(frase)
        except Exception as erro:
            if not _avisou_motor.get(motor):  # avisa uma vez, para não encher o terminal
                print(f"[voz] {motor} falhou ({erro}); usando a voz local Piper.")
                _avisou_motor[motor] = True
            return sintetizar_piper(frase)
    try:
        return sintetizar_edge(frase)
    except Exception as erro:
        print(f"[voz] Edge falhou ({erro}); usando a voz local.")
        return sintetizar_piper(frase)


# --- tocar -------------------------------------------------------------------------


def tocar(audio: np.ndarray, taxa: int, parar: threading.Event) -> bool:
    """Toca em blocos pequenos para poder parar quase na hora. Devolve False se foi interrompido."""
    import sounddevice as sd

    with sd.OutputStream(samplerate=taxa, channels=1, dtype="float32", blocksize=BLOCO) as saida:
        for inicio in range(0, len(audio), BLOCO):
            while pausa.is_set() and not parar.is_set():
                time.sleep(0.02)
            if parar.is_set():
                saida.abort()
                return False
            saida.write(np.ascontiguousarray(audio[inicio:inicio + BLOCO], dtype=np.float32))
    return not parar.is_set()


class Locutor:
    """Fala em streaming: gera a frase seguinte enquanto a atual toca, e para quando pedirem."""

    def __init__(self, sintetizar: Callable[[str], tuple[np.ndarray, int]] = sintetizar_frase,
                 tocar: Callable[[np.ndarray, int, threading.Event], bool] = tocar) -> None:
        self.sintetizar = sintetizar
        self.tocar = tocar
        self.primeiro_som: float | None = None  # segundos até a primeira frase começar a tocar
        self.ditas: list[str] = []  # frases que chegaram a tocar: o que a pessoa ouviu antes de interromper

    def falar(self, texto: str, parar: threading.Event | None = None) -> bool:
        """Devolve True se falou tudo, False se foi interrompido."""
        parar = parar or threading.Event()
        frases = dividir_em_frases(texto)
        self.ditas = []
        if not frases:
            return True
        prontas: queue.Queue = queue.Queue(maxsize=2)  # no máximo 2 frases adiantadas
        inicio = time.perf_counter()
        self.primeiro_som = None

        def gerar() -> None:
            for frase in frases:
                if parar.is_set():
                    break
                try:
                    prontas.put((frase, *self.sintetizar(frase)))
                except Exception as erro:
                    prontas.put(erro)
                    return
            prontas.put(None)

        threading.Thread(target=gerar, daemon=True, name="stark-sintese").start()
        while True:
            try:
                item = prontas.get(timeout=0.1)
            except queue.Empty:
                if parar.is_set():
                    return False
                continue
            if item is None:
                return not parar.is_set()
            if isinstance(item, Exception):
                raise item
            if self.primeiro_som is None:
                self.primeiro_som = time.perf_counter() - inicio
            if parar.is_set():
                return False
            self.ditas.append(item[0])
            if not self.tocar(item[1], item[2], parar):
                return False


locutor = Locutor()


def falar(texto: str, parar: threading.Event | None = None) -> bool:
    if not texto.strip() or not som_ligado():
        return True
    return locutor.falar(texto, parar)


def preparar_voz_local() -> None:
    """Com o motor local escolhido, baixa e carrega a voz logo ao abrir (a primeira fala sai rápida)."""
    motor = motor_atual()
    if motor == "edge":
        return
    try:
        if motor == "xtts":
            carregar_xtts()
            print(f"[voz] XTTS pronto: {voz_xtts_atual()}")
        carregar_piper()  # o Piper também fica pronto: é o reserva se o motor principal falhar
        print(f"[voz] voz local pronta: {voz_piper_atual()}")
    except Exception as erro:
        print(f"[voz] não consegui preparar a voz local: {erro}")


if __name__ == "__main__":
    from stark.nucleo.config import carregar_chaves

    carregar_chaves()  # as escolhas salvas nas configurações valem também no teste por terminal
    argumentos = sys.argv[1:]
    if argumentos[:1] == ["--listar"]:
        listar_vozes()
    elif argumentos[:1] == ["--listar-fish"]:
        print("Vozes da comunidade do Fish Audio em português. Algumas imitam pessoas reais: use só as originais")
        print("ou de quem autorizou.\n")
        for v in listar_vozes_fish():
            print(f"  {v['_id']}  {v.get('title', '')[:40]:<40} por {v.get('author', {}).get('nickname', '?'):<18} {', '.join(v.get('tags', [])[:4])}")
    else:
        while argumentos[:1] in (["--voz"], ["--motor"]) and len(argumentos) >= 2:
            os.environ["STARK_VOZ" if argumentos[0] == "--voz" else "STARK_MOTOR_VOZ"] = argumentos[1]
            argumentos = argumentos[2:]
        falar(" ".join(argumentos) or "Olá. Eu sou o Stark, às suas ordens.")
