"""Iniciar o Stark junto com o Windows (só na conta do usuário, sem precisar de administrador).

Grava uma entrada em HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run. No início do Windows o
Stark abre só na bandeja (`--bandeja`), sem janela por cima do que você estiver fazendo."""

from __future__ import annotations

import sys
from pathlib import Path

NO_WINDOWS = sys.platform == "win32"

CHAVE = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOME = "Stark"


def disponivel() -> bool:
    return NO_WINDOWS


def comando() -> str:
    """O que o Windows roda ao entrar: o Python do projeto, sem janela de terminal, direto na bandeja."""
    python = Path(sys.executable)
    sem_terminal = python.with_name("pythonw.exe")
    if python.name.lower() == "python.exe" and sem_terminal.exists():
        python = sem_terminal
    return f'"{python}" -m stark --bandeja'


def ativo() -> bool:
    if not disponivel():
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE) as chave:
            winreg.QueryValueEx(chave, NOME)
        return True
    except FileNotFoundError:
        return False


def definir(ligar: bool) -> None:
    if not disponivel():
        raise RuntimeError("iniciar com o computador só funciona no Windows")
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE, 0, winreg.KEY_SET_VALUE) as chave:
        if ligar:
            winreg.SetValueEx(chave, NOME, 0, winreg.REG_SZ, comando())
        else:
            try:
                winreg.DeleteValue(chave, NOME)
            except FileNotFoundError:
                pass  # já estava desligado
