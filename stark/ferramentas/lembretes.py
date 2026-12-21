"""Lembretes do Stark: guarda em ~/.stark/lembretes.json e avisa na hora certa."""

from __future__ import annotations

import json
import sys
import threading
import time
from datetime import datetime
from typing import Callable

from stark.nucleo.config import PASTA_STARK

ARQUIVO_LEMBRETES = PASTA_STARK / "lembretes.json"
INTERVALO_VERIFICACAO = 10  # segundos

# O ciclo de voz preenche isto para os lembretes serem falados (sem o Stark se ouvir).
falar_em_voz: Callable[[str], None] | None = None


def avisar(texto: str) -> None:
    """Avisa no terminal, numa janela do Windows e, se a voz estiver ligada, falando."""
    print(f"\n[lembrete] {texto}")
    if sys.platform == "win32":
        import ctypes

        janela = lambda: ctypes.windll.user32.MessageBoxW(0, texto, "Stark: lembrete", 0x40 | 0x40000)
        threading.Thread(target=janela, daemon=True).start()
    if falar_em_voz:
        falar_em_voz(f"Lembrete: {texto}")


class Agenda:
    def __init__(self, ao_vencer: Callable[[str], None] = avisar) -> None:
        self.ao_vencer = ao_vencer
        self._trava = threading.Lock()
        self.itens: list[dict] = self._carregar()
        self._vigiando = False

    def _carregar(self) -> list[dict]:
        try:
            return json.loads(ARQUIVO_LEMBRETES.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

    def _salvar(self) -> None:
        PASTA_STARK.mkdir(exist_ok=True)
        ARQUIVO_LEMBRETES.write_text(json.dumps(self.itens, ensure_ascii=False, indent=2), encoding="utf-8")

    def criar(self, texto: str, quando: datetime) -> dict:
        with self._trava:
            novo_id = max((i["id"] for i in self.itens), default=0) + 1
            item = {"id": novo_id, "texto": texto, "quando": quando.isoformat(timespec="minutes")}
            self.itens.append(item)
            self._salvar()
            return item

    def listar(self) -> list[dict]:
        with self._trava:
            return sorted(self.itens, key=lambda i: i["quando"])

    def cancelar(self, id_lembrete: int) -> bool:
        with self._trava:
            antes = len(self.itens)
            self.itens = [i for i in self.itens if i["id"] != id_lembrete]
            if len(self.itens) == antes:
                return False
            self._salvar()
            return True

    def verificar(self, agora: datetime | None = None) -> list[dict]:
        """Tira da lista e devolve os lembretes que já venceram."""
        agora = agora or datetime.now()
        with self._trava:
            vencidos = [i for i in self.itens if datetime.fromisoformat(i["quando"]) <= agora]
            if vencidos:
                self.itens = [i for i in self.itens if i not in vencidos]
                self._salvar()
        return vencidos

    def iniciar(self) -> None:
        """Vigia os lembretes em segundo plano."""
        if self._vigiando:
            return
        self._vigiando = True

        def vigiar() -> None:
            while True:
                for item in self.verificar():
                    self.ao_vencer(item["texto"])
                time.sleep(INTERVALO_VERIFICACAO)

        threading.Thread(target=vigiar, name="stark-lembretes", daemon=True).start()


_agenda: Agenda | None = None


def obter_agenda() -> Agenda:
    global _agenda
    if _agenda is None:
        _agenda = Agenda()
    return _agenda
