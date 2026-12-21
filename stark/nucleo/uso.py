"""Quanto o Stark gastou da NVIDIA: tokens do dia e a "bateria" de pedidos por minuto.

O plano gratuito da NVIDIA não tem saldo de créditos para consultar: o limite é de pedidos
por minuto (40 por padrão). Então a bateria mostra quantos pedidos ainda cabem no minuto atual.
Se a NVIDIA mandar cabeçalhos de limite (x-ratelimit-*), eles têm prioridade sobre a conta local.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from datetime import date

from stark.nucleo.config import PASTA_STARK

ARQUIVO = PASTA_STARK / "uso.json"
_trava = threading.Lock()
_pedidos: deque[float] = deque()  # horários dos pedidos do último minuto
_cabecalhos: dict = {}  # último limite informado pela NVIDIA, se houver


def limite_por_minuto() -> int:
    try:
        return max(1, int(os.environ.get("STARK_LIMITE_RPM", "40")))
    except ValueError:
        return 40


def _ler() -> dict:
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = {}
    hoje = date.today().isoformat()
    if dados.get("dia") != hoje:  # zera todo dia; o total geral continua
        dados = {"dia": hoje, "entrada": 0, "saida": 0, "pedidos": 0, "total": dados.get("total", 0)}
    return dados


def registrar(resposta_json: dict, cabecalhos=None) -> None:
    """Chamado a cada resposta da NVIDIA."""
    uso = resposta_json.get("usage") or {}
    entrada, saida = int(uso.get("prompt_tokens") or 0), int(uso.get("completion_tokens") or 0)
    with _trava:
        _pedidos.append(time.time())
        if cabecalhos is not None:
            limites = {k.lower(): v for k, v in cabecalhos.items() if "ratelimit" in k.lower()}
            if limites:
                _cabecalhos.clear()
                _cabecalhos.update(limites, quando=time.time())
        dados = _ler()
        dados["entrada"] += entrada
        dados["saida"] += saida
        dados["pedidos"] += 1
        dados["total"] = dados.get("total", 0) + entrada + saida
        try:
            ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
            ARQUIVO.write_text(json.dumps(dados), encoding="utf-8")
        except OSError:
            pass


def _numero(valor) -> int | None:
    try:
        return int(float(valor))
    except (TypeError, ValueError):
        return None


def resumo() -> dict:
    agora = time.time()
    with _trava:
        while _pedidos and agora - _pedidos[0] > 60:
            _pedidos.popleft()
        no_minuto = len(_pedidos)
        dados = _ler()
        limite, restantes, fonte = limite_por_minuto(), None, "estimativa local"
        if _cabecalhos and agora - _cabecalhos.get("quando", 0) < 60:
            limite = _numero(_cabecalhos.get("x-ratelimit-limit-requests")) or limite
            restantes = _numero(_cabecalhos.get("x-ratelimit-remaining-requests"))
            if restantes is not None:
                fonte = "NVIDIA"
    if restantes is None:
        restantes = max(0, limite - no_minuto)
    return {
        "tokens_hoje": dados["entrada"] + dados["saida"],
        "tokens_entrada": dados["entrada"],
        "tokens_saida": dados["saida"],
        "pedidos_hoje": dados["pedidos"],
        "tokens_total": dados.get("total", 0),
        "pedidos_minuto": no_minuto,
        "limite_minuto": limite,
        "restantes_minuto": restantes,
        "bateria": round(100 * restantes / limite) if limite else 100,
        "fonte": fonte,
    }
