"""API local do Stark e a interface. Documentação interativa em /docs."""

from __future__ import annotations

import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from stark import __version__
from stark.fala import voz
from stark.cerebro import Cerebro, Ocupado
from stark.nucleo import diario, versoes
from stark.nucleo.config import modelo_atual
from stark.nucleo.configuracoes import ler_configuracoes, salvar_configuracoes
from stark.nucleo.estado import estado
from stark.ferramentas.base import CONDICOES, REGISTRO, buscar_clima
from stark.ferramentas.lembretes import obter_agenda
from stark.nucleo.uso import resumo as resumo_de_uso

app = FastAPI(title="Stark", version=__version__, description="API do assistente pessoal Stark.")
cerebro = Cerebro()
PASTA_INTERFACE = Path(__file__).parent / "interface"
ao_mostrar = None  # a janela preenche: traz o app para frente quando abrem o Stark de novo
ao_bolinha = None  # a janela preenche: liga e desliga a bolinha do canto da tela

LIMITE_IMAGEM = 10 * 2**20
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
    from stark.fala.assistente import falar_resposta

    falar_resposta(texto)
    return Resposta(resposta=texto)


@app.exception_handler(Ocupado)
def ocupado(_: Request, erro: Ocupado) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(erro)})


class Nome(BaseModel):
    titulo: str


def _existe(chat: str) -> str:
    if not any(c["id"] == chat for c in diario.listar_chats()):
        raise HTTPException(status_code=404, detail="Esse chat não existe mais.")
    return chat


@app.get("/chats")
def chats() -> dict:
    """Os chats guardados, do usado por último para o mais parado."""
    return {"atual": cerebro.chat, "chats": diario.listar_chats()}


@app.post("/chats")
def novo_chat() -> dict:
    cerebro.novo_chat()
    return {"atual": cerebro.chat}


@app.post("/chats/{chat}/abrir")
def abrir_chat(chat: str) -> dict:
    cerebro.abrir_chat(_existe(chat))
    return {"atual": cerebro.chat}


@app.patch("/chats/{chat}")
def renomear_chat(chat: str, nome: Nome) -> dict:
    if not nome.titulo.strip():
        raise HTTPException(status_code=400, detail="O nome não pode ficar vazio.")
    diario.nomear(_existe(chat), nome.titulo)
    estado.versao_conversa += 1
    return {"status": "salvo"}


@app.delete("/chats/{chat}")
def apagar_chat(chat: str) -> dict:
    cerebro.apagar_chat(_existe(chat))
    return {"atual": cerebro.chat}


@app.post("/esquecer")
def esquecer() -> dict:
    """Apaga o chat atual."""
    cerebro.esquecer()
    return {"status": "histórico apagado"}


@app.get("/historico")
def historico() -> dict:
    return {"versao": estado.versao_conversa, "mensagens": [{**m, "nome": versoes.nome(m["versao"])} for m in cerebro.registro]}


@app.get("/estado")
def ver_estado() -> dict:
    return {
        "modo": estado.modo,
        "microfone": estado.microfone,
        "mudo": estado.mudo,
        "captando": estado.captando,
        "som": estado.som,
        "motor_voz": voz.motor_atual(),
        "ignorado": estado.ignorado if time.time() - estado.ignorado_em < 6 else "",
        "versao_conversa": estado.versao_conversa,
        "latencia": estado.latencia,
        "modelo": cerebro.modelo or modelo_atual(),
        "ferramentas": len(REGISTRO),
        "versao": versoes.atual(),
        "nome": versoes.nome(),
        "cor_bolinha": os.environ.get("STARK_COR_BOLINHA", "misto"),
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
        "voz": voz.nome_da_voz(),
        "bateria_pc": _bateria(),
        "rede": _rede(),
        "uso": resumo_de_uso(),
    }


_rede_antes = {"quando": 0.0, "env": 0, "rec": 0}


def _bateria() -> int | None:
    import psutil

    try:
        b = psutil.sensors_battery()
    except Exception:
        return None
    return round(b.percent) if b else None


def _rede() -> dict:
    """Velocidade de rede (kB/s) desde a última consulta."""
    import psutil

    c, agora = psutil.net_io_counters(), time.time()
    passou = agora - _rede_antes["quando"]
    taxa = {"sobe": 0.0, "desce": 0.0}
    if _rede_antes["quando"] and passou > 0:
        taxa = {"sobe": (c.bytes_sent - _rede_antes["env"]) / passou / 1024, "desce": (c.bytes_recv - _rede_antes["rec"]) / passou / 1024}
    _rede_antes.update(quando=agora, env=c.bytes_sent, rec=c.bytes_recv)
    return {k: round(v, 1) for k, v in taxa.items()}


@app.get("/agenda")
def agenda_de_hoje() -> dict:
    """Próximos compromissos (hoje e amanhã) para o painel e o HUD."""
    from stark.ferramentas import agenda

    if not os.environ.get("GOOGLE_CALENDAR_ICS"):
        return {"configurada": False, "eventos": []}
    if time.time() - _cache_agenda["quando"] < 300:  # a agenda do Google só atualiza de tempos em tempos
        return _cache_agenda["dados"]
    try:
        agora = datetime.now()
        eventos = agenda.eventos_entre(agora, agora + timedelta(days=2))
        dados = {"configurada": True, "eventos": [agenda.para_painel(e) for e in eventos[:6]]}
    except Exception as erro:
        dados = {"configurada": True, "erro": str(erro), "eventos": []}
    _cache_agenda.update(quando=time.time(), dados=dados)
    return dados


_cache_agenda = {"quando": 0.0, "dados": None}


@app.get("/conversa_recente")
def conversa_recente() -> dict:
    """As últimas falas, para a legenda do HUD."""
    ultimas = cerebro.registro[-2:]
    return {"versao": estado.versao_conversa, "mensagens": [{"autor": m["autor"], "texto": m["texto"]} for m in ultimas]}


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
    from stark.fala.assistente import definir_mudo

    definir_mudo(pedido.mudo)
    return {"mudo": estado.mudo}


class Som(BaseModel):
    ligado: bool


@app.post("/som")
def som(pedido: Som) -> dict:
    """Liga ou desliga a fala (o texto continua aparecendo)."""
    from stark.fala.assistente import definir_som

    definir_som(pedido.ligado)
    return {"som": estado.som}


@app.post("/parar")
def parar_fala() -> dict:
    """Interrompe a fala do Stark na hora (botão de parar ou Esc)."""
    from stark.fala.assistente import interromper_fala

    return {"estava_falando": interromper_fala()}


@app.post("/ouvir")
def ouvir() -> dict:
    from stark.fala.assistente import escutar_pelo_botao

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
    from stark.fala import assistente

    if assistente.assistente_atual and assistente.assistente_atual.ouvido:
        assistente.assistente_atual.ouvido.limiar_minimo = float(os.environ.get("STARK_SENSIBILIDADE", "0.01"))
    if "STARK_BOLINHA" in novas and ao_bolinha:
        ao_bolinha(os.environ.get("STARK_BOLINHA", "1") == "1")
    _cache_clima["dados"] = None
    return {"status": "salvo", "reiniciar": reiniciar}


class Versao(BaseModel):
    versao: str


@app.get("/versoes")
def ver_versoes() -> dict:
    """As versões (visual, voz, nome e jeito de falar) e qual está em uso."""
    return versoes.listar()


@app.post("/versoes")
def trocar_versao(pedido: Versao) -> dict:
    """Põe outra versão em uso, num chat novo. Os chats anteriores continuam na lista."""
    from stark.fala.assistente import interromper_fala

    try:
        interromper_fala()  # não deixa uma versão terminar a frase da outra
        cerebro.trocar_versao(pedido.versao)
    except ValueError as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro
    return versoes.listar()


@app.patch("/versoes")
def batizar_versao(nome: Nome) -> dict:
    """Troca o nome da versão em uso: é por ele que ela atende."""
    try:
        versoes.batizar(nome.titulo)
    except ValueError as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro
    return versoes.listar()


@app.post("/versoes/voz")
def voz_padrao_da_versao() -> dict:
    """Volta a versão em uso para a voz com que ela veio."""
    versoes.voz_padrao()
    return ler_configuracoes()


@app.get("/versoes/imagem")
def ver_imagem() -> FileResponse:
    arquivo = versoes.imagem()
    if not arquivo:
        raise HTTPException(status_code=404, detail="Esta versão não tem imagem.")
    return FileResponse(arquivo, headers={"Cache-Control": "no-store"})


@app.put("/versoes/imagem")
async def guardar_imagem(pedido: Request) -> dict:
    if int(pedido.headers.get("content-length") or 0) > LIMITE_IMAGEM:
        raise HTTPException(status_code=413, detail="A imagem passa de 10 MB.")
    try:
        versoes.guardar_imagem(await pedido.body())
    except ValueError as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro
    return versoes.listar()


@app.delete("/versoes/imagem")
def tirar_imagem() -> dict:
    versoes.tirar_imagem()
    return versoes.listar()


@app.get("/inicializacao")
def inicializacao() -> dict:
    from stark.desktop import inicializacao as inicio

    return {"disponivel": inicio.disponivel(), "ativo": inicio.ativo()}


@app.post("/inicializacao")
def definir_inicializacao(corpo: dict) -> dict:
    from stark.desktop import inicializacao as inicio

    ligar = corpo.get("ativo")
    if not isinstance(ligar, bool):
        raise HTTPException(status_code=400, detail="ativo precisa ser true ou false")
    try:
        inicio.definir(ligar)
    except (RuntimeError, OSError) as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro
    return {"disponivel": inicio.disponivel(), "ativo": inicio.ativo()}


class Recorte(BaseModel):
    escala: float = 1.0
    retangulos: list[list[float]]


ao_recortar_hud = None


@app.post("/hud/recorte")
def recorte_do_hud(pedido: Recorte) -> dict:
    """A página do HUD diz onde estão os painéis (em pixels CSS); a janela é recortada nesse formato."""
    if ao_recortar_hud:
        e = pedido.escala
        ao_recortar_hud([tuple(round(v * e) for v in r[:4]) for r in pedido.retangulos[:80]])
    return {"ok": True}


@app.post("/mostrar")
def mostrar() -> dict:
    """Chamado quando alguém abre o Stark de novo: traz a janela existente para frente."""
    if ao_mostrar:
        ao_mostrar()
    return {"status": "ok"}


app.mount("/", StaticFiles(directory=PASTA_INTERFACE, html=True), name="interface")
