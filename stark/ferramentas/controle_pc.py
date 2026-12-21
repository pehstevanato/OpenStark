"""Controle do PC: travar a tela, brilho, desligar/reiniciar/suspender e fechar programas.

Ações que encerram coisas pedem confirmação: na primeira chamada a ferramenta só pede o "sim" do usuário.
"""

from __future__ import annotations

import subprocess
import sys

from stark.ferramentas.base import ferramenta, sem_acentos

SEM_JANELA = 0x08000000  # CREATE_NO_WINDOW: não pisca terminal


def no_windows() -> bool:
    return sys.platform == "win32"


@ferramenta("Trava a tela do Windows (como Win+L).")
def bloquear_tela() -> str:
    if not no_windows():
        return "Só funciona no Windows."
    import ctypes

    ctypes.windll.user32.LockWorkStation()
    return "Tela travada."


@ferramenta(
    "Ajusta o brilho da tela (funciona em notebooks; monitores externos geralmente não aceitam).",
    nivel=("integer", "Brilho de 0 a 100", True),
)
def ajustar_brilho(nivel: int) -> str:
    if not no_windows():
        return "Só funciona no Windows."
    nivel = max(0, min(int(nivel), 100))
    comando = f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods).WmiSetBrightness(1,{nivel})"
    resultado = subprocess.run(["powershell", "-NoProfile", "-Command", comando], capture_output=True, text=True,
                               creationflags=SEM_JANELA, timeout=15)
    if resultado.returncode != 0 or "Error" in resultado.stderr:
        return "Este monitor não aceita ajuste de brilho pelo Windows (é comum em monitores externos)."
    return f"Brilho em {nivel}%."


@ferramenta(
    "Desliga, reinicia ou suspende o PC. PRIMEIRO pergunte ao usuário; só chame com confirmado=true depois de um sim claro. "
    "Desligar e reiniciar esperam 60 segundos e podem ser cancelados.",
    acao=("string", "desligar, reiniciar ou suspender", True),
    confirmado=("boolean", "true somente se o usuário já disse sim nesta conversa", False),
)
def energia_do_pc(acao: str, confirmado: bool = False) -> str:
    acao = sem_acentos(acao.lower().strip())
    if acao not in ("desligar", "reiniciar", "suspender"):
        return f"Ação desconhecida: {acao}."
    if not confirmado:
        return f"Confirmação pendente: pergunte ao usuário se pode {acao} o PC e só repita com confirmado=true após um sim."
    if not no_windows():
        return "Só funciona no Windows."
    if acao == "suspender":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=SEM_JANELA)
        return "Suspendendo o PC."
    bandeira = "/s" if acao == "desligar" else "/r"
    subprocess.run(["shutdown", bandeira, "/t", "60"], creationflags=SEM_JANELA)
    return f"O PC vai {acao} em 60 segundos. Para cancelar, é só pedir."


@ferramenta("Cancela um desligamento ou reinício agendado.")
def cancelar_desligamento() -> str:
    if not no_windows():
        return "Só funciona no Windows."
    resultado = subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=SEM_JANELA)
    return "Desligamento cancelado." if resultado.returncode == 0 else "Não havia desligamento agendado."


@ferramenta(
    "Fecha um programa aberto pelo nome (ex.: Spotify, Chrome). PRIMEIRO pergunte ao usuário; "
    "só chame com confirmado=true depois de um sim claro.",
    nome=("string", "Nome do programa", True),
    confirmado=("boolean", "true somente se o usuário já disse sim nesta conversa", False),
)
def fechar_programa(nome: str, confirmado: bool = False) -> str:
    import psutil

    procurado = sem_acentos(nome.lower()).replace(" ", "").removesuffix(".exe")
    if procurado in ("python", "pythonw", "stark"):
        return "Não posso me fechar por aqui. Use Sair no ícone perto do relógio."
    processos = [p for p in psutil.process_iter(["name"])
                 if procurado in sem_acentos((p.info["name"] or "").lower()).replace(" ", "")]
    if not processos:
        return f"Não achei nenhum programa aberto chamado {nome}."
    nomes = sorted({p.info["name"] for p in processos})
    if not confirmado:
        return f"Confirmação pendente: vou fechar {', '.join(nomes)}. Pergunte ao usuário e repita com confirmado=true após um sim."
    for p in processos:
        try:
            p.terminate()  # pede para fechar (como clicar no X), sem forçar
        except psutil.Error:
            pass
    return f"Fechei {', '.join(nomes)}."


@ferramenta(
    "Liga ou desliga o modo overlay: o HUD transparente do Stark por cima da tela inteira (o atalho é Ctrl+Alt+H). "
    "Use para 'ativa o HUD', 'modo overlay', 'modo capacete', 'tira o HUD'.",
    ligar=("boolean", "true liga, false desliga", True),
)
def modo_overlay(ligar: bool) -> str:
    from stark.desktop import janela

    if janela.janela is None:
        return "A janela do Stark não está aberta, então não dá para ligar o HUD."
    return janela.definir_hud(bool(ligar))
