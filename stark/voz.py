"""Voz do Stark: transforma texto em fala com as vozes neurais da Microsoft (edge-tts).

Teste:
  uv run python -m stark.voz "Olá, eu sou o Stark."
  uv run python -m stark.voz --listar        (vozes que falam português)
  uv run python -m stark.voz --voz pt-BR-AntonioNeural "Teste"
"""

from __future__ import annotations

import asyncio
import os
import sys

import numpy as np

VOZ_PADRAO = "pt-BR-AntonioNeural"
TAXA_VOZ = 24000


def voz_atual() -> str:
    return os.environ.get("STARK_VOZ", VOZ_PADRAO)


def sintetizar(texto: str, voz: str | None = None) -> np.ndarray:
    """Gera o áudio da fala (MP3 da Microsoft, decodificado para números)."""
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
    som = miniaudio.decode(
        mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=TAXA_VOZ
    )
    return np.array(som.samples, dtype=np.int16)


def falar(texto: str, voz: str | None = None) -> None:
    import sounddevice as sd

    if not texto.strip():
        return
    sd.play(sintetizar(texto, voz), TAXA_VOZ)
    sd.wait()


def listar_vozes() -> None:
    import edge_tts

    vozes = asyncio.run(edge_tts.list_voices())
    for v in vozes:
        if v["Locale"].startswith("pt") or "Multilingual" in v["ShortName"]:
            print(f"  {v['ShortName']:<40} {v['Gender']}")


if __name__ == "__main__":
    argumentos = sys.argv[1:]
    if argumentos[:1] == ["--listar"]:
        listar_vozes()
    else:
        voz = None
        if argumentos[:1] == ["--voz"] and len(argumentos) >= 2:
            voz, argumentos = argumentos[1], argumentos[2:]
        falar(" ".join(argumentos) or "Olá. Eu sou o Stark, às suas ordens.", voz)
