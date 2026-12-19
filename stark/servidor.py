"""API local do Stark. Documentação interativa em /docs."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from . import __version__
from .cerebro import Cerebro
from .config import modelo_atual

app = FastAPI(title="Stark", version=__version__, description="API do assistente pessoal Stark.")
cerebro = Cerebro()


class Pergunta(BaseModel):
    mensagem: str


class Resposta(BaseModel):
    resposta: str


@app.get("/saude")
def saude() -> dict:
    """Confere se o Stark está no ar e qual modelo está usando."""
    return {"status": "ok", "modelo": modelo_atual()}


@app.post("/conversar", response_model=Resposta)
def conversar(pergunta: Pergunta) -> Resposta:
    """Manda uma mensagem e recebe a resposta do Stark."""
    try:
        return Resposta(resposta=cerebro.responder(pergunta.mensagem))
    except RuntimeError as erro:
        raise HTTPException(status_code=502, detail=str(erro)) from erro


@app.post("/esquecer")
def esquecer() -> dict:
    """Apaga o histórico da conversa atual."""
    cerebro.esquecer()
    return {"status": "histórico apagado"}
