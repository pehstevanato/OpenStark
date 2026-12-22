"""Cria a memória central na sua conta Cloudflare (grátis): `Configurar memoria.cmd`.

Pode rodar de novo quando quiser: ele reaproveita o que já existe e não apaga nenhuma memória.
O que aconteceu fica em configurar-memoria-log.txt, na pasta do projeto, sem o token nem a chave.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import time
import traceback
import webbrowser
from datetime import datetime
from getpass import getpass
from pathlib import Path
from urllib.parse import quote

import httpx

from stark.nucleo.arquivos import gravar_inteiro
from stark.nucleo.config import ARQUIVO_CHAVES, carregar_chaves

API = "https://api.cloudflare.com/client/v4"
SEM_ENDERECO = 10007  # código da Cloudflare: a conta ainda não tem endereço workers.dev
NOME = "stark-memoria"  # do servidor e do banco
PASTA = Path(__file__).parent
ARQUIVO_LOG = PASTA.parent.parent / "configurar-memoria-log.txt"
PERMISSOES = [
    {"key": "workers_scripts", "type": "edit"},
    {"key": "d1", "type": "edit"},
    {"key": "account_settings", "type": "read"},
]
LINK_TOKEN = (
    "https://dash.cloudflare.com/profile/api-tokens?permissionGroupKeys="
    + quote(json.dumps(PERMISSOES, separators=(",", ":")), safe="")
    + "&accountId=%2A&zoneId=all&name=" + quote("Stark memoria")
)


class ErroCloudflare(Exception):
    def __init__(self, texto: str, codigos: tuple = ()) -> None:
        super().__init__(texto)
        self.codigos = codigos


def anotar(texto: str) -> None:
    """Só etapas e erros: nunca passe o token nem a chave para cá."""
    try:
        with ARQUIVO_LOG.open("a", encoding="utf-8") as log:
            log.write(f"{datetime.now():%d/%m/%Y %H:%M:%S} {texto}\n")
    except OSError:
        pass


def dizer(texto: str) -> None:
    print(texto)
    anotar(texto.strip())


class Cloudflare:
    def __init__(self, token: str, cliente: httpx.Client | None = None) -> None:
        self.cliente = cliente or httpx.Client(base_url=API, timeout=60)
        self.cliente.headers["Authorization"] = f"Bearer {token}"

    def pedir(self, metodo: str, caminho: str, **opcoes):
        try:
            r = self.cliente.request(metodo, caminho, **opcoes)
        except httpx.HTTPError as erro:
            raise ErroCloudflare(f"não consegui falar com a Cloudflare ({type(erro).__name__}). Confira a internet.") from erro
        try:
            corpo = r.json()
        except ValueError:
            corpo = {}
        if r.is_success and corpo.get("success"):
            return corpo["result"]
        erros = corpo.get("errors") or []
        motivos = "; ".join(f"{e.get('message')} (código {e.get('code')})" for e in erros)
        raise ErroCloudflare(f"{motivos or 'sem detalhes'} [HTTP {r.status_code} em {metodo} {caminho.split('?')[0]}]",
                             tuple(e.get("code") for e in erros))


def escolher_conta(cf: Cloudflare) -> str:
    contas = cf.pedir("GET", "/accounts")
    if len(contas) == 1:
        return contas[0]["id"]
    if not contas:
        print("\nO token funciona, mas não mostra a sua conta. Abra dash.cloudflare.com e copie da barra de endereço")
        print("o código de 32 letras e números que vem logo depois de dash.cloudflare.com/")
        while not re.fullmatch(r"[0-9a-f]{32}", conta := input("Código da conta: ").strip()):
            print("São exatamente 32 letras e números.")
        return conta
    for i, conta in enumerate(contas, 1):
        print(f"  {i}. {conta['name']}")
    while True:
        escolha = input("Qual conta usar? Número: ").strip()
        if escolha.isdigit() and 1 <= int(escolha) <= len(contas):
            return contas[int(escolha) - 1]["id"]


def criar_banco(cf: Cloudflare, conta: str) -> str:
    achados = cf.pedir("GET", f"/accounts/{conta}/d1/database", params={"name": NOME})
    banco = next((b for b in achados if b["name"] == NOME), None) or cf.pedir(
        "POST", f"/accounts/{conta}/d1/database", json={"name": NOME})
    esquema = (PASTA / "esquema.sql").read_text(encoding="utf-8")
    cf.pedir("POST", f"/accounts/{conta}/d1/database/{banco['uuid']}/query", json={"sql": esquema})
    return banco["uuid"]


def publicar(cf: Cloudflare, conta: str, banco: str, senha: str) -> str:
    """Publica o servidor e devolve o endereço dele."""
    dados = {
        "main_module": "memoria.js",
        "compatibility_date": "2026-12-01",
        "bindings": [
            {"type": "d1", "name": "DB", "id": banco},
            {"type": "secret_text", "name": "SENHA", "text": senha},
        ],
    }
    cf.pedir("PUT", f"/accounts/{conta}/workers/scripts/{NOME}", files={
        "metadata": (None, json.dumps(dados), "application/json"),
        "memoria.js": ("memoria.js", (PASTA / "memoria_worker.js").read_bytes(), "application/javascript+module"),
    })
    try:
        atual = cf.pedir("GET", f"/accounts/{conta}/workers/subdomain")
    except ErroCloudflare as erro:
        if SEM_ENDERECO not in erro.codigos:
            raise
        atual = None
    if not atual or not atual.get("subdomain"):  # conta nova: ainda não tem endereço workers.dev
        atual = cf.pedir("PUT", f"/accounts/{conta}/workers/subdomain", json={"subdomain": f"stark-{secrets.token_hex(4)}"})
    cf.pedir("POST", f"/accounts/{conta}/workers/scripts/{NOME}/subdomain", json={"enabled": True, "previews_enabled": False})
    return f"https://{NOME}.{atual['subdomain']}.workers.dev"


def guardar_chaves(url: str, senha: str) -> None:
    novas = {"STARK_MEMORIA_URL": url, "STARK_MEMORIA_SENHA": senha}
    linhas = ARQUIVO_CHAVES.read_text(encoding="utf-8-sig").splitlines() if ARQUIVO_CHAVES.exists() else []
    linhas = [l for l in linhas if l.split("=", 1)[0].strip() not in novas]
    gravar_inteiro(ARQUIVO_CHAVES, "\n".join([*linhas, *(f"{n}={v}" for n, v in novas.items())]) + "\n")
    os.environ.update(novas)


def esperar_no_ar(url: str, senha: str, tentativas: int = 40, pausa: float = 3) -> bool:
    """Um endereço workers.dev novo pode levar alguns minutos para funcionar."""
    for _ in range(tentativas):
        try:
            if httpx.get(f"{url}/api/memorias", headers={"Authorization": f"Bearer {senha}"}, timeout=10).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(pausa)
    return False


def copiar(texto: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        subprocess.run("clip", input=texto, text=True, check=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def colar() -> str:
    """O que está copiado no Windows. Colar numa janela preta falha à toa (o Ctrl+V às vezes não cola nada)."""
    if sys.platform != "win32":
        return ""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.decode("utf-8", "ignore").strip()


def parece_token(texto: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9_-]{35,120}", texto) is not None


def pedir_token() -> str:
    while True:
        input("\nCopiou o token? Volte aqui e aperte só Enter (não precisa colar)...")
        token = colar()
        if parece_token(token):
            print("Token lido.")
            return token
        dizer("\nO que está copiado não parece um token da Cloudflare.")
        print("Clique em copiar ao lado do token e aperte Enter aqui de novo,")
        # getwch devolve o próprio Ctrl+V como letra invisível: fica só o que pode fazer parte de um token
        token = re.sub(r"[^A-Za-z0-9_-]", "", getpass("ou cole com o botão direito (não aparece na tela) e aperte Enter: "))
        if parece_token(token):
            print("Token lido.")
            return token


def main() -> int:
    anotar("--- começou")
    try:
        return configurar()
    except (KeyboardInterrupt, EOFError):
        dizer("\nCancelado. Nada se perdeu: é só rodar de novo.")
    except Exception as erro:
        anotar("".join(traceback.format_tb(erro.__traceback__)) + type(erro).__name__)
        print(f"\nDeu um erro que eu não esperava ({type(erro).__name__}). Avise o Claude: os detalhes estão em {ARQUIVO_LOG.name}.")
    return 1


def configurar() -> int:
    carregar_chaves()
    print("Memória central do Stark e do Claude\n" + "=" * 36)
    print("\n1. Vou abrir a Cloudflare numa página que já vem preenchida.")
    print("   Confira se tem Workers Scripts (Edit), D1 (Edit) e Account Settings (Read),")
    print("   e crie o token. Não mude mais nada.")
    print("2. Copie o token que aparecer (ele só aparece uma vez) e volte aqui.")
    print("   Não mande esse token para ninguém, nem no chat.\n")
    input("Aperte Enter para abrir a página...")
    webbrowser.open(LINK_TOKEN)
    print(f"\nSe não abriu, copie este endereço:\n{LINK_TOKEN}\n")
    senha = os.environ.get("STARK_MEMORIA_SENHA") or secrets.token_urlsafe(32)
    while True:
        try:
            cf = Cloudflare(pedir_token())
            dizer("\nProcurando a sua conta...")
            conta = escolher_conta(cf)
            dizer("Criando o banco de memórias...")
            banco = criar_banco(cf, conta)
            dizer("Publicando o servidor...")
            url = publicar(cf, conta, banco, senha)
            break
        except ErroCloudflare as erro:
            dizer(f"\nNão deu certo: {erro}")
            print("Avise o Claude. Para tentar de novo agora, copie um token novo; para sair, feche a janela.")
    guardar_chaves(url, senha)

    dizer("Esperando entrar no ar (pode levar uns minutos)...")
    if esperar_no_ar(url, senha):
        from stark.ferramentas import memoria

        try:
            memoria.sincronizar()
            dizer(f"Pronto: {len(memoria.carregar())} memória(s) na central.")
        except (httpx.HTTPError, OSError, ValueError, KeyError) as erro:
            dizer(f"O servidor está no ar, mas o primeiro envio falhou ({type(erro).__name__}). O Stark tenta de novo sozinho.")
    else:
        dizer("O servidor foi publicado, mas ainda não respondeu. O Stark continua tentando sozinho.")

    print("\n" + "=" * 36 + "\nAGORA NO CLAUDE: Configurações > Conectores > Adicionar conector personalizado\n")
    print(f"  Endereço:          {url}/mcp")
    print("  Forma de entrar:   Chave de API (API key), enviada como Authorization: Bearer")
    print(f"  Chave:             {senha}")
    if copiar(f"{url}/mcp"):
        print("\nO endereço já está copiado: é só colar.")
    print("\nEssa chave abre a sua memória: cole só no Claude. Ela também ficou em ~/.stark/chaves.env.")
    print("Feche e abra o Stark para ele começar a usar a memória central.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
