"""Ferramentas do Stark: o que ele consegue fazer além de conversar.

Cada função marcada com @ferramenta vira uma opção que o modelo pode chamar.
A descrição e os parâmetros viram um "manual" (JSON Schema) que vai junto
com cada pergunta; o modelo decide quando usar, e o Python executa.
"""

from __future__ import annotations

import json
import os
import sys
import unicodedata
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

import httpx

from stark.ferramentas.lembretes import obter_agenda

REGISTRO: dict[str, dict] = {}


def ferramenta(descricao: str, **parametros: tuple[str, str, bool]) -> Callable:
    """Registra uma ferramenta. Parâmetros: nome=(tipo, descrição, obrigatório)."""

    def registrar(funcao: Callable) -> Callable:
        REGISTRO[funcao.__name__] = {
            "funcao": funcao,
            "esquema": {
                "type": "function",
                "function": {
                    "name": funcao.__name__,
                    "description": descricao,
                    "parameters": {
                        "type": "object",
                        "properties": {n: {"type": t, "description": d} for n, (t, d, _) in parametros.items()},
                        "required": [n for n, (_, _, obrigatorio) in parametros.items() if obrigatorio],
                    },
                },
            },
        }
        return funcao

    return registrar


def esquemas() -> list[dict]:
    return [r["esquema"] for r in REGISTRO.values()]


def executar(nome: str, argumentos: str | None) -> str:
    """Roda a ferramenta pedida pelo modelo. Erros viram texto, para o modelo explicar."""
    registro = REGISTRO.get(nome)
    if not registro:
        return f"Ferramenta desconhecida: {nome}."
    try:
        parametros = json.loads(argumentos or "{}")
    except json.JSONDecodeError:
        return "Os argumentos vieram em formato inválido."
    try:
        return str(registro["funcao"](**parametros))
    except Exception as erro:
        return f"Erro ao executar {nome}: {erro}"


def sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


# --- clima -------------------------------------------------------------------

CONDICOES = {
    0: "céu limpo", 1: "predominantemente limpo", 2: "parcialmente nublado", 3: "nublado",
    45: "neblina", 48: "neblina com geada", 51: "garoa fraca", 53: "garoa", 55: "garoa forte",
    61: "chuva fraca", 63: "chuva", 65: "chuva forte", 66: "chuva congelante", 67: "chuva congelante forte",
    71: "neve fraca", 73: "neve", 75: "neve forte", 80: "pancadas de chuva fracas", 81: "pancadas de chuva",
    82: "pancadas de chuva fortes", 95: "trovoadas", 96: "trovoadas com granizo", 99: "trovoadas fortes com granizo",
}


@ferramenta(
    "Clima atual e previsão dos próximos dias de uma cidade. Use sempre que perguntarem do tempo, chuva ou temperatura.",
    cidade=("string", "Nome da cidade, ex.: São Paulo. Vazio = cidade do usuário.", False),
)
def ver_clima(cidade: str = "") -> str:
    nome, previsao = buscar_clima(cidade)
    return formatar_clima(nome, previsao)


def buscar_clima(cidade: str = "") -> tuple[str, dict]:
    """Devolve (nome da cidade, previsão do Open-Meteo). Erro se a cidade não existir."""
    cidade = cidade or os.environ.get("STARK_CIDADE", "São Paulo")
    with httpx.Client(timeout=15) as cliente:
        busca = cliente.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": cidade, "count": 1, "language": "pt"},
        ).json()
        if not busca.get("results"):
            raise ValueError(f"não encontrei a cidade {cidade}")
        lugar = busca["results"][0]
        previsao = cliente.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lugar["latitude"],
                "longitude": lugar["longitude"],
                "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "hourly": "precipitation_probability,temperature_2m",
                "timezone": "auto",
                "forecast_days": 3,
            },
        ).json()
    return lugar["name"], previsao


def formatar_clima(cidade: str, previsao: dict) -> str:
    atual = previsao["current"]
    linhas = [
        f"{cidade} agora: {atual['temperature_2m']:.0f}°C (sensação {atual['apparent_temperature']:.0f}°C), "
        f"{CONDICOES.get(atual['weather_code'], 'tempo indefinido')}, vento {atual['wind_speed_10m']:.0f} km/h."
    ]
    dias = previsao["daily"]
    for i, dia in enumerate(dias["time"]):
        nome = ["Hoje", "Amanhã", "Depois de amanhã"][i] if i < 3 else dia
        linhas.append(
            f"{nome}: {CONDICOES.get(dias['weather_code'][i], 'tempo indefinido')}, "
            f"mínima {dias['temperature_2m_min'][i]:.0f}°C, máxima {dias['temperature_2m_max'][i]:.0f}°C, "
            f"{dias['precipitation_probability_max'][i]}% de chance de chuva."
        )
    linhas.append(chuva_por_hora(previsao))
    return "\n".join(linhas)


def chuva_por_hora(previsao: dict, agora: datetime | None = None) -> str:
    """Resume as próximas 24 h: em que horas a chance de chuva passa de 30%."""
    horas = previsao.get("hourly")
    if not horas:
        return "Sem previsão por hora."
    agora = agora or datetime.now()
    trechos = []
    for quando, chance in zip(horas["time"], horas["precipitation_probability"]):
        momento = datetime.fromisoformat(quando)
        if agora - timedelta(hours=1) < momento <= agora + timedelta(hours=24) and (chance or 0) >= 30:
            dia = "" if momento.date() == agora.date() else " (amanhã)"
            trechos.append(f"{momento:%H}h{dia} {chance}%")
    if not trechos:
        return "Próximas 24 h: chance de chuva abaixo de 30% em todas as horas."
    return "Chance de chuva por hora nas próximas 24 h (só acima de 30%): " + ", ".join(trechos) + "."


# --- lembretes ---------------------------------------------------------------


def calcular_horario(em_minutos: int | None, horario: str | None, agora: datetime | None = None) -> datetime:
    agora = agora or datetime.now()
    if em_minutos:
        return agora + timedelta(minutes=int(em_minutos))
    if horario:
        horario = horario.strip().replace("T", " ")
        if len(horario) <= 5:  # "HH:MM": hoje, ou amanhã se já passou
            hora, minuto = (int(p) for p in horario.split(":"))
            quando = agora.replace(hour=hora, minute=minuto, second=0, microsecond=0)
            return quando if quando > agora else quando + timedelta(days=1)
        return datetime.fromisoformat(horario)
    raise ValueError("informe em_minutos ou horario")


@ferramenta(
    "Cria um lembrete que o Stark avisa na hora certa.",
    texto=("string", "O que lembrar, ex.: ligar para a mãe", True),
    em_minutos=("integer", "Daqui a quantos minutos, ex.: 30", False),
    horario=("string", "Horário exato: 'HH:MM' (hoje ou amanhã) ou 'AAAA-MM-DD HH:MM'", False),
)
def criar_lembrete(texto: str, em_minutos: int | None = None, horario: str | None = None) -> str:
    quando = calcular_horario(em_minutos, horario)
    item = obter_agenda().criar(texto, quando)
    return f"Lembrete {item['id']} marcado para {quando:%d/%m às %H:%M}: {texto}."


@ferramenta("Lista os lembretes pendentes.")
def listar_lembretes() -> str:
    itens = obter_agenda().listar()
    if not itens:
        return "Nenhum lembrete pendente."
    return "\n".join(f"{i['id']}: {datetime.fromisoformat(i['quando']):%d/%m %H:%M} - {i['texto']}" for i in itens)


@ferramenta(
    "Cancela um lembrete pelo número. Use listar_lembretes antes se não souber o número.",
    id_lembrete=("integer", "Número do lembrete", True),
)
def cancelar_lembrete(id_lembrete: int) -> str:
    if obter_agenda().cancelar(int(id_lembrete)):
        return f"Lembrete {id_lembrete} cancelado."
    return f"Não existe lembrete {id_lembrete}."


# --- PC ----------------------------------------------------------------------

ATALHOS_APPS = {
    "calculadora": "calc",
    "bloco de notas": "notepad",
    "notepad": "notepad",
    "explorador de arquivos": "explorer",
    "explorador": "explorer",
    "arquivos": "explorer",
    "configuracoes": "ms-settings:",
    "gerenciador de tarefas": "taskmgr",
    "paint": "mspaint",
    "prompt de comando": "cmd",
}


def pastas_menu_iniciar() -> list[Path]:
    return [
        Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
        Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
    ]


def achar_atalho(nome: str) -> Path | None:
    """Procura o app nos atalhos do Menu Iniciar (onde ficam os apps instalados)."""
    procurado = sem_acentos(nome.lower())
    candidatos = []
    for pasta in pastas_menu_iniciar():
        if pasta.exists():
            for atalho in pasta.rglob("*.lnk"):
                titulo = sem_acentos(atalho.stem.lower())
                if procurado in titulo and "uninstall" not in titulo and "desinstalar" not in titulo:
                    candidatos.append((titulo != procurado, len(titulo), atalho))
    return min(candidatos)[2] if candidatos else None


@ferramenta(
    "Abre um programa instalado no PC (ex.: Spotify, calculadora, VS Code, Excel, Discord).",
    nome=("string", "Nome do programa", True),
)
def abrir_app(nome: str) -> str:
    if sys.platform != "win32":
        return "Só sei abrir programas no Windows."
    chave = sem_acentos(nome.lower()).strip()
    if chave in ATALHOS_APPS:
        os.startfile(ATALHOS_APPS[chave])
        return f"{nome} aberto."
    atalho = achar_atalho(chave)
    if not atalho:
        return f"Não encontrei o programa {nome} no Menu Iniciar."
    os.startfile(atalho)
    return f"{atalho.stem} aberto."


TECLAS_MIDIA = {  # teclas virtuais do Windows
    "aumentar_volume": 0xAF, "diminuir_volume": 0xAE, "mudo": 0xAD,
    "tocar_pausar": 0xB3, "proxima": 0xB0, "anterior": 0xB1,
}


@ferramenta(
    "Controla o som e a música do PC: aumentar ou diminuir o volume, silenciar, tocar/pausar, próxima e anterior. "
    "Use para qualquer pedido de volume ou de música tocando.",
    acao=("string", "aumentar_volume, diminuir_volume, mudo, tocar_pausar, proxima ou anterior", True),
    vezes=("integer", "Para volume: quantos passos de 2% (padrão 5, ou seja, 10%)", False),
)
def controlar_som(acao: str, vezes: int = 5) -> str:
    if sys.platform != "win32":
        return "Só sei controlar o som no Windows."
    tecla = TECLAS_MIDIA.get(acao)
    if tecla is None:
        return f"Ação desconhecida: {acao}."
    import ctypes

    repeticoes = max(1, min(int(vezes or 5), 50)) if "volume" in acao else 1
    for _ in range(repeticoes):
        ctypes.windll.user32.keybd_event(tecla, 0, 0, 0)
        ctypes.windll.user32.keybd_event(tecla, 0, 2, 0)  # 2 = soltar a tecla
    nomes = {"aumentar_volume": f"Volume aumentado em {repeticoes * 2}%", "diminuir_volume": f"Volume diminuído em {repeticoes * 2}%",
             "mudo": "Som silenciado/reativado", "tocar_pausar": "Tocar/pausar", "proxima": "Próxima faixa", "anterior": "Faixa anterior"}
    return nomes[acao] + "."


@ferramenta(
    "Abre um site no navegador. Se não for um endereço, pesquisa no Google.",
    endereco=("string", "Endereço (ex.: youtube.com) ou o que pesquisar", True),
)
def abrir_site(endereco: str) -> str:
    endereco = endereco.strip()
    if " " not in endereco and "." in endereco:
        url = endereco if endereco.startswith("http") else f"https://{endereco}"
    else:
        url = str(httpx.URL("https://www.google.com/search", params={"q": endereco}))
    webbrowser.open(url)
    return f"Abri {url}."


@ferramenta(
    "Pesquisa na internet e devolve os principais resultados. Use SEMPRE antes de afirmar qualquer fato "
    "atual ou que você não saiba com certeza: notícias, preços, cotações, resultados de jogos, horários, "
    "eventos, lançamentos, pessoas e números em geral. Use também por conta própria, sem o usuário pedir, quando ele "
    "citar algo específico que você não conhece bem (um caso, um bicho ou pessoa famosa, um meme, um jogo, um lugar, "
    "um produto): pesquise para entrar no assunto antes de comentar. Para dicas e personagens de jogos, pesquise sempre.",
    consulta=("string", "O nome certo mais o assunto, de preferência em português, ex.: 'como jogar contra Yasuo League of Legends'", True),
    noticias=("boolean", "true para buscar só notícias recentes", False),
)
def pesquisar_na_web(consulta: str, noticias: bool = False) -> str:
    from ddgs import DDGS
    from ddgs.exceptions import DDGSException

    def buscar(regiao: str) -> list[dict]:
        busca = DDGS().news if noticias else DDGS().text
        try:
            return list(busca(consulta, region=regiao, max_results=6) or [])
        except DDGSException as erro:
            if "no results" in str(erro).lower():  # o ddgs avisa "nada encontrado" com um erro
                return []
            raise

    try:
        resultados = buscar("br-pt")
    except DDGSException as erro:  # buscador ocupado ou fora do ar: a segunda tentativa costuma passar
        print(f"[pesquisa] falhou, tentando de novo: {erro}")
        resultados = []
    try:
        resultados = resultados or buscar("wt-wt")
    except DDGSException as erro:
        print(f"[pesquisa] falhou de novo: {erro}")
        return ("Erro: o buscador não respondeu, então nada foi pesquisado. Diga que a pesquisa falhou agora e ajude com o que você "
                "já sabe. Não diga que procurou e não achou, nem que a coisa não existe.")
    if noticias:
        itens = [f"{r.get('date', '')[:10]} · {r.get('source', '')}: {r['title']}\n{r.get('body', '')}\n{r.get('url', '')}" for r in resultados]
    else:
        itens = [f"{r['title']}\n{r['body']}\n{r['href']}" for r in resultados]
    if not itens:
        return ("A pesquisa não trouxe resultados para essa consulta. Isso não prova que a coisa não existe: tente mais uma vez com outras "
                "palavras ou diga que não encontrou, sem inventar.")
    hoje = datetime.now().strftime("%d/%m/%Y")
    return (f"Resultados da pesquisa (hoje é {hoje}). Eles são mais novos do que o que você sabe de memória: se discordarem, "
            "valem os resultados.\n\n") + "\n\n".join(itens)


# Ferramentas que ficam em outros arquivos (registram-se ao serem importadas)
from stark.ferramentas import agenda  # noqa: E402,F401
from stark.ferramentas import controle_pc  # noqa: E402,F401
from stark.ferramentas import conversas  # noqa: E402,F401
from stark.ferramentas import gmail  # noqa: E402,F401
from stark.ferramentas import memoria  # noqa: E402,F401
from stark.ferramentas import resumo  # noqa: E402,F401
