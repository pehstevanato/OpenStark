"""Google Agenda: lê pelo endereço secreto iCal e cria eventos abrindo o Google Agenda já preenchido.

Configuração em ~/.stark/chaves.env:
  GOOGLE_CALENDAR_ICS=https://calendar.google.com/calendar/ical/.../basic.ics
  (Google Agenda > Configurações da agenda > "Endereço secreto no formato iCal")
"""

from __future__ import annotations

import os
import webbrowser
from datetime import date, datetime, timedelta

import httpx

from stark.ferramentas.base import ferramenta

DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def eventos_entre(inicio: datetime, fim: datetime) -> list[dict]:
    """Eventos (já com repetições expandidas) entre duas datas, no horário local."""
    url = os.environ.get("GOOGLE_CALENDAR_ICS", "").strip()
    if not url:
        raise RuntimeError("a agenda não está configurada: falta GOOGLE_CALENDAR_ICS no chaves.env")
    import icalendar
    import recurring_ical_events

    resposta = httpx.get(url, timeout=20, follow_redirects=True)
    resposta.raise_for_status()
    calendario = icalendar.Calendar.from_ical(resposta.content)
    eventos = []
    for e in recurring_ical_events.of(calendario).between(inicio, fim):
        comeco = e.get("DTSTART").dt
        dia_inteiro = not isinstance(comeco, datetime)
        if not dia_inteiro:
            comeco = comeco.astimezone().replace(tzinfo=None) if comeco.tzinfo else comeco
        eventos.append({
            "titulo": str(e.get("SUMMARY", "(sem título)")),
            "inicio": comeco if not dia_inteiro else datetime.combine(comeco, datetime.min.time()),
            "dia_inteiro": dia_inteiro,
            "local": str(e.get("LOCATION", "") or ""),
        })
    return sorted(eventos, key=lambda x: x["inicio"])


def para_painel(e: dict, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    dia = e["inicio"].date()
    return {
        "titulo": e["titulo"],
        "dia": "HOJE" if dia == hoje else "AMANHÃ" if dia == hoje + timedelta(days=1) else f"{dia:%d/%m}",
        "hora": "DIA TODO" if e["dia_inteiro"] else f"{e['inicio']:%H:%M}",
        "local": e["local"],
    }


def descrever(eventos: list[dict], hoje: date | None = None) -> str:
    hoje = hoje or date.today()
    linhas = []
    for e in eventos:
        dia = e["inicio"].date()
        nome_dia = "hoje" if dia == hoje else "amanhã" if dia == hoje + timedelta(days=1) else f"{DIAS_SEMANA[dia.weekday()]} {dia:%d/%m}"
        hora = "dia inteiro" if e["dia_inteiro"] else f"{e['inicio']:%H:%M}"
        local = f" ({e['local']})" if e["local"] else ""
        linhas.append(f"{nome_dia}, {hora}: {e['titulo']}{local}")
    return "\n".join(linhas)


@ferramenta(
    "Mostra os compromissos do Google Agenda do usuário. Use para 'o que tenho hoje', 'minha próxima reunião' etc.",
    dias=("integer", "Quantos dias a partir de hoje (1 = só hoje, 7 = a semana)", False),
)
def ver_agenda(dias: int = 1) -> str:
    hoje = datetime.combine(date.today(), datetime.min.time())
    eventos = eventos_entre(hoje, hoje + timedelta(days=max(1, min(int(dias or 1), 31))))
    if not eventos:
        return "Nenhum compromisso no período."
    return descrever(eventos)


@ferramenta(
    "Cria um evento no Google Agenda: abre a página do Google Agenda já preenchida para o usuário só clicar em Salvar.",
    titulo=("string", "Nome do evento", True),
    inicio=("string", "Data e hora de início: 'AAAA-MM-DD HH:MM'", True),
    duracao_minutos=("integer", "Duração em minutos (padrão 60)", False),
    local=("string", "Local, se houver", False),
)
def criar_evento(titulo: str, inicio: str, duracao_minutos: int = 60, local: str = "") -> str:
    comeco = datetime.fromisoformat(inicio.strip().replace("T", " "))
    fim = comeco + timedelta(minutes=int(duracao_minutos or 60))
    formato = "%Y%m%dT%H%M%S"
    url = str(httpx.URL("https://calendar.google.com/calendar/render", params={
        "action": "TEMPLATE", "text": titulo, "dates": f"{comeco:{formato}}/{fim:{formato}}",
        "location": local or "", "ctz": "America/Sao_Paulo",
    }))
    webbrowser.open(url)
    return f"Abri o Google Agenda com '{titulo}' em {comeco:%d/%m às %H:%M} preenchido. Falta o usuário clicar em Salvar."
