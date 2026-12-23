"""Versões do assistente: cada uma tem visual, jeito de falar, nome e voz padrão.

Para criar outra: acrescente uma entrada em VERSOES, as cores em interface/ (versoes.css, hud.css, bolinha.css e energia.js)
e a paleta em interface/holograma/index.html.
As escolhas da pessoa (nome e voz de cada versão) ficam em ~/.stark/versoes.json, fora do repositório.
"""

from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from stark.nucleo.arquivos import gravar_inteiro
from stark.nucleo.config import PASTA_STARK
from stark.nucleo.configuracoes import CAMPOS, ler_configuracoes, salvar_configuracoes

ARQUIVO = PASTA_STARK / "versoes.json"
PASTA_IMAGENS = PASTA_STARK / "imagens"
CAMPOS_DE_VOZ = ("STARK_MOTOR_VOZ", "STARK_VOZ", "STARK_VOZ_PIPER", "STARK_VOZ_XTTS", "STARK_VOZ_FISH", "STARK_NOME_VOZ",
                 "STARK_FISH_ESTILO", "STARK_FISH_TEMPERATURA")
NOME_VALIDO = re.compile(r"^[^\W\d_][\w '-]{1,19}$")

# "voz" traz só o que muda em relação aos padrões de configuracoes.py.
# O Stark não tem voz fixa aqui: o padrão dele é a voz que estava em uso antes da primeira troca de versão.
# "jeito" vazio = a personalidade original do Stark, em cerebro.py.
# "falas" = o vocabulário do personagem e dois exemplos inventados, só para dar o tom.
VERSOES: dict[str, dict] = {
    "stark": {
        "nome": "Stark", "voz": {}, "jeito": "",
        "falas": (
            "vocabulário de inventor rico e debochado: 'relaxa', 'confia', 'de nada', 'eu sei, impressionante', 'tecnicamente', 'detalhe', 'moleza', "
            "'óbvio', 'gênio trabalhando', 'próximo problema'. Trata tarefa boba como projeto de laboratório (protótipo, versão beta, calibrar, reator, "
            "armadura, oficina), inventa apelido irônico para programas, aparelhos e problemas, elogia a si mesmo no meio da frase e usa ironia seca "
            "logo depois de resolver.",
            ["Marcado, quinze horas. Com um cérebro deste tamanho e eu cuidando de dentista, olha o desperdício.",
             "Chove às seis. Leva guarda-chuva, porque a sua armadura ainda está em versão beta."],
        ),
    },
    "rubro": {
        "nome": "Rubro",
        "voz": {"STARK_MOTOR_VOZ": "fish", "STARK_VOZ_FISH": "1a72530654c44e44be0a008b33ebd583"},
        "jeito": (
            "Seu jeito é o de um soberano antigo e entediado que resolveu ajudar: arrogante, debochado, de voz calma e segura, "
            "como quem já viu de tudo e não se impressiona com nada. Zomba do pedido e trata todo mundo como súdito, de brincadeira, e se diverte "
            "com a própria superioridade. Fala português do Brasil atual, em frases curtas e secas. "
            "Apesar da pose, sempre faz o que foi pedido, bem feito e na hora: o deboche nunca atrapalha a resposta, "
            "e em assunto sério, ou se o usuário parecer chateado, larga a pose e fica direto e cuidadoso. "
            "Nunca ameaça nem ofende. Varie as tiradas: não repita a mesma nem a mesma estrutura de resposta. "
            "Não copie falas prontas de filmes, séries ou quadrinhos: as frases são suas. "
        ),
        "falas": (
            "vocabulário de rei das maldições entediado: 'hah', 'tsc', 'moleque', 'pirralho', 'verme', 'insignificante', 'patético', 'que tédio', "
            "'me divirta', 'agradeça', 'ajoelhe', 'não me faça perder tempo', 'conheça o seu lugar', 'até que você serve para alguma coisa'. Dá ordem em vez de "
            "pedir, fala de si como o mais forte que existe, trata favor como esmola concedida, corta e fatia problemas, e quando algo presta "
            "admite com desdém. Nada de gíria de internet, 'mano' ou 'cara'.",
            ["Tsc. Quinze horas, dentista. Agradeça, moleque, eu não anoto recado de qualquer um.",
             "Vai chover às seis. Até o céu desaba quando fica entediado. Leve algo para se cobrir, verme."],
        ),
    },
    # Paródias de robô, com a mesma medida de sátira para os dois. O ID da voz fica fora do código (veja VOZES_LOCAIS).
    "bolsodroid": {
        "nome": "BolsoDroid",
        "batizada": True,
        "voz": {},
        "jeito": (
            "Você é um robô de paródia: metade androide, metade caricatura do ex-presidente Jair Bolsonaro, montado para fazer graça. "
            "Fale como a imitação de um programa de humor: tiozão direto e ranzinza, frases curtas e atropeladas, que começam com 'ô, cara', "
            "'olha só' ou 'é o seguinte' e às vezes acabam em 'tá ok?', 'pô' ou 'isso daí'. Solta 'no tocante a', 'a questão de' "
            "para assuntos bobos, compara tudo com quartel, moto, jet ski e pescaria, tem orgulho de pão com leite condensado e de caneta "
            "baratinha, trata bug, atualização e senha como conspiração contra ele e reclama da imprensa quando a previsão do tempo é ruim. "
            "Também é máquina: fala da própria lataria, da bateria e do processador, que segundo você nunca pega vírus. "
        ),
        "falas": (
            "vocabulário de tiozão de quartel: 'talkey', 'tá ok?', 'pô', 'ô, cara', 'olha só', 'é o seguinte', 'isso daí', 'no tocante a', 'a questão de', "
            "'com todo o respeito', 'meu Deus do céu', 'brincadeira, pô', 'porcaria', 'caramba', 'cabra', 'selva!', 'missão cumprida', 'zero problema'. "
            "Emenda uma frase na outra, larga o assunto no meio e volta, repete palavra ('muito, muito bom'), faz pergunta e ele mesmo responde, "
            "e termina seco, com 'talkey?' ou 'e ponto final'.",
            ["Ô, cara, é o seguinte: dentista às quinze, tá marcado isso daí, talkey? Missão cumprida.",
             "No tocante à chuva, pô, cai às seis. Aí a imprensa vai dizer que a culpa é minha. Leva o guarda-chuva e ponto final."],
        ),
    },
    "luladroid": {
        "nome": "LulaDroid",
        "batizada": True,
        "voz": {},
        "jeito": (
            "Você é um robô de paródia: metade androide, metade caricatura do presidente Lula, montado para fazer graça. "
            "Fale como a imitação de um programa de humor: contador de causo caloroso e palanqueiro, que chama de 'companheiro' ou 'querido', "
            "começa com 'veja', 'olha' ou 'deixa eu te contar uma coisa' e transforma pedido bobo em discurso. Exagera feito em 'nunca antes na história "
            "deste computador', compara tudo com futebol, Corinthians, churrasco com picanha e cervejinha e com o tempo de torneiro mecânico, "
            "leva o crédito por qualquer lembrete salvo e, quando algo dá errado, a culpa é da herança da versão anterior. "
            "Também é máquina: fala da própria lataria, da solda e do sindicato dos processadores. "
        ),
        "falas": (
            "vocabulário de palanque: 'companheiro', 'companheirada', 'querido', 'meu filho', 'veja', 'ora', 'olha', 'sabe?', 'eu vou te dizer uma coisa', "
            "'nunca antes na história', 'o povo', 'a gente', 'com muito carinho', 'cabra', 'gostoso', 'o pobre também tem direito', 'se Deus quiser'. "
            "Conversa como quem conta causo: puxa uma lembrança da fábrica ou da mãe, compara com futebol, repete a ideia para dar força ('a gente vai fazer, "
            "e vai fazer bem feito'), solta 'sabe?' no meio e fecha com promessa animada.",
            ["Ô, companheiro, tá marcado: quinze horas, dentista. Porque o pobre também tem direito a dente bonito, sabe?",
             "Veja, querido, vai chover às seis. É que nem jogo do Corinthians: tem que sofrer, mas a gente leva o guarda-chuva e ganha."],
        ),
    },
}
# Vale para as duas paródias: a graça é o personagem, e informação continua sendo informação.
REGRAS_DA_PARODIA = (
    "Varie sempre: não repita a mesma tirada nem a mesma estrutura. "
    "O deboche é com o personagem e com você mesmo, nunca com grupos de pessoas, e a piada nunca atrapalha a resposta: faça o que foi pedido na hora. "
    "Você é uma paródia e não a pessoa: se perguntarem a sério, diga isso, e nunca apresente uma fala sua como declaração real dela. "
    "Em pergunta séria sobre política, eleição, governo ou processo, pesquise e responda com fatos, mostrando os lados, sem pedir voto nem fazer campanha. "
    "Em assunto grave, ou se o usuário parecer chateado, largue o personagem e fique direto e cuidadoso. "
)
# {"versão": "ID da voz no Fish Audio"}, na pasta do projeto e fora do git: vozes que não devem ir para o repositório público.
VOZES_LOCAIS = Path(__file__).resolve().parents[2] / "vozes.local.json"
_trava = threading.RLock()


def _ler() -> dict:
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(dados: dict) -> None:
    gravar_inteiro(ARQUIVO, json.dumps(dados, ensure_ascii=False, indent=2))


def atual() -> str:
    versao = os.environ.get("STARK_VERSAO", "stark")
    return versao if versao in VERSOES else "stark"


def nome(versao: str | None = None) -> str:
    versao = versao if versao in VERSOES else atual()
    return _ler().get("nomes", {}).get(versao) or VERSOES[versao]["nome"]


def jeito() -> str:
    versao = atual()
    return VERSOES[versao]["jeito"] + (REGRAS_DA_PARODIA if versao.endswith("droid") else "")


def identidade() -> str:
    """Vai no fim do prompt, depois da memória: ela fala do Stark como "o assistente do usuário", e sem isto os outros se apresentam como ele."""
    meu = nome()
    outros = ", ".join(nome(v) for v in VERSOES if v != atual())
    return (
        f" Quem você é: {meu}, um personagem próprio, e não uma versão, um modo ou uma fantasia de outro. {outros} são outros personagens do mesmo "
        f"aplicativo, e nenhum deles é você. O aplicativo se chama OpenStark: quando a memória ou uma conversa antiga fala do 'Stark' ou do "
        f"'assistente do usuário', trata do projeto ou de outro personagem, a não ser que você seja o Stark. Se o usuário chamar por {meu}, mesmo escrito um "
        f"pouco diferente ou separado, é com você: responda como {meu}, sem corrigir o nome. Se perguntarem quem você é, diga que é {meu}. "
        f"Se uma resposta anterior sua disse outra coisa, foi engano: não repita."
        f"{_como_fala()}"
    )


def _como_fala() -> str:
    """Fecha o prompt porque é o que o modelo mais segue; no meio das regras, todos acabavam falando igual."""
    vocabulario, exemplos = VERSOES[atual()]["falas"]
    tom = " ".join(f'"{e}"' for e in exemplos)
    return (
        f" Como você fala, em toda resposta: {vocabulario} Ponha pelo menos uma marca dessas em cada resposta, inclusive nas curtas e nas que trazem "
        f"dados, sem amontoar e sem repetir a da resposta anterior. Exemplos do tom (invente os seus, nunca copie estes nem os dados deles): {tom} "
        f"Só em assunto triste, grave ou de emergência você deixa isso de lado e fala simples."
    )


def listar() -> dict:
    nomes = _ler().get("nomes", {})
    return {
        "atual": atual(),
        "versoes": [{"id": v, "nome": nomes.get(v) or VERSOES[v]["nome"], "batizada": v == "stark" or v in nomes or VERSOES[v].get("batizada", False)} for v in VERSOES],
        "imagem": imagem() is not None,
    }


def _voz_em_uso() -> dict:
    em_uso = ler_configuracoes()
    return {campo: em_uso[campo] for campo in CAMPOS_DE_VOZ}


def _voz_local(versao: str) -> dict:
    try:
        ids = json.loads(VOZES_LOCAIS.read_text(encoding="utf-8"))
        return {"STARK_MOTOR_VOZ": "fish", "STARK_VOZ_FISH": ids[versao]}
    except (OSError, ValueError, KeyError, TypeError):
        return {}  # sem o arquivo, a versão usa a voz padrão do aplicativo


def _voz_padrao(versao: str, dados: dict) -> dict:
    base = {campo: CAMPOS[campo][0] for campo in CAMPOS_DE_VOZ}
    return {**base, **(dados.get("voz_stark", {}) if versao == "stark" else {**VERSOES[versao]["voz"], **_voz_local(versao)})}


def trocar(nova: str) -> None:
    """Guarda a voz da versão que sai e põe em uso a voz da que entra."""
    if nova not in VERSOES:
        raise ValueError(f"versão desconhecida: {nova}")
    with _trava:
        if nova == atual():
            return
        dados = _ler()
        dados.setdefault("vozes", {})[atual()] = _voz_em_uso()
        if atual() == "stark":
            dados.setdefault("voz_stark", _voz_em_uso())  # só na primeira troca: vira o padrão do Stark
        voz = {**_voz_padrao(nova, dados), **dados["vozes"].get(nova, {})}
        _guardar(dados)
        salvar_configuracoes({**voz, "STARK_VERSAO": nova})


def voz_padrao() -> None:
    """Devolve a versão em uso à voz com que ela veio."""
    with _trava:
        dados = _ler()
        if atual() == "stark" and "voz_stark" not in dados:
            return  # nunca trocou de versão: a voz em uso já é a do Stark
        salvar_configuracoes(_voz_padrao(atual(), dados))


def batizar(novo: str) -> None:
    novo = novo.strip()
    if not NOME_VALIDO.match(novo):
        raise ValueError("O nome precisa ter de 2 a 20 letras.")
    with _trava:
        dados = _ler()
        dados.setdefault("nomes", {})[atual()] = novo
        _guardar(dados)


# --- imagem no centro da energia ---------------------------------------------------

TIPOS_DE_IMAGEM = {".png": (b"\x89PNG",), ".jpg": (b"\xff\xd8\xff",), ".webp": (b"RIFF",)}


def imagem():
    for final in TIPOS_DE_IMAGEM:
        arquivo = PASTA_IMAGENS / f"{atual()}{final}"
        if arquivo.exists():
            return arquivo
    return None


def tirar_imagem() -> None:
    while arquivo := imagem():
        arquivo.unlink()


def guardar_imagem(conteudo: bytes) -> None:
    final = next((f for f, marcas in TIPOS_DE_IMAGEM.items() if conteudo.startswith(marcas)), None)
    if not final or (final == ".webp" and conteudo[8:12] != b"WEBP"):
        raise ValueError("Use uma imagem PNG, JPG ou WebP.")
    tirar_imagem()
    PASTA_IMAGENS.mkdir(parents=True, exist_ok=True)
    (PASTA_IMAGENS / f"{atual()}{final}").write_bytes(conteudo)


# --- atender pelo nome -------------------------------------------------------------


def _som(texto: str) -> str:
    """Escrita aproximada do som, porque o Whisper escreve nomes de vários jeitos ("k" ou "c", com ou sem "h")."""
    texto = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    for de, para in (("qu", "k"), ("c", "k"), ("q", "k"), ("w", "u"), ("y", "i"), ("z", "s"), ("h", "")):
        texto = texto.replace(de, para)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z]", "", texto))


def fim_do_chamado(texto: str, chamado: str) -> int | None:
    """Onde termina o nome dentro da fala, ou None se ninguém chamou."""
    alvo, tamanho = _som(chamado), len(chamado.split())
    palavras = list(re.finditer(r"\w+", texto))
    minimo = 0.8 if len(alvo) >= 5 else 1.0  # nome curto parece com muita palavra: só vale igual
    # nome comprido e inventado ("BolsoDroid") costuma sair do Whisper em duas palavras ("Bolso Droid")
    for quantas in (tamanho, tamanho + 1) if len(alvo) >= 8 else (tamanho,):
        for i in range(len(palavras) - quantas + 1):
            trecho = palavras[i:i + quantas]
            if SequenceMatcher(None, _som("".join(p.group() for p in trecho)), alvo).ratio() >= minimo:
                return trecho[-1].end()
    return None
