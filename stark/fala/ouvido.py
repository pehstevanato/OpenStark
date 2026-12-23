"""Ouvido do Stark: capta o microfone, separa as falas e transcreve em português.

Teste: `uv run python -m stark.fala.ouvido` lista os microfones e transcreve o que você falar.
"""

from __future__ import annotations

import os
import queue
import threading
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor

import numpy as np

from stark.fala import turbo, vocabulario
from stark.fala.detector import QUADRO, DetectorDeVoz
from stark.nucleo import versoes

TAXA = 16000  # amostras por segundo que o Whisper espera
QUADROS_ANTES = 16  # guarda ~0,5 s antes da fala, para não cortar o começo
QUADROS_PARA_COMECAR = 3  # ~0,1 s de voz seguida = começou a falar
QUADROS_PARA_INTERROMPER = 7  # ~0,2 s: por cima da fala do Stark, exige um pouco mais
QUADROS_DE_SILENCIO = 25  # ~0,8 s sem voz = terminou de falar
QUADROS_PARA_ADIANTAR = 12  # ~0,4 s sem voz: já vai transcrevendo, enquanto confirma se a pessoa terminou
VOZ_PARA_CORTAR = 60  # ~2 s de voz: trecho com contexto bastante para ser transcrito separado do resto
QUADROS_MAXIMOS = 880  # corta falas acima de ~28 s
QUADROS_MINIMOS = 5  # menos de ~0,16 s de voz é tosse, clique, etc.
VOZ_COMECA, VOZ_CONTINUA = 0.5, 0.35  # chance de ser voz para começar e para continuar


def escolher_microfone() -> int | str | None:
    """STARK_MICROFONE pode ser o número ou parte do nome do microfone."""
    valor = os.environ.get("STARK_MICROFONE", "").strip()
    if not valor:
        return None  # padrão do Windows
    return int(valor) if valor.isdigit() else valor


class Ouvido:
    def __init__(self) -> None:
        self.contexto = ""  # o que o Stark acabou de dizer: ajuda a reconhecer nomes da conversa
        self.assunto = ""  # as últimas trocas: dizem que nomes e termos podem aparecer
        vocabulario.carregar()
        self.detector = DetectorDeVoz()
        self.motor = self._abrir_motor()
        if os.environ.get("STARK_STT_MODELO", "turbo") == "turbo" and not turbo.pronto():
            threading.Thread(target=self._baixar_turbo, name="stark-modelo-turbo", daemon=True).start()
        self.limiar_minimo = float(os.environ.get("STARK_SENSIBILIDADE", "0.01"))
        self.fila: queue.Queue[np.ndarray] = queue.Queue()
        self.pausado = threading.Event()  # enquanto o Stark fala, para não se ouvir
        self.mudo = threading.Event()  # botão de mudo: ignora tudo até reativar
        self.fluxo = None
        self._ajudante = ThreadPoolExecutor(1, thread_name_prefix="stark-transcricao")
        self._adiantado: tuple[np.ndarray, list[Future]] | None = None

    def _abrir_motor(self):
        modelo = os.environ.get("STARK_STT_MODELO", "turbo")
        if modelo != "turbo":
            return MotorFasterWhisper(modelo)
        if turbo.pronto():
            try:
                return turbo.WhisperTurbo()
            except Exception as erro:
                print(f"[ouvido] o modelo turbo não abriu ({erro}); usando o small.")
                return MotorFasterWhisper("small")
        return MotorFasterWhisper("small")  # vai ouvindo com o small enquanto o turbo baixa

    def _baixar_turbo(self) -> None:
        print("[ouvido] baixando o modelo melhor (~560 MB, só desta vez); até lá uso o small.")
        try:
            turbo.baixar()
            self.motor = turbo.WhisperTurbo()
        except Exception as erro:
            print(f"[ouvido] não consegui preparar o modelo turbo ({erro}); tento de novo ao reabrir.")
            return
        print("[ouvido] modelo turbo pronto e em uso.")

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
        self, espera: float | None = None, cancelar: threading.Event | None = None, fator: float = 1.0, ao_comecar=None,
        ao_desistir=None,
    ) -> np.ndarray | None:
        """Espera alguém falar e devolve o áudio dessa fala.

        Com `espera`, desiste e devolve None se ninguém começar a falar a tempo.
        Com `cancelar`, desiste (None) quando o evento for ligado, a não ser que já tenha alguém no meio de uma fala.
        `fator` > 1 exige falar mais alto e por mais tempo (usado enquanto o próprio Stark fala).
        `ao_comecar` é chamado no instante em que detecta que alguém começou a falar, e `ao_desistir` se
        aquilo era curto demais para ser fala.
        """
        antes: deque[np.ndarray] = deque(maxlen=QUADROS_ANTES)
        volume_minimo = self.limiar_minimo * 0.3 * fator  # quem decide é o detector; o volume só corta voz muito distante
        para_comecar = QUADROS_PARA_INTERROMPER if fator > 1 else QUADROS_PARA_COMECAR
        limite_espera = None if espera is None else int(espera * TAXA / QUADRO)
        falando = False
        com_voz = silencio = esperados = 0
        partes: list[Future] = []  # trechos da fala que já foram para a transcrição
        corte = voz_do_trecho = 0  # onde começa o trecho que ainda não foi, e quanta voz ele tem
        adiantada: Future | None = None  # transcrição começada na pausa atual
        quadros: list[np.ndarray] = []
        self.detector.zerar()

        while True:
            if not falando and cancelar is not None and cancelar.is_set():
                return None
            try:
                pedaco = self.fila.get(timeout=0.2)
            except queue.Empty:
                if falando and (self.mudo.is_set() or self.pausado.is_set()):  # o microfone fechou no meio da fala
                    if ao_desistir:
                        ao_desistir()
                    falando, com_voz, quadros = False, 0, []
                esperados += int(0.2 * TAXA / QUADRO)  # sem áudio chegando, o tempo passa do mesmo jeito
                if limite_espera is not None and not falando and esperados >= limite_espera:
                    return None
                continue
            chance = self.detector(pedaco)

            if not falando:
                antes.append(pedaco)
                volume = float(np.sqrt(np.mean(pedaco**2)))
                com_voz = com_voz + 1 if chance >= VOZ_COMECA and volume >= volume_minimo else 0
                if com_voz >= para_comecar:
                    falando, silencio, quadros = True, 0, list(antes)
                    partes, corte, voz_do_trecho, adiantada = [], 0, com_voz, None
                    if ao_comecar:
                        ao_comecar()
                    continue
                esperados += 1
                if limite_espera is not None and esperados >= limite_espera and not com_voz:
                    return None
            else:
                quadros.append(pedaco)
                if chance >= VOZ_CONTINUA:
                    if adiantada:  # era só uma pausa
                        if voz_do_trecho >= VOZ_PARA_CORTAR:
                            partes.append(adiantada)
                            corte, voz_do_trecho = len(quadros) - 1, 0
                        else:  # trecho curto demais: transcreve de novo, junto com o que vem agora
                            adiantada.cancel()
                        adiantada = None
                    com_voz, silencio, voz_do_trecho = com_voz + 1, 0, voz_do_trecho + 1
                else:
                    silencio += 1
                    if silencio == QUADROS_PARA_ADIANTAR and voz_do_trecho >= QUADROS_MINIMOS:
                        adiantada = self._adiantar(np.concatenate(quadros[corte:]), list(partes))
                if silencio >= QUADROS_DE_SILENCIO or len(quadros) >= QUADROS_MAXIMOS:
                    if com_voz >= QUADROS_MINIMOS:
                        audio = np.concatenate(quadros)
                        if not adiantada and voz_do_trecho >= QUADROS_MINIMOS:
                            adiantada = self._adiantar(np.concatenate(quadros[corte:]), list(partes))
                        self._adiantado = audio, partes + ([adiantada] if adiantada else [])
                        return audio
                    if ao_desistir:
                        ao_desistir()
                    falando, com_voz, quadros = False, 0, []

    def _adiantar(self, audio: np.ndarray, anteriores: list[Future]) -> Future:
        """Transcreve em segundo plano um trecho da fala que ainda está acontecendo."""
        return self._ajudante.submit(lambda: self._reconhecer(audio, " ".join(a.result() for a in anteriores)))

    def transcrever(self, audio: np.ndarray, antes: str = "") -> str:
        """Texto da fala que `proxima_fala` devolveu. `antes` é o começo da frase, se ela veio em duas partes."""
        inicio = time.time()
        adiantado, self._adiantado = self._adiantado, None
        if adiantado and adiantado[0] is audio:
            texto = " ".join(filter(None, (parte.result() for parte in adiantado[1])))
        else:
            texto = self._reconhecer(audio, antes)
        print(f"[tempo] transcrição: {time.time() - inicio:.1f} s")
        return texto

    def _reconhecer(self, audio: np.ndarray, antes: str) -> str:
        nome = versoes.nome()
        # O Whisper copia a grafia do que "veio antes": o nome, uns programas e como se escreve algo soletrado.
        dica = f"Hey {nome}, abre o Spotify, o Discord e o League of Legends. {nome}, soletrando: B, R, U, N, A. {self.contexto}"
        assunto = f"{self.assunto} {antes}"
        return self.motor.transcrever(audio, f"{dica} {antes}".strip(), lambda texto: vocabulario.trocas(texto, assunto))


class MotorFasterWhisper:
    """Os modelos menores (small, base...), pelo faster-whisper."""

    def __init__(self, modelo: str) -> None:
        from faster_whisper import WhisperModel

        self.stt = WhisperModel(modelo, device="cpu", compute_type="int8")

    def transcrever(self, audio: np.ndarray, _dica: str = "", _trocas=None) -> str:
        trechos, _ = self.stt.transcribe(
            audio,
            language="pt",
            beam_size=1,
            vad_filter=True,
            hotwords=f"Hey {versoes.nome()}",  # ajuda o Whisper a escrever "Stark" e não "estar"
            without_timestamps=True,
        )
        return " ".join(t.text for t in trechos).strip()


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
