"""Palavras que o reconhecimento de fala não espera: nomes próprios, gírias e termos do assunto da conversa.

"Varus" soa quase igual a "vários", e o Whisper escolhe a palavra comum. Aqui se acham no texto os trechos que soam
parecidos com uma palavra do vocabulário; quem decide entre as duas é o Whisper, comparando cada uma com o áudio (turbo.py).

De onde vêm as palavras:
  - gírias: a lista GIRIAS, sempre valendo;
  - assunto: depois de cada resposta, o modelo da NVIDIA lista em segundo plano o que pode ser dito a seguir
    (personagens, itens, artistas, lugares...), seja qual for o jogo ou o tema;
  - aprendidas: as dos assuntos anteriores e os nomes que estão na memória do Stark, em ~/.stark/vocabulario.json;
  - League of Legends: a lista completa de campeões, do serviço público da Riot, só quando o assunto é o jogo.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from difflib import SequenceMatcher

from stark.nucleo.arquivos import gravar_inteiro
from stark.nucleo.config import PASTA_STARK, URL_NVIDIA, modelo_atual
from stark.nucleo.versoes import _som

ARQUIVO = PASTA_STARK / "campeoes.json"
ARQUIVO_APRENDIDAS = PASTA_STARK / "vocabulario.json"
URL = "https://ddragon.leagueoflegends.com"
VALIDADE = 7 * 24 * 3600  # campeão novo é raro: uma consulta por semana
MAXIMO_APRENDIDAS = 400
MAXIMO_DE_TROCAS = 6  # cada uma custa uma conferida no áudio
PAUSA_ENTRE_LISTAS = 15  # segundos: não gasta o limite de pedidos da NVIDIA numa conversa rápida

# Quanto o som precisa parecer (0 a 1) e quanto a palavra pode perder da comum na conferida do áudio e ainda ficar
NO_ASSUNTO = (0.7, 5.0)
FORA_DO_ASSUNTO = (0.75, 2.0)

GIRIAS = (
    "mano, véi, parça, mó, daora, da hora, rolê, treta, trampo, bagulho, parada, perrengue, zoeira, zoar, resenha, rango, "
    "mina, crush, cringe, sextou, flopar, flopou, hitar, hitou, shippar, stalkear, lacrou, biscoito, mitou, farpas, "
    "tankar, tankou, gankar, gank, buildar, build, farmar, upar, nerfar, nerfaram, buffar, buffaram, lootar, loot, dropar, "
    "clutch, tiltar, tiltado, tryhard, noob, smurf, lagado, bugado, bugou, rushar, rushou, matchup, counter, counterar, "
    "spawnar, respawn, crafting, speedrun, gameplay, streamer, live, setup, hype, spoiler, random, ranqueada, squad, skin"
).split(", ")

# Tão comuns que não vale conferir no áudio: quase sempre são elas mesmas
COMUNS = frozenset(
    "a o e é as os um uma de do da dos das no na nos nas em com por para pra pro que quem qual como quando onde porque se "
    "não sim já só mais menos muito muita bem mal eu ele ela eles elas você vocês nós gente me te lhe meu minha meus minhas "
    "seu sua seus suas esse essa isso este esta isto aquele aquela aquilo ser era foi está tá tô estou estava tava tem tenho "
    "tinha ter vou vai vamos ir fazer faz fez quero quer pode posso agora hoje ontem amanhã manhã tarde noite dia aqui ali lá "
    "também então depois antes ainda sobre mas ou nem outro outra coisa todo toda tudo nada casa mãe pai".split()
)

PEDIDO = (
    "Abaixo está uma conversa por voz em português do Brasil. Liste as palavras que o usuário pode falar a seguir nesse "
    "assunto e que um reconhecedor de fala trocaria por palavras comuns: nomes próprios (personagens, jogos, itens, lugares, "
    "pessoas, artistas, times, marcas), termos em inglês e gírias da área. Escreva cada uma com a grafia oficial. "
    "Responda só com a lista, separada por vírgulas, até 80 itens, sem explicação. Se for só papo comum, responda NADA."
)

SOBRE_LOL = re.compile(r"\b(?:lol|league|legends|campe(?:ão|ões)|matchups?|bot ?lane|mid ?lane|top ?lane|jungle|runas?|gank)\b", re.I)
_nomes: list[str] = []  # campeões do LoL
_do_assunto: list[str] = []
_aprendidas: list[str] = []
_ultima_lista = 0.0


def carregar() -> None:
    """Lê o que está guardado e, se a lista de campeões estiver velha, busca outra em segundo plano."""
    global _nomes, _aprendidas
    try:
        _aprendidas = [str(p) for p in json.loads(ARQUIVO_APRENDIDAS.read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        _aprendidas = []
    try:
        _nomes = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        velha = time.time() - ARQUIVO.stat().st_mtime > VALIDADE
    except (OSError, ValueError):
        velha = True
    if velha:
        threading.Thread(target=_atualizar, name="stark-campeoes", daemon=True).start()


def _atualizar() -> None:
    global _nomes
    import httpx

    try:
        versao = httpx.get(f"{URL}/api/versions.json", timeout=15).raise_for_status().json()[0]
        dados = httpx.get(f"{URL}/cdn/{versao}/data/pt_BR/champion.json", timeout=15).raise_for_status().json()["data"]
        _nomes = sorted(c["name"] for c in dados.values())
        gravar_inteiro(ARQUIVO, json.dumps(_nomes, ensure_ascii=False))
        print(f"[ouvido] {len(_nomes)} nomes de campeões do LoL guardados.")
    except Exception as erro:  # sem internet: continua com a lista que tiver
        print(f"[ouvido] não consegui atualizar os nomes de campeões: {erro}")


def assunto(texto: str) -> bool:
    """A conversa é sobre LoL? Vale citar o jogo ou um campeão de nome inconfundível."""
    return bool(SOBRE_LOL.search(texto)) or any(len(n) > 3 and re.search(rf"\b{re.escape(n)}\b", texto) for n in _nomes)


def nomes_proprios(texto: str) -> list[str]:
    """Palavras com maiúscula no meio da frase ("moro em Osasco, jogo Hollow Knight")."""
    achados = re.findall(r"(?<=[\w,;] )[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\w'-]{2,}(?: [A-ZÁÉÍÓÚÂÊÔÃÕÇ][\w'-]+){0,2}", texto)
    return list(dict.fromkeys(achados))


def ler_lista(resposta: str) -> list[str]:
    """A lista do modelo, sem numeração, aspas, frases inteiras nem repetidas."""
    termos = []
    for termo in re.split(r"[,;\n]", resposta):
        termo = re.sub(r"^[\s\d.)*•\-]+|[\s.\"“”*:]+$", "", termo).strip(' "“”')
        if 3 <= len(termo) <= 30 and len(termo.split()) <= 3 and re.fullmatch(r"[\w' .&-]+", termo) and termo.upper() != "NADA":
            termos.append(termo)
    return list(dict.fromkeys(termos))[:80]


def acompanhar(conversa: str, modelo: str | None) -> None:
    """Depois de cada resposta: prepara, sem atrasar ninguém, as palavras que podem vir a seguir."""
    global _ultima_lista
    if time.time() - _ultima_lista < PAUSA_ENTRE_LISTAS or not os.environ.get("NVIDIA_API_KEY"):
        return
    _ultima_lista = time.time()
    threading.Thread(target=_listar_assunto, args=(conversa, modelo), name="stark-vocabulario", daemon=True).start()


def _listar_assunto(conversa: str, modelo: str | None) -> None:
    global _do_assunto
    import httpx

    from stark.cerebro import ajustes_do_modelo, limpar_resposta
    from stark.nucleo.uso import registrar

    modelo = modelo or modelo_atual()
    corpo = {"model": modelo, "temperature": 0.2, "max_tokens": 600, **ajustes_do_modelo(modelo),
             "messages": [{"role": "system", "content": PEDIDO}, {"role": "user", "content": conversa[-3000:]}]}
    try:
        resposta = httpx.post(f"{URL_NVIDIA}/chat/completions", json=corpo, timeout=30,
                              headers={"Authorization": f"Bearer {os.environ['NVIDIA_API_KEY']}"}).raise_for_status()
        registrar(resposta.json(), resposta.headers)
        lista = ler_lista(limpar_resposta(resposta.json()["choices"][0]["message"].get("content") or ""))
    except Exception as erro:  # sem a lista, valem as gírias e o que já foi aprendido
        print(f"[ouvido] não consegui listar as palavras do assunto: {erro}")
        return
    _do_assunto = lista
    if lista:
        aprender(lista)
        print(f"[ouvido] atento a {len(lista)} palavras do assunto: {', '.join(lista[:12])}...")


def aprender(palavras: list[str]) -> None:
    """Guarda para as próximas conversas; as mais novas na frente."""
    global _aprendidas
    _aprendidas = list(dict.fromkeys([*palavras, *_aprendidas]))[:MAXIMO_APRENDIDAS]
    try:
        gravar_inteiro(ARQUIVO_APRENDIDAS, json.dumps(_aprendidas, ensure_ascii=False))
    except OSError as erro:
        print(f"[ouvido] não consegui guardar o vocabulário: {erro}")


def _vocabulario(texto: str, contexto: str) -> dict[str, tuple[float, float]]:
    """Cada palavra com o quanto ela é esperada agora."""
    from stark.ferramentas.memoria import carregar as lembrancas

    esperadas = [*_do_assunto, *nomes_proprios(contexto), *(_nomes if assunto(f"{contexto} {texto}") else [])]
    sempre = [*GIRIAS, *_aprendidas, *(n for item in lembrancas() for n in nomes_proprios(item.get("texto", "")))]
    return {**dict.fromkeys(sempre, FORA_DO_ASSUNTO), **dict.fromkeys(esperadas, NO_ASSUNTO)}


def trocas(texto: str, contexto: str) -> list[tuple[int, int, str, float]]:
    """Trechos (começo, fim) que podem ser uma palavra do vocabulário, com ela e a vantagem que ela leva.

    Primeiro as do assunto, depois as outras; em cada grupo, da mais parecida para a menos.
    """
    vocabulario = _vocabulario(texto, contexto)
    palavras = list(re.finditer(r"[^\W\d_]+(?:'[^\W\d_]+)?", texto))
    certas = [m.span() for p in vocabulario for m in re.finditer(rf"\b{re.escape(p)}\b", texto, re.I)]  # já saíram direito
    sons = [_som(p.group()) for p in palavras]
    achadas = []
    for palavra, (parecido, vantagem) in vocabulario.items():
        alvo, tamanho = _som(palavra), len(palavra.split())
        if len(alvo) < 3:
            continue
        minimo = parecido if len(alvo) >= 4 else 0.8
        # O nome também pode ter saído partido em mais palavras ("nem farão" era "nerfaram")
        for i, n in ((i, n) for n in (tamanho, tamanho + 1) for i in range(len(palavras) - n + 1)):
            comeco, fim = palavras[i].start(), palavras[i + n - 1].end()
            ouvida = "".join(sons[i:i + n])
            if len(ouvida) < 3 or any(comeco < f and c < fim for c, f in certas):
                continue
            if all(p.group().lower() in COMUNS for p in palavras[i:i + n]):
                continue
            comparacao = SequenceMatcher(None, ouvida, alvo)
            if comparacao.quick_ratio() >= minimo and (nota := comparacao.ratio()) >= minimo:
                achadas.append((-vantagem, -nota, comeco, fim, palavra))
    achadas.sort()
    return [(comeco, fim, palavra, -perda) for perda, _, comeco, fim, palavra in achadas[:MAXIMO_DE_TROCAS]]
