"""Resumo do dia: clima, agenda, lembretes e e-mails, numa ferramenta só.

Ao abrir de manhã (5h às 12h), o Stark faz o resumo sozinho, uma vez por dia (STARK_RESUMO_MANHA=0 desliga).
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta

from stark.nucleo.config import PASTA_STARK
from stark.ferramentas.base import ferramenta

ARQUIVO_ULTIMO = PASTA_STARK / "ultimo_resumo.json"


def _tentar(funcao, *args) -> str:
    try:
        return funcao(*args)
    except Exception as erro:  # um pedaço que falha não derruba o resumo inteiro
        return f"(indisponível: {erro})"


@ferramenta("Resumo do dia do usuário: clima e chuva por hora, compromissos de hoje, lembretes de hoje e e-mails não lidos. "
            "Use para 'bom dia', 'resumo do dia', 'como está meu dia'.")
def resumo_do_dia() -> str:
    from stark.ferramentas import agenda
    from stark.ferramentas import gmail
    from stark.ferramentas.base import ver_clima
    from stark.ferramentas.lembretes import obter_agenda

    partes = [f"CLIMA\n{_tentar(ver_clima)}"]
    if os.environ.get("GOOGLE_CALENDAR_ICS"):
        partes.append(f"AGENDA DE HOJE\n{_tentar(agenda.ver_agenda, 1)}")
    fim_do_dia = datetime.combine(date.today() + timedelta(days=1), datetime.min.time())
    lembretes = [i for i in obter_agenda().listar() if datetime.fromisoformat(i["quando"]) < fim_do_dia]
    partes.append("LEMBRETES DE HOJE\n" + ("\n".join(f"{i['quando'][11:16]} {i['texto']}" for i in lembretes) or "nenhum"))
    if os.environ.get("GMAIL_ADDRESS"):
        partes.append(f"E-MAILS NÃO LIDOS\n{_tentar(gmail.ver_emails, 5, True, '')}")
    return "\n\n".join(partes)


def deve_fazer_resumo_da_manha(agora: datetime | None = None) -> bool:
    agora = agora or datetime.now()
    if os.environ.get("STARK_RESUMO_MANHA", "1") == "0" or not 5 <= agora.hour < 12:
        return False
    try:
        ultimo = json.loads(ARQUIVO_ULTIMO.read_text(encoding="utf-8")).get("dia")
    except (OSError, json.JSONDecodeError):
        ultimo = None
    return ultimo != agora.date().isoformat()


def marcar_resumo_feito() -> None:
    PASTA_STARK.mkdir(exist_ok=True)
    ARQUIVO_ULTIMO.write_text(json.dumps({"dia": date.today().isoformat()}), encoding="utf-8")
