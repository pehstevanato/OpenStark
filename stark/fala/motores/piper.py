"""Motor Piper: voz local, roda no próprio PC sem internet. Na primeira vez baixa a voz (~60 MB) para ~/.stark/vozes."""

from __future__ import annotations

import os
import threading

import numpy as np

from stark.nucleo.config import PASTA_STARK

VOZES_PIPER = ("pt_BR-faber-medium", "pt_BR-cadu-medium", "pt_BR-jeff-medium", "pt_BR-edresson-low")
VOZ_PIPER_PADRAO = "pt_BR-faber-medium"
PASTA_VOZES = PASTA_STARK / "vozes"


def voz_piper_atual() -> str:
    nome = os.environ.get("STARK_VOZ_PIPER", VOZ_PIPER_PADRAO)
    return nome if nome in VOZES_PIPER else VOZ_PIPER_PADRAO


_piper: dict[str, object] = {}
_trava_piper = threading.Lock()


def carregar_piper(nome: str | None = None):
    """Carrega (e na primeira vez baixa) uma voz do Piper. Fica guardada na memória depois."""
    nome = nome or voz_piper_atual()
    with _trava_piper:
        if nome not in _piper:
            from piper_tts import PiperVoice

            modelo = PASTA_VOZES / f"{nome}.onnx"
            if not modelo.exists():
                from piper_tts.download_voices import download_voice

                print(f"[voz] baixando a voz local {nome} (só na primeira vez)...")
                PASTA_VOZES.mkdir(parents=True, exist_ok=True)
                download_voice(nome, PASTA_VOZES)
            _piper[nome] = PiperVoice.load(modelo)
        return _piper[nome]


def sintetizar_piper(frase: str) -> tuple[np.ndarray, int]:
    from piper_tts import SynthesisConfig

    voz = carregar_piper()
    ritmo = float(os.environ.get("STARK_PIPER_RITMO", "0.92"))  # < 1 fala mais rápido: mais seguro
    pedacos = list(voz.synthesize(frase, SynthesisConfig(length_scale=ritmo)))
    if not pedacos:
        raise RuntimeError("o Piper não devolveu áudio")
    return np.concatenate([p.audio_float_array for p in pedacos]).astype(np.float32), pedacos[0].sample_rate
