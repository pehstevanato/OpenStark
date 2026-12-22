"""Ponto de entrada: `uv run stark` (com terminal) ou `Iniciar Stark.cmd` (só a janela)."""

from __future__ import annotations

import locale
import os
import sys
import threading
import time

from stark.nucleo.config import ARQUIVO_CHAVES, HOST, PASTA_STARK, PORTA, carregar_chaves
from stark.nucleo.instancia import garantir_instancia_unica


def preparar_saida() -> None:
    """Sem terminal (pythonw), as mensagens vão para ~/.stark/stark.log."""
    if sys.stdout is None or sys.stderr is None:
        PASTA_STARK.mkdir(exist_ok=True)
        log = open(PASTA_STARK / "stark.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log


def avisar_erro(texto: str) -> None:
    print(texto)
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, texto, "Stark: erro ao abrir", 0x10)


def identidade_no_windows() -> None:
    """Sem isso o Windows agrupa o Stark com o Python na barra de tarefas e mostra o ícone do Python."""
    if sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OpenStark.Stark")
        except Exception:
            pass


def avisar_instancia_aberta() -> None:
    import httpx

    try:
        httpx.post(f"http://{HOST}:{PORTA}/mostrar", timeout=2)
    except httpx.HTTPError:
        pass
    print("O Stark já está rodando. Trouxe a janela para frente.")


def resumo_da_manha(cerebro) -> None:
    """De manhã, na primeira abertura do dia, o Stark dá bom dia com o resumo (clima, agenda, lembretes, e-mails)."""
    from stark.nucleo.estado import estado
    from stark.ferramentas.resumo import deve_fazer_resumo_da_manha, marcar_resumo_feito

    if not deve_fazer_resumo_da_manha():
        return
    for _ in range(90):  # espera a voz ligar (o modelo de fala pode estar carregando)
        if estado.microfone or os.environ.get("STARK_VOZ_ATIVA", "1") == "0":
            break
        time.sleep(1)
    try:
        texto = cerebro.responder("Bom dia! Me dá o resumo da manhã.")
    except RuntimeError as erro:
        print(f"[resumo] não deu: {erro}")
        return
    marcar_resumo_feito()
    from stark.fala.assistente import falar_resposta

    falar_resposta(texto)


def main() -> None:
    preparar_saida()
    identidade_no_windows()
    try:
        locale.setlocale(locale.LC_TIME, "pt_BR.UTF-8" if sys.platform != "win32" else "Portuguese_Brazil")
    except locale.Error:
        pass  # sem o português instalado, os dias da semana ficam em inglês

    if not garantir_instancia_unica():
        avisar_instancia_aberta()
        sys.exit(0)

    if not carregar_chaves():
        print(f"Falta a chave da NVIDIA. Coloque NVIDIA_API_KEY=nvapi-... em:\n  {ARQUIVO_CHAVES}\ne rode de novo.")
        sys.exit(1)

    import uvicorn

    from stark.ferramentas.lembretes import obter_agenda
    from stark.servidor import app, cerebro

    cerebro.retomar()  # continua a conversa da última vez
    from stark.ferramentas.memoria import iniciar_sincronizacao

    iniciar_sincronizacao()  # memória dividida com o Claude (só se estiver configurada)
    obter_agenda().iniciar()  # vigia os lembretes em segundo plano
    threading.Thread(target=cerebro.escolher_modelo, name="stark-modelos", daemon=True).start()

    if os.environ.get("STARK_VOZ_ATIVA", "1") != "0":
        from stark.fala.assistente import iniciar_voz

        iniciar_voz(cerebro)  # chat e voz dividem o mesmo cérebro e a mesma memória
        from stark.fala.voz import preparar_voz_local

        threading.Thread(target=preparar_voz_local, name="stark-voz-local", daemon=True).start()

    servidor = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORTA, log_level="warning"))
    url = f"http://{HOST}:{PORTA}/"

    if os.environ.get("STARK_JANELA", "1") == "0":  # só servidor, como na fase 1
        print(f"Stark no ar (sem janela). Interface em {url}")
        servidor.run()
        return

    threading.Thread(target=servidor.run, name="stark-servidor", daemon=True).start()
    threading.Thread(target=resumo_da_manha, args=(cerebro,), name="stark-resumo", daemon=True).start()
    for _ in range(100):  # espera o servidor subir antes de abrir a janela
        if servidor.started:
            break
        time.sleep(0.1)

    print(f"Stark no ar. Interface em {url}")
    try:
        from stark.desktop.janela import abrir_janela

        abrir_janela(url, depurar=os.environ.get("STARK_DEBUG") == "1", escondida="--bandeja" in sys.argv[1:])
    except ImportError as erro:  # sem terminal (pythonw), o erro precisa aparecer numa janela
        avisar_erro(f"Falta instalar uma parte do Stark ({erro.name}).\n\nNa pasta do projeto, rode: uv sync")
        raise


if __name__ == "__main__":
    main()
