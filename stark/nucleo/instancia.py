"""Garante que só exista um Stark rodando por vez.

No Windows usa um mutex com nome: o sistema avisa se outro processo já criou
um com o mesmo nome. Em outros sistemas, trava um arquivo.
"""

from __future__ import annotations

import sys

from stark.nucleo.config import PASTA_STARK

NOME_TRAVA = "Local\\OpenStark"
ERRO_JA_EXISTE = 183  # ERROR_ALREADY_EXISTS do Windows

_trava = None  # fica guardada enquanto o processo vive; o sistema solta ao fechar


def garantir_instancia_unica() -> bool:
    """Devolve True se este é o único Stark; False se já tem outro aberto."""
    global _trava
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE

        alca = kernel32.CreateMutexW(None, False, NOME_TRAVA)
        if ctypes.get_last_error() == ERRO_JA_EXISTE:
            kernel32.CloseHandle(alca)
            return False
        _trava = alca
        return True

    import fcntl

    PASTA_STARK.mkdir(exist_ok=True)
    arquivo = open(PASTA_STARK / "stark.lock", "w")
    try:
        fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        arquivo.close()
        return False
    _trava = arquivo
    return True
