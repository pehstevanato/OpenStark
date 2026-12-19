"""Ponto de entrada: `uv run stark`."""

from __future__ import annotations

import locale
import os
import sys

from .config import ARQUIVO_CHAVES, HOST, PORTA, carregar_chaves
from .instancia import garantir_instancia_unica


def main() -> None:
    try:
        locale.setlocale(locale.LC_TIME, "pt_BR.UTF-8" if sys.platform != "win32" else "Portuguese_Brazil")
    except locale.Error:
        pass  # sem o português instalado, os dias da semana ficam em inglês

    if not garantir_instancia_unica():
        print("O Stark já está rodando. Não vou abrir outro.")
        sys.exit(0)

    if not carregar_chaves():
        print(f"Falta a chave da NVIDIA. Coloque NVIDIA_API_KEY=nvapi-... em:\n  {ARQUIVO_CHAVES}\ne rode de novo.")
        sys.exit(1)

    import uvicorn

    from .lembretes import obter_agenda
    from .servidor import app, cerebro

    obter_agenda().iniciar()  # vigia os lembretes em segundo plano

    if os.environ.get("STARK_VOZ_ATIVA", "1") != "0":
        from .assistente import iniciar_voz

        iniciar_voz(cerebro)  # chat e voz dividem o mesmo cérebro e a mesma memória

    print(f"Stark no ar. Teste em http://{HOST}:{PORTA}/docs")
    uvicorn.run(app, host=HOST, port=PORTA, log_level="warning")


if __name__ == "__main__":
    main()
