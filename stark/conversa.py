"""Chat pelo terminal, para testar o Stark: `uv run python -m stark.conversa`."""

from __future__ import annotations

import httpx

from stark.nucleo.config import HOST, PORTA


def conversar_no_terminal() -> None:
    url = f"http://{HOST}:{PORTA}"
    print("Converse com o Stark. 'sair' para fechar, 'esquecer' para limpar a conversa.\n")
    with httpx.Client(base_url=url, timeout=90) as cliente:
        while True:
            try:
                mensagem = input("Você: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not mensagem:
                continue
            if mensagem.lower() == "sair":
                break
            if mensagem.lower() == "esquecer":
                cliente.post("/esquecer")
                print("(conversa apagada)\n")
                continue
            try:
                resposta = cliente.post("/conversar", json={"mensagem": mensagem})
            except httpx.ConnectError:
                print("O Stark não está rodando. Abra com 'uv run stark' primeiro.\n")
                continue
            if resposta.status_code == 200:
                print(f"Stark: {resposta.json()['resposta']}\n")
            else:
                print(f"Erro: {resposta.json().get('detail', resposta.text)}\n")


if __name__ == "__main__":
    conversar_no_terminal()
