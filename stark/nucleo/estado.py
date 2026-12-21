"""Estado do Stark ao vivo, que a interface consulta: modo do núcleo, latência, versão da conversa."""

from __future__ import annotations

import os
import time

MODOS = ("parado", "ouvindo", "pensando", "falando")


class Estado:
    def __init__(self) -> None:
        self.modo = "parado"  # parado = voz desligada e nada acontecendo
        self.microfone = False  # voz ligada e microfone funcionando
        self.mudo = False  # silenciado pelo botão: o microfone não escuta nada
        self.captando = False  # alguém está falando e o ouvido está captando (até acabar de transcrever)
        self.som = os.environ.get("STARK_SOM", "1") != "0"  # desligado: responde só por texto
        self.inicio = time.time()
        self.latencia: float | None = None
        self.ignorado = ""  # última fala ouvida sem "Stark" (a tela mostra uma dica)
        self.ignorado_em = 0.0
        self.hud = False  # modo overlay ligado
        self.versao_conversa = 0  # muda a cada mensagem nova; a interface só recarrega quando muda

    def definir_modo(self, modo: str) -> None:
        if modo in MODOS:
            self.modo = modo


estado = Estado()
