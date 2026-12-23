"""Configurações editáveis pela interface, salvas em ~/.stark/chaves.env."""

from __future__ import annotations

import os
import re

from stark.nucleo.config import ARQUIVO_CHAVES

# nome: (padrão, validação, vale na hora?)
CAMPOS = {
    "STARK_CIDADE": ("São Paulo", re.compile(r"^[\w .'-]{2,60}$"), True),
    "STARK_VOZ": ("pt-BR-AntonioNeural", re.compile(r"^[a-z]{2,3}-[A-Z]{2}-\w+Neural$"), True),
    "STARK_SENSIBILIDADE": ("0.01", re.compile(r"^0?\.\d{1,4}$"), True),
    "STARK_VOZ_ATIVA": ("1", re.compile(r"^[01]$"), False),
    "STARK_VERSAO": ("stark", re.compile(r"^[a-z]{2,20}$"), True),
    "STARK_VISUAL": ("nucleo", re.compile(r"^(nucleo|holograma)$"), True),
    "STARK_MOTOR_VOZ": ("edge", re.compile(r"^(edge|piper|xtts|fish)$"), True),
    "STARK_VOZ_PIPER": ("pt_BR-faber-medium", re.compile(r"^pt_BR-(faber|cadu|jeff)-medium$|^pt_BR-edresson-low$"), True),
    "STARK_VOZ_XTTS": ("Damien Black", re.compile(r"^[\w .'-]{2,60}$|^ref:[\w .'-]{1,60}\.wav$"), True),
    "STARK_VOZ_FISH": ("", re.compile(r"^[A-Za-z0-9_-]{0,64}$"), True),
    "STARK_NOME_VOZ": ("", re.compile(r"^[^<>\n]{0,30}$"), True),
    "STARK_FISH_ESTILO": ("", re.compile(r"^[^\[\]<>|\n]{0,80}$"), True),
    "STARK_FISH_TEMPERATURA": ("", re.compile(r"^$|^(0(\.\d{1,2})?|1(\.0{1,2})?)$"), True),
    "STARK_XTTS_LICENCA": ("0", re.compile(r"^[01]$"), True),
    "STARK_BOLINHA": ("1", re.compile(r"^[01]$"), True),
    "STARK_COR_BOLINHA": ("misto", re.compile(r"^(misto|dourado|vermelho)$"), True),
    "STARK_SOM": ("1", re.compile(r"^[01]$"), True),
    "STARK_INTERROMPER": ("1", re.compile(r"^[01]$"), True),
}


def ler_configuracoes() -> dict:
    return {nome: os.environ.get(nome, padrao) for nome, (padrao, _, _) in CAMPOS.items()}


def salvar_configuracoes(novas: dict) -> list[str]:
    """Valida, salva no arquivo e aplica. Devolve os campos que só valem ao reiniciar."""
    limpas = {}
    for nome, valor in novas.items():
        if nome not in CAMPOS:
            raise ValueError(f"configuração desconhecida: {nome}")
        valor = str(valor).strip()
        if not CAMPOS[nome][1].match(valor):
            raise ValueError(f"valor inválido para {nome}: {valor!r}")
        limpas[nome] = valor

    linhas = ARQUIVO_CHAVES.read_text(encoding="utf-8-sig").splitlines() if ARQUIVO_CHAVES.exists() else []
    pendentes = dict(limpas)
    for i, linha in enumerate(linhas):  # troca as linhas que já existem, mantém o resto do arquivo
        nome = linha.split("=", 1)[0].strip()
        if nome in pendentes and not linha.lstrip().startswith("#"):
            linhas[i] = f"{nome}={pendentes.pop(nome)}"
    linhas += [f"{nome}={valor}" for nome, valor in pendentes.items()]
    ARQUIVO_CHAVES.parent.mkdir(parents=True, exist_ok=True)  # pasta ~/.stark pode ainda não existir
    ARQUIVO_CHAVES.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    reiniciar = []
    for nome, valor in limpas.items():
        mudou = os.environ.get(nome, CAMPOS[nome][0]) != valor
        os.environ[nome] = valor
        if mudou and not CAMPOS[nome][2]:
            reiniciar.append(nome)
    return reiniciar
