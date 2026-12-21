"""Motor XTTS-v2 (opcional, local): modelo de ~2 GB, uso NÃO comercial (licença CPML). Em CPU é pesado."""

from __future__ import annotations

import os
import threading

import numpy as np

from stark.nucleo.config import PASTA_STARK

PASTA_REFERENCIAS = PASTA_STARK / "referencias"  # gravações de voz autorizadas para o XTTS imitar
VOZ_XTTS_PADRAO = "Damien Black"  # uma das vozes que já vêm no modelo (ninguém é imitado)
TAXA_XTTS = 24000


def voz_xtts_atual() -> str:
    """Nome de uma voz do modelo ("Damien Black") ou "ref:arquivo.wav" (gravação em ~/.stark/referencias)."""
    return os.environ.get("STARK_VOZ_XTTS", VOZ_XTTS_PADRAO).strip() or VOZ_XTTS_PADRAO


def xtts_licenca_aceita() -> bool:
    """O XTTS-v2 tem licença própria (CPML, uso não comercial). O Stark só baixa o modelo depois que você aceitar."""
    return os.environ.get("STARK_XTTS_LICENCA", "0") == "1"


_xtts: dict[str, object] = {}
_trava_xtts = threading.Lock()


def carregar_xtts():
    """Carrega o XTTS-v2 (na primeira vez baixa ~2 GB). Só depois de aceitar a licença; roda em CPU por padrão."""
    if not xtts_licenca_aceita():
        raise RuntimeError(
            "o XTTS-v2 tem licença própria (Coqui Public Model License, só uso não comercial). "
            "Leia em https://coqui.ai/cpml e, se concordar, ative 'Aceito a licença do XTTS' nas "
            "configurações (ou STARK_XTTS_LICENCA=1 no chaves.env)."
        )
    with _trava_xtts:
        if "modelo" not in _xtts:
            try:
                import torch
                from TTS.api import TTS
            except Exception as erro:  # ImportError, mas também DLL do PyTorch, versão errada etc.
                raise RuntimeError(
                    f"o XTTS não carregou ({type(erro).__name__}: {erro}). Se ainda não instalou: uv sync --extra xtts; "
                    "e rode com  uv run --extra xtts ..."
                ) from erro

            os.environ["COQUI_TOS_AGREED"] = "1"  # a pergunta de licença do Coqui; você já aceitou acima
            dispositivo = os.environ.get("STARK_XTTS_DISPOSITIVO", "cpu")
            if dispositivo == "cpu":
                torch.set_num_threads(max(2, (os.cpu_count() or 4) // 2))
            print("[voz] carregando o XTTS (na primeira vez baixa ~2 GB)...")
            _xtts["modelo"] = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(dispositivo)
        return _xtts["modelo"]


def _referencia_xtts(nome: str):
    """Caminho da gravação de referência, sem deixar o nome sair da pasta de referências."""
    arquivo = (PASTA_REFERENCIAS / nome).resolve()
    if arquivo.parent != PASTA_REFERENCIAS.resolve() or not arquivo.is_file():
        raise RuntimeError(f"gravação de referência não encontrada: {PASTA_REFERENCIAS / nome}")
    return arquivo


def sintetizar_xtts(frase: str) -> tuple[np.ndarray, int]:
    modelo = carregar_xtts()
    voz = voz_xtts_atual()
    opcoes = {"text": frase, "language": "pt", "split_sentences": False}
    if voz.startswith("ref:"):
        opcoes["speaker_wav"] = str(_referencia_xtts(voz[4:]))
    else:
        opcoes["speaker"] = voz
    velocidade = float(os.environ.get("STARK_XTTS_VELOCIDADE", "1.0"))
    if velocidade != 1.0:
        opcoes["speed"] = velocidade
    audio = np.asarray(modelo.tts(**opcoes), dtype=np.float32)
    if audio.size == 0:
        raise RuntimeError("o XTTS não devolveu áudio")
    return audio, TAXA_XTTS
