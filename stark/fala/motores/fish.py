"""Motor Fish Audio (online, opcional): API do modelo GRATUITO s3-pro-free. Nunca usa modelo pago sozinho.
A chave (FISH_API_KEY) fica só no backend, no ~/.stark/chaves.env."""

from __future__ import annotations

import io
import os
import re
import wave

import numpy as np

FISH_URL = "https://api.fish.audio"
MODELO_FISH_PADRAO = "s3-pro-free"
# Modelos gratuitos. Qualquer outro (inclusive o s3-pro, que a API usa quando o cabeçalho vem errado) cobra.
MODELOS_FISH_GRATIS = ("s3-pro-free", "s2.1-pro-free")
TAXA_FISH = 24000


def voz_fish_atual() -> str:
    """reference_id da voz no Fish Audio (a última parte do endereço fish.audio/m/<id>). Vazio = voz padrão deles."""
    return os.environ.get("STARK_VOZ_FISH", "").strip()


def estilo_fish() -> str:
    """Direção de fala, em texto livre (ex.: "confiante, debochado, ritmo rápido"). Vai entre colchetes antes de cada frase."""
    return re.sub(r"[\[\]<>|]", " ", os.environ.get("STARK_FISH_ESTILO", "")).strip()[:80]


def modelo_fish() -> str:
    """Só devolve modelo gratuito, a menos que você tenha liberado o pago de propósito (STARK_FISH_PAGO=1)."""
    modelo = os.environ.get("STARK_FISH_MODELO", MODELO_FISH_PADRAO).strip()
    if modelo not in MODELOS_FISH_GRATIS and os.environ.get("STARK_FISH_PAGO", "0") != "1":
        raise RuntimeError(
            f"o modelo {modelo!r} do Fish Audio é pago; o Stark só usa {', '.join(MODELOS_FISH_GRATIS)} "
            "(para liberar o pago de propósito: STARK_FISH_PAGO=1)."
        )
    return modelo


_fish_http: dict[str, object] = {}
_fish_parado = ""  # motivo, quando a conta recusou (chave inválida, sem saldo): não insiste até reiniciar


def _cliente_fish():
    if "cliente" not in _fish_http:
        import httpx

        _fish_http["cliente"] = httpx.Client(base_url=FISH_URL, timeout=30)
    return _fish_http["cliente"]


def _chave_fish() -> str:
    chave = os.environ.get("FISH_API_KEY", "").strip()
    if not chave:
        raise RuntimeError("falta FISH_API_KEY no ~/.stark/chaves.env (crie a chave em fish.audio/app/developers)")
    return chave


def sintetizar_fish(frase: str) -> tuple[np.ndarray, int]:
    """Uma frase pela API do Fish Audio, sempre com o modelo gratuito. A chave fica só no backend."""
    global _fish_parado
    chave = _chave_fish()
    modelo = modelo_fish()  # recusa modelo pago antes de qualquer chamada
    if _fish_parado:
        raise RuntimeError(_fish_parado)
    estilo = estilo_fish()
    texto = f"[{estilo}] {frase}" if estilo else frase
    corpo: dict = {"text": texto, "format": "wav", "sample_rate": TAXA_FISH, "language": "pt-BR", "latency": "balanced"}
    for campo, variavel in (("temperature", "STARK_FISH_TEMPERATURA"), ("top_p", "STARK_FISH_TOP_P")):
        if os.environ.get(variavel, "").strip():  # menor = mais estável; maior = mais variado e expressivo
            corpo[campo] = min(1.0, max(0.0, float(os.environ[variavel])))
    if voz_fish_atual():
        corpo["reference_id"] = voz_fish_atual()
    velocidade = float(os.environ.get("STARK_FISH_VELOCIDADE", "1.0"))
    if velocidade != 1.0:
        corpo["prosody"] = {"speed": min(2.0, max(0.5, velocidade))}
    resposta = _cliente_fish().post("/v1/tts", json=corpo, headers={"Authorization": f"Bearer {chave}", "model": modelo})
    if resposta.status_code in (401, 402, 403):
        motivo = {401: "chave inválida", 402: "sem saldo ou modelo pago", 403: "acesso negado"}[resposta.status_code]
        _fish_parado = f"o Fish Audio recusou ({motivo}); reinicie o Stark depois de resolver na conta"
        raise RuntimeError(_fish_parado)
    resposta.raise_for_status()  # 429 e 503 (limite de uso justo, servidor cheio): esta frase cai no Piper
    try:
        with wave.open(io.BytesIO(resposta.content)) as arquivo:
            if arquivo.getsampwidth() != 2:
                raise RuntimeError("áudio do Fish em formato inesperado")
            pcm = np.frombuffer(arquivo.readframes(arquivo.getnframes()), dtype=np.int16)
            if arquivo.getnchannels() > 1:
                pcm = pcm.reshape(-1, arquivo.getnchannels()).mean(axis=1).astype(np.int16)
            taxa = arquivo.getframerate()
    except wave.Error as erro:
        raise RuntimeError(f"o Fish não devolveu um WAV válido: {erro}") from erro
    if pcm.size == 0:
        raise RuntimeError("o Fish não devolveu áudio")
    return pcm.astype(np.float32) / 32768, taxa


def listar_vozes_fish(idioma: str = "pt", quantidade: int = 20) -> list[dict]:
    """Vozes públicas do Fish Audio no idioma, das mais bem avaliadas. Não gasta saldo."""
    resposta = _cliente_fish().get(
        "/model",
        params={"language": idioma, "page_size": min(100, max(1, quantidade)), "sort_by": "score"},
        headers={"Authorization": f"Bearer {_chave_fish()}"},
    )
    resposta.raise_for_status()
    return resposta.json().get("items", [])
