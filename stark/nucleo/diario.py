"""Diário das conversas: tudo o que foi dito fica em ~/.stark/conversas.jsonl (só no PC).

É o que deixa o Stark continuar o papo depois de fechar e abrir. Cada linha é uma pergunta com a resposta, o
chat em que aconteceu e a versão que respondeu. Em ~/.stark/chats.json ficam só o chat aberto e os nomes que o usuário escolheu.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime

from stark.nucleo import versoes
from stark.nucleo.arquivos import gravar_inteiro
from stark.nucleo.config import PASTA_STARK

ARQUIVO_DIARIO = PASTA_STARK / "conversas.jsonl"
ARQUIVO_CHATS = PASTA_STARK / "chats.json"
PRIMEIRO_CHAT = "inicio"  # conversas guardadas antes de existirem chats separados
LIMITE_TROCAS = 3000  # ao abrir, o que passar disso (o mais antigo) sai do arquivo
LETRAS_NO_TITULO = 60
_trava = threading.RLock()


# --- conversas ------------------------------------------------------------------


def ler(chat: str | None = None) -> list[dict]:
    """As conversas guardadas, da mais antiga para a mais nova (todas ou só as de um chat)."""
    with _trava:
        try:
            linhas = ARQUIVO_DIARIO.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return []
    trocas = []
    for linha in linhas:
        try:
            troca = json.loads(linha)
            datetime.fromisoformat(troca["quando"])
            if not (isinstance(troca["voce"], str) and isinstance(troca["stark"], str)):
                continue
        except (ValueError, KeyError, TypeError):
            continue  # linha cortada (o PC desligou no meio): pula só ela
        troca.setdefault("chat", PRIMEIRO_CHAT)
        if chat is None or troca["chat"] == chat:
            trocas.append(troca)
    return trocas


def _regravar(trocas: list[dict]) -> None:
    gravar_inteiro(ARQUIVO_DIARIO, "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in trocas))


def anotar(chat: str, voce: str, stark: str, ferramentas: list[dict]) -> None:
    troca = {"quando": datetime.now().isoformat(timespec="seconds"), "chat": chat, "voce": voce, "stark": stark,
             "ferramentas": ferramentas, "versao": versoes.atual()}
    try:
        with _trava:
            PASTA_STARK.mkdir(exist_ok=True)
            with ARQUIVO_DIARIO.open("a", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps(troca, ensure_ascii=False) + "\n")
    except OSError as erro:  # disco cheio etc.: a conversa continua, só não fica guardada
        print(f"[diário] não consegui guardar a conversa: {erro}")


def aparar() -> None:
    with _trava:
        trocas = ler()
        if len(trocas) > LIMITE_TROCAS:
            _regravar(trocas[-LIMITE_TROCAS:])


# --- chats ------------------------------------------------------------------------


def novo_id() -> str:
    return uuid.uuid4().hex[:12]


def _ler_chats() -> dict:
    try:
        dados = json.loads(ARQUIVO_CHATS.read_text(encoding="utf-8"))
        return {"atual": str(dados["atual"]), "titulos": dict(dados["titulos"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"atual": "", "titulos": {}}


def _gravar_chats(dados: dict) -> None:
    gravar_inteiro(ARQUIVO_CHATS, json.dumps(dados, ensure_ascii=False, indent=2))


def _encurtar(texto: str) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= LETRAS_NO_TITULO else texto[:LETRAS_NO_TITULO - 1].rstrip() + "…"


def listar_chats() -> list[dict]:
    """Os chats, do usado por último para o mais parado. Sem nome escolhido, vale a primeira mensagem."""
    titulos = _ler_chats()["titulos"]
    chats: dict[str, dict] = {}
    for t in ler():
        chat = chats.setdefault(t["chat"], {"id": t["chat"], "titulo": titulos.get(t["chat"]) or _encurtar(t["voce"]) or "Sem nome"})
        chat["quando"] = t["quando"]
    return sorted(chats.values(), key=lambda c: c["quando"], reverse=True)


def chat_ao_abrir() -> str:
    """O chat que estava aberto da última vez; se ele não existe mais, o usado por último."""
    chats = [c["id"] for c in listar_chats()]
    atual = _ler_chats()["atual"]
    return atual if atual in chats else (chats[0] if chats else novo_id())


def marcar_aberto(chat: str) -> None:
    with _trava:
        dados = _ler_chats()
        if dados["atual"] != chat:
            _gravar_chats(dados | {"atual": chat})


def nomear(chat: str, titulo: str) -> None:
    with _trava:
        dados = _ler_chats()
        dados["titulos"][chat] = _encurtar(re.sub(r"[<>]", "", titulo))
        _gravar_chats(dados)


def apagar(chat: str) -> None:
    with _trava:
        if ARQUIVO_DIARIO.exists():
            _regravar([t for t in ler() if t["chat"] != chat])
        dados = _ler_chats()
        if dados["titulos"].pop(chat, None) is not None:
            _gravar_chats(dados)
