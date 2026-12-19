"""API local do Stark e a interface. Documentação interativa em /docs."""

from __future__ import annotations

import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .cerebro import Cerebro
from .config import modelo_atual
from .configuracoes import ler_configuracoes, salvar_configuracoes
from .estado import estado
from .ferramentas import CONDICOES, REGISTRO, buscar_clima
from .lembretes import obter_agenda

app = FastAPI(title="Stark", version=__version__, description="API do assistente pessoal Stark.")
cerebro = Cerebro()
PASTA_INTERFACE = Path(__file__).parent / "interface"
ao_mostrar = None  # a janela preenche: traz o app para frente quando abrem o Stark de novo

DIAS = ["SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM"]
_cache_clima: dict = {"quando": 0.0, "cidade": "", "dados": None}


class Pergunta(BaseModel):
    mensagem: str


class Resposta(BaseModel):
    resposta: str


class Microfone(BaseModel):
    mudo: bool


@app.get("/saude")
def saude() -> dict:
    """Confere se o Stark está no ar e qual modelo está usando."""
    return {"status": "ok", "modelo": modelo_atual()}


@app.post("/conversar", response_model=Resposta)
def conversar(pergunta: Pergunta) -> Resposta:
    """Manda uma mensagem e recebe a resposta do Stark."""
    try:
        texto = cerebro.responder(pergunta.mensagem)
    except RuntimeError as erro:
        raise HTTPException(status_code=502, detail=str(erro)) from erro
    from .assistente import falar_resposta

    falar_resposta(texto)
    return Resposta(resposta=texto)


@app.post("/esquecer")
def esquecer() -> dict:
    """Apaga o histórico da conversa atual."""
    cerebro.esquecer()
    return {"status": "histórico apagado"}


@app.get("/historico")
def historico() -> dict:
    return {"versao": estado.versao_conversa, "mensagens": cerebro.registro}


@app.get("/estado")
def ver_estado() -> dict:
    return {
        "modo": estado.modo,
        "microfone": estado.microfone,
        "mudo": estado.mudo,
        "ignorado": estado.ignorado if time.time() - estado.ignorado_em < 6 else "",
        "versao_conversa": estado.versao_conversa,
        "latencia": estado.latencia,
        "modelo": cerebro.modelo or modelo_atual(),
        "ferramentas": len(REGISTRO),
    }


@app.get("/telemetria")
def telemetria() -> dict:
    import psutil

    memoria = psutil.virtual_memory()
    return {
        "cpu": psutil.cpu_percent(interval=None),
        "memoria_usada": memoria.used / 2**30,
        "memoria_total": memoria.total / 2**30,
        "online_ha": int(time.time() - estado.inicio),
        "voz": os.environ.get("STARK_VOZ", "pt-BR-AntonioNeural"),
    }


@app.get("/clima")
def clima() -> dict:
    cidade = os.environ.get("STARK_CIDADE", "São Paulo")
    if _cache_clima["dados"] and _cache_clima["cidade"] == cidade and time.time() - _cache_clima["quando"] < 600:
        return _cache_clima["dados"]
    try:
        nome, previsao = buscar_clima(cidade)
    except Exception as erro:
        raise HTTPException(status_code=502, detail=f"Clima indisponível: {erro}") from erro
    atual, dias = previsao["current"], previsao["daily"]
    dados = {
        "cidade": nome,
        "temperatura": round(atual["temperature_2m"]),
        "condicao": CONDICOES.get(atual["weather_code"], "tempo indefinido").capitalize(),
        "dias": [
            {
                "nome": ["HOJE", "AMANHÃ"][i] if i < 2 else DIAS[date.fromisoformat(dia).weekday()],
                "minima": round(dias["temperature_2m_min"][i]),
                "maxima": round(dias["temperature_2m_max"][i]),
                "chuva": dias["precipitation_probability_max"][i] or 0,
            }
            for i, dia in enumerate(dias["time"][:3])
        ],
    }
    _cache_clima.update(quando=time.time(), cidade=cidade, dados=dados)
    return dados


@app.get("/lembretes")
def lembretes() -> list[dict]:
    agora = datetime.now()
    itens = []
    for item in obter_agenda().listar():
        falta = datetime.fromisoformat(item["quando"]) - agora
        horas, resto = divmod(max(int(falta.total_seconds()), 0) // 60, 60)
        itens.append({**item, "hora": item["quando"][11:16], "falta": f"em {horas}h {resto:02d}min" if horas else f"em {resto} min"})
    return itens


@app.delete("/lembretes/{id_lembrete}")
def cancelar_lembrete(id_lembrete: int) -> dict:
    if not obter_agenda().cancelar(id_lembrete):
        raise HTTPException(status_code=404, detail="Lembrete não existe.")
    return {"status": "cancelado"}


@app.post("/microfone")
def microfone(pedido: Microfone) -> dict:
    """Silencia ou reativa o microfone (botão de mudo)."""
    from .assistente import definir_mudo

    definir_mudo(pedido.mudo)
    return {"mudo": estado.mudo}


@app.post("/ouvir")
def ouvir() -> dict:
    from .assistente import escutar_pelo_botao

    if not escutar_pelo_botao():
        raise HTTPException(status_code=409, detail="A voz está desligada ou o microfone está mudo.")
    return {"status": "ouvindo"}


@app.get("/configuracoes")
def configuracoes() -> dict:
    return ler_configuracoes()


@app.post("/configuracoes")
def salvar(novas: dict) -> dict:
    try:
        reiniciar = salvar_configuracoes(novas)
    except ValueError as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro
    from . import assistente

    if assistente.assistente_atual and assistente.assistente_atual.ouvido:
        assistente.assistente_atual.ouvido.limiar_minimo = float(os.environ.get("STARK_SENSIBILIDADE", "0.01"))
    _cache_clima["dados"] = None
    return {"status": "salvo", "reiniciar": reiniciar}


@app.post("/mostrar")
def mostrar() -> dict:
    """Chamado quando alguém abre o Stark de novo: traz a janela existente para frente."""
    if ao_mostrar:
        ao_mostrar()
    return {"status": "ok"}


app.mount("/", StaticFiles(directory=PASTA_INTERFACE, html=True), name="interface")
