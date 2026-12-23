"""Ouvido do Stark: capta o microfone, separa as falas e transcreve em português.

Teste: `uv run python -m stark.fala.ouvido` lista os microfones e transcreve o que você falar.
"""

from __future__ import annotations

import os
import queue
import threading
from collections import deque

import numpy as np

TAXA = 16000  # amostras por segundo que o Whisper espera
QUADRO = 480  # 30 ms por pedaço de áudio
QUADROS_PARA_COMECAR = 3  # ~90 ms acima do ruído = começou a falar
QUADROS_DE_SILENCIO = 27  # ~0,8 s em silêncio = terminou de falar
QUADROS_MAXIMOS = 500  # corta falas acima de ~15 s
FALA_MINIMA = 0.4  # segundos; menos que isso é tosse, clique, etc.


def escolher_microfone() -> int | str | None:
    """STARK_MICROFONE pode ser o número ou parte do nome do microfone."""
    valor = os.environ.get("STARK_MICROFONE", "").strip()
    if not valor:
        return None  # padrão do Windows
    return int(valor) if valor.isdigit() else valor


class Ouvido:
    def __init__(self) -> None:
        from faster_whisper import WhisperModel

        self.stt = WhisperModel(
            os.environ.get("STARK_STT_MODELO", "small"), device="cpu", compute_type="int8"  # small entende bem mais que base
        )
        self.limiar_minimo = float(os.environ.get("STARK_SENSIBILIDADE", "0.01"))
        self.fila: queue.Queue[np.ndarray] = queue.Queue()
        self.pausado = threading.Event()  # enquanto o Stark fala, para não se ouvir
        self.mudo = threading.Event()  # botão de mudo: ignora tudo até reativar
        self.fluxo = None

    def _receber_audio(self, dados, _quadros, _tempo, _status) -> None:
        if not self.pausado.is_set() and not self.mudo.is_set():
            self.fila.put(dados[:, 0].copy())

    def iniciar(self) -> None:
        import sounddevice as sd

        self.fluxo = sd.InputStream(
            samplerate=TAXA,
            channels=1,
            dtype="float32",
            blocksize=QUADRO,
            device=escolher_microfone(),
            callback=self._receber_audio,
        )
        self.fluxo.start()

    def limpar(self) -> None:
        """Descarta o áudio acumulado (ex.: a própria voz do Stark)."""
        while not self.fila.empty():
            self.fila.get_nowait()

    def proxima_fala(
        self, espera: float | None = None, cancelar: threading.Event | None = None, fator: float = 1.0, ao_comecar=None
    ) -> np.ndarray | None:
        """Espera alguém falar e devolve o áudio dessa fala.

        Detecta fala pela energia do som comparada ao ruído do ambiente.
        Com `espera`, desiste e devolve None se ninguém começar a falar a tempo.
        Com `cancelar`, desiste (None) quando o evento for ligado.
        `fator` > 1 exige falar mais alto (usado enquanto o próprio Stark fala, por causa do eco).
        `ao_comecar` é chamado (sem argumentos) no instante em que detecta que alguém começou a falar.
        """
        antes = deque(maxlen=10)  # guarda ~0,3 s antes da fala, para não cortar o começo
        ruido = 0.005
        falando = False
        ativos = silencio = 0
        quadros: list[np.ndarray] = []
        limite_espera = None if espera is None else int(espera * TAXA / QUADRO)
        esperados = 0

        while True:
            try:
                pedaco = self.fila.get(timeout=0.2)
            except queue.Empty:
                if cancelar is not None and cancelar.is_set():
                    return None
                continue
            if cancelar is not None and cancelar.is_set():
                return None
            volume = float(np.sqrt(np.mean(pedaco**2)))
            limiar = max(self.limiar_minimo, ruido * 3) * fator

            if not falando:
                antes.append(pedaco)
                if volume > limiar:
                    ativos += 1
                else:
                    ativos = 0
                    ruido = 0.95 * ruido + 0.05 * volume  # aprende o ruído do ambiente
                if ativos >= QUADROS_PARA_COMECAR:
                    falando = True
                    quadros = list(antes)
                    if ao_comecar:
                        ao_comecar()
                    continue
                esperados += 1
                if limite_espera is not None and esperados >= limite_espera:
                    return None
            else:
                quadros.append(pedaco)
                silencio = silencio + 1 if volume < limiar else 0
                if silencio >= QUADROS_DE_SILENCIO or len(quadros) >= QUADROS_MAXIMOS:
                    audio = np.concatenate(quadros)
                    if len(audio) / TAXA < FALA_MINIMA:
                        falando, ativos, silencio, quadros = False, 0, 0, []
                        continue
                    return audio

    def transcrever(self, audio: np.ndarray) -> str:
        import time

        from stark.nucleo import versoes

        inicio = time.time()
        trechos, _ = self.stt.transcribe(
            audio,
            language="pt",
            beam_size=1,
            vad_filter=True,
            hotwords=f"Hey {versoes.nome()}",  # ajuda o Whisper a escrever "Stark" e não "estar"
            without_timestamps=True,
        )
        texto = " ".join(t.text for t in trechos).strip()
        print(f"[tempo] transcrição: {time.time() - inicio:.1f} s")
        return texto


def testar_ouvido() -> None:
    import sounddevice as sd

    print("Microfones:")
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0:
            print(f"  {i}: {d['name']}")
    print("\nCarregando o Whisper (na primeira vez baixa o modelo)...")
    ouvido = Ouvido()
    ouvido.iniciar()
    print("Fale algo (Ctrl+C para sair).")
    try:
        while True:
            audio = ouvido.proxima_fala()
            print(f"  Ouvi: {ouvido.transcrever(audio)!r}")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    testar_ouvido()
