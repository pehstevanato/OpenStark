"""Memória do Stark: o que ele sabe sobre você, guardado em ~/.stark/memoria.json."""

from __future__ import annotations

import json
import threading
from datetime import datetime

from stark.nucleo.config import PASTA_STARK
from stark.ferramentas.base import ferramenta

ARQUIVO_MEMORIA = PASTA_STARK / "memoria.json"
LIMITE_NO_PROMPT = 40  # quantas lembranças vão junto em cada conversa
_trava = threading.Lock()


def carregar() -> list[dict]:
    try:
        return json.loads(ARQUIVO_MEMORIA.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def salvar(itens: list[dict]) -> None:
    PASTA_STARK.mkdir(exist_ok=True)
    ARQUIVO_MEMORIA.write_text(json.dumps(itens, ensure_ascii=False, indent=2), encoding="utf-8")


def resumo_da_memoria() -> str:
    """Trecho que entra no prompt do cérebro com o que ele sabe sobre o usuário."""
    itens = carregar()[-LIMITE_NO_PROMPT:]
    if not itens:
        return ""
    return " O que você sabe sobre o usuário (use quando ajudar, sem ficar citando): " + "; ".join(i["texto"] for i in itens) + "."


@ferramenta(
    "Guarda uma informação duradoura sobre o usuário para lembrar em conversas futuras "
    "(nome, gostos, rotina, pessoas próximas, preferências). Use também quando ele pedir 'lembra que...'.",
    texto=("string", "A informação, curta e em terceira pessoa, ex.: 'torce para o Corinthians'", True),
)
def lembrar_sobre_mim(texto: str) -> str:
    texto = " ".join(texto.split())[:200]
    with _trava:
        itens = carregar()
        if any(i["texto"].lower() == texto.lower() for i in itens):
            return "Isso eu já sabia."
        novo_id = max((i["id"] for i in itens), default=0) + 1
        itens.append({"id": novo_id, "texto": texto, "quando": datetime.now().isoformat(timespec="minutes")})
        salvar(itens)
    return f"Guardado na memória (item {novo_id})."


@ferramenta("Lista tudo o que você guardou sobre o usuário, com o número de cada item.")
def listar_memoria() -> str:
    itens = carregar()
    if not itens:
        return "A memória está vazia."
    return "\n".join(f"{i['id']}: {i['texto']}" for i in itens)


@ferramenta(
    "Apaga um item da memória pelo número. Use listar_memoria antes se não souber o número.",
    id_item=("integer", "Número do item", True),
)
def esquecer(id_item: int) -> str:
    with _trava:
        itens = carregar()
        restantes = [i for i in itens if i["id"] != int(id_item)]
        if len(restantes) == len(itens):
            return f"Não existe o item {id_item}."
        salvar(restantes)
    return f"Item {id_item} esquecido."
