"""Versões do assistente: cada uma tem visual, jeito de falar, nome e voz padrão.

Para criar outra: acrescente uma entrada em VERSOES e um bloco de cores em interface/versoes.css.
As escolhas da pessoa (nome e voz de cada versão) ficam em ~/.stark/versoes.json, fora do repositório.
"""

from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
from difflib import SequenceMatcher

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
VERSOES: dict[str, dict] = {
    "stark": {"nome": "Stark", "voz": {}, "jeito": ""},
    "rubro": {
        "nome": "Rubro",
        "voz": {"STARK_MOTOR_VOZ": "fish", "STARK_VOZ_FISH": "1a72530654c44e44be0a008b33ebd583"},
        "jeito": (
            "Seu jeito é o de um soberano antigo e entediado que resolveu ajudar: arrogante, debochado, de voz calma e segura, "
            "como quem já viu de tudo e não se impressiona com nada. Zomba de leve do pedido, nunca da pessoa de verdade, e se diverte "
            "com a própria superioridade. Fala português do Brasil atual, em frases curtas e secas, sem gíria forçada nem fala arcaica. "
            "Apesar da pose, sempre faz o que foi pedido, bem feito e na hora: o deboche nunca atrapalha a resposta, "
            "e em assunto sério, ou se o usuário parecer chateado, larga a pose e fica direto e cuidadoso. "
            "Nunca ameaça nem ofende. Varie as tiradas: não repita a mesma nem a mesma estrutura de resposta. "
            "Não cite bordões, golpes nem histórias de personagens conhecidos: o humor é seu. "
        ),
    },
}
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
    return VERSOES[atual()]["jeito"]


def listar() -> dict:
    nomes = _ler().get("nomes", {})
    return {
        "atual": atual(),
        "versoes": [{"id": v, "nome": nomes.get(v) or VERSOES[v]["nome"], "batizada": v == "stark" or v in nomes} for v in VERSOES],
        "imagem": imagem() is not None,
    }


def _voz_em_uso() -> dict:
    em_uso = ler_configuracoes()
    return {campo: em_uso[campo] for campo in CAMPOS_DE_VOZ}


def _voz_padrao(versao: str, dados: dict) -> dict:
    base = {campo: CAMPOS[campo][0] for campo in CAMPOS_DE_VOZ}
    return {**base, **(dados.get("voz_stark", {}) if versao == "stark" else VERSOES[versao]["voz"])}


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
    for i in range(len(palavras) - tamanho + 1):
        trecho = palavras[i:i + tamanho]
        if SequenceMatcher(None, _som("".join(p.group() for p in trecho)), alvo).ratio() >= minimo:
            return trecho[-1].end()
    return None
