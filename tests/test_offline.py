"""A interface não pode depender da internet: fontes, three.js e o modelo 3D vêm de dentro do projeto.
Precisa do Playwright; sem ele (ou sem navegador), o teste é pulado."""

from __future__ import annotations

import shutil
import socket
import threading
import time
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

INTERFACE = Path(__file__).resolve().parent.parent / "stark" / "interface"


def test_nenhum_arquivo_da_interface_aponta_para_a_internet():
    """Vale também onde não há navegador: procura endereço externo nos arquivos da tela."""
    achados = []
    for arquivo in INTERFACE.rglob("*"):
        if arquivo.suffix not in {".html", ".css", ".js"} or "vendor" in arquivo.parts:
            continue
        for numero, linha in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1):
            if "http://" in linha or "https://" in linha:
                if "w3.org" in linha or linha.lstrip().startswith(("//", "/*", "*")):
                    continue  # espaço de nomes do SVG e comentários
                achados.append(f"{arquivo.name}:{numero}")
    assert not achados, f"endereços externos na interface: {achados}"


@pytest.fixture(scope="module")
def endereco():
    import uvicorn

    from stark import servidor

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    web = uvicorn.Server(uvicorn.Config(servidor.app, host="127.0.0.1", port=porta, log_level="warning"))
    threading.Thread(target=web.run, daemon=True).start()
    while not web.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{porta}"
    web.should_exit = True


def _abrir(p):
    try:
        return p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    except Exception:
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        if not chrome:
            pytest.skip("sem navegador para testar")
        return p.chromium.launch(executable_path=chrome, args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])


def test_a_tela_e_o_holograma_carregam_sem_internet(endereco):
    externos, falhas = [], []
    with playwright.sync_playwright() as p:
        navegador = _abrir(p)
        pagina = navegador.new_page(viewport={"width": 1280, "height": 800})

        def so_local(rota):
            if rota.request.url.startswith(endereco) or rota.request.url.startswith(("data:", "blob:")):
                rota.continue_()
            else:
                externos.append(rota.request.url)
                rota.abort()

        pagina.route("**/*", so_local)
        pagina.on("requestfailed", lambda r: falhas.append(r.url))
        respostas = {}
        pagina.on("response", lambda r: respostas.__setitem__(r.url.rsplit("/", 1)[-1], r.status))
        erros = []
        pagina.on("pageerror", lambda e: erros.append(str(e)))
        pagina.goto(f"{endereco}/holograma/index.html")
        pagina.wait_for_timeout(5000)
        holograma = list(respostas.items())
        pagina.goto(f"{endereco}/index.html")
        pagina.wait_for_timeout(1500)
        pagina.evaluate("document.fonts.ready")
        fontes = set(pagina.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/['\"]/g, ''))"))
        navegador.close()
    assert not externos, f"a interface tentou usar a internet: {externos}"
    assert respostas.get("LeePerrySmith.glb") == 200, f"modelo 3D não carregou: {holograma}"
    assert respostas.get("three.module.js") == 200
    assert {"Inter", "Chakra Petch", "JetBrains Mono"} <= fontes, f"fontes que carregaram: {fontes}"
    assert not [e for e in erros if "three" in e.lower() or "import" in e.lower()], erros
