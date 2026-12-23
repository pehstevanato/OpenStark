"""Diz se um pedacinho de áudio tem voz humana (Silero VAD, o mesmo arquivo que já vem no faster-whisper).

Antes o Stark decidia só pelo volume: teclado e ventilador pareciam fala, e fala baixa passava batida.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

QUADRO = 512  # amostras por análise (32 ms): o tamanho que o Silero espera
CONTEXTO = 64


class DetectorDeVoz:
    def __init__(self) -> None:
        import faster_whisper
        import onnxruntime

        opcoes = onnxruntime.SessionOptions()
        opcoes.intra_op_num_threads = opcoes.inter_op_num_threads = 1
        opcoes.log_severity_level = 4
        arquivo = next((Path(faster_whisper.__file__).parent / "assets").glob("silero_vad*.onnx"))
        self.sessao = onnxruntime.InferenceSession(str(arquivo), opcoes, providers=["CPUExecutionProvider"])
        self.zerar()

    def zerar(self) -> None:
        self.h = np.zeros((1, 1, 128), np.float32)
        self.c = np.zeros((1, 1, 128), np.float32)
        self.contexto = np.zeros(CONTEXTO, np.float32)

    def __call__(self, quadro: np.ndarray) -> float:
        """Chance (0 a 1) de ter voz neste quadro."""
        entrada = np.concatenate([self.contexto, quadro])[None].astype(np.float32)
        self.contexto = quadro[-CONTEXTO:]
        chance, self.h, self.c = self.sessao.run(None, {"input": entrada, "h": self.h, "c": self.c})
        return float(np.ravel(chance)[0])
