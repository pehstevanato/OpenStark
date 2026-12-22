"""Gravação segura: ou o arquivo novo entra inteiro, ou o antigo continua lá."""

from __future__ import annotations

import os
from pathlib import Path


def gravar_inteiro(arquivo: Path, texto: str) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_name(arquivo.name + ".tmp")
    temporario.write_text(texto, encoding="utf-8")
    os.replace(temporario, arquivo)
