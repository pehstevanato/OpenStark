"""Motor Edge: vozes neurais da Microsoft pelo edge-tts. Mais naturais; precisam de internet."""

from __future__ import annotations

import asyncio
import os

import numpy as np

VOZ_PADRAO = "pt-BR-AntonioNeural"
TAXA_VOZ = 24000  # taxa do áudio do Edge


def voz_atual() -> str:
    return os.environ.get("STARK_VOZ", VOZ_PADRAO)


def sintetizar(texto: str, voz: str | None = None) -> np.ndarray:
    """Edge: gera o áudio (MP3 da Microsoft, decodificado para números de 16 bits a 24 kHz)."""
    import edge_tts
    import miniaudio

    async def baixar() -> bytes:
        comunicacao = edge_tts.Communicate(
            texto,
            voz or voz_atual(),
            rate=os.environ.get("STARK_VELOCIDADE", "+8%"),  # um pouco mais rápido: soa mais seguro
            pitch=os.environ.get("STARK_TOM", "-3Hz"),        # um pouco mais grave
        )
        partes = [c["data"] async for c in comunicacao.stream() if c["type"] == "audio"]
        return b"".join(partes)

    mp3 = asyncio.run(baixar())
    if not mp3:
        raise RuntimeError("o Edge não devolveu áudio")
    som = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=TAXA_VOZ)
    return np.array(som.samples, dtype=np.int16)


def sintetizar_edge(frase: str) -> tuple[np.ndarray, int]:
    return sintetizar(frase).astype(np.float32) / 32768, TAXA_VOZ


def listar_vozes() -> None:
    import edge_tts

    vozes = asyncio.run(edge_tts.list_voices())
    for v in vozes:
        if v["Locale"].startswith("pt") or "Multilingual" in v["ShortName"]:
            print(f"  {v['ShortName']:<40} {v['Gender']}")
