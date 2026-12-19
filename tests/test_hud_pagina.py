"""A página do HUD de verdade num navegador: carrega sem erro e manda o formato dos painéis.
Precisa do Playwright (pip install playwright && playwright install chromium); sem ele, o teste é pulado."""

from __future__ import annotations

import json
import socket
import threading
import time

import pytest

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def endereco():
    import uvicorn

    from stark import servidor

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    servidor.cerebro._registrar("voce", "Vai chover?")
    servidor.cerebro._registrar("stark", "Não hoje, chefe.")
    servidor_web = uvicorn.Server(uvicorn.Config(servidor.app, host="127.0.0.1", port=porta, log_level="warning"))
    threading.Thread(target=servidor_web.run, daemon=True).start()
    while not servidor_web.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{porta}"
    servidor_web.should_exit = True


def test_chat_e_microfone_do_hud(endereco):
    with playwright.sync_playwright() as p:
        try:
            navegador = p.chromium.launch()
        except Exception as erro:
            pytest.skip(f"sem Chromium do Playwright: {erro}")
        pagina = navegador.new_page(viewport={"width": 1920, "height": 1080})
        enviados = []

        def responder(rota):
            enviados.append((rota.request.url.rsplit("/", 1)[-1], json.loads(rota.request.post_data)))
            rota.fulfill(json={"resposta": "ok"} if "conversar" in rota.request.url else {"mudo": True})

        pagina.route("**/conversar", responder)
        pagina.route("**/microfone", responder)
        pagina.goto(f"{endereco}/hud.html")
        pagina.wait_for_timeout(800)
        pagina.fill("#msg", "que horas são?")
        pagina.press("#msg", "Enter")
        pagina.click("#btn-mudo")
        pagina.wait_for_timeout(500)
        navegador.close()
    assert ("conversar", {"mensagem": "que horas são?"}) in enviados
    assert any(nome == "microfone" for nome, _ in enviados)


@pytest.mark.parametrize("largura,altura", [(1920, 1080), (1366, 768), (2560, 1440)])
def test_hud_manda_paineis_dentro_da_tela(endereco, largura, altura):
    with playwright.sync_playwright() as p:
        try:
            navegador = p.chromium.launch()
        except Exception as erro:  # Chromium do Playwright não instalado
            pytest.skip(f"sem Chromium do Playwright: {erro}")
        pagina = navegador.new_page(viewport={"width": largura, "height": altura})
        erros, recortes = [], []
        pagina.on("pageerror", lambda e: erros.append(str(e)))
        pagina.on("request", lambda r: recortes.append(r.post_data) if r.url.endswith("/hud/recorte") else None)
        pagina.goto(f"{endereco}/hud.html")
        pagina.wait_for_timeout(3000)
        posicoes = {
            nome: pagina.locator(seletor).bounding_box()
            for nome, seletor in {"sistema": ".sistema", "holograma": ".humanoide", "direita": ".direita",
                                  "telemetria": ".medidores", "comando": ".comando", "chat": "#msg", "mudo": "#btn-mudo"}.items()
        }
        navegador.close()
    c = posicoes
    assert c["sistema"]["x"] < largura / 4 and c["sistema"]["y"] < altura / 4, "sistema: canto superior esquerdo"
    meio_holo = c["holograma"]["y"] + c["holograma"]["height"] / 2
    assert c["holograma"]["x"] < largura / 4 and abs(meio_holo - altura / 2) < 5, "holograma: centralizado na esquerda"
    assert c["direita"]["x"] > largura * 3 / 4 - 120 and c["direita"]["y"] < altura / 4, "clima/agenda/lembretes: canto superior direito"
    assert c["telemetria"]["x"] > largura / 2 and c["telemetria"]["y"] + c["telemetria"]["height"] > altura * 3 / 4, "telemetria: canto inferior direito"
    assert c["comando"]["x"] < largura / 4 and c["comando"]["y"] > altura / 2, "chat e microfone: canto inferior esquerdo"
    assert c["chat"]["width"] > 150 and c["mudo"]["width"] > 20
    caixas = [c["sistema"], c["holograma"], c["direita"], c["telemetria"], c["comando"]]
    for i, a in enumerate(caixas):
        for b in caixas[i + 1:]:
            sobrepoe = a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"] and a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]
            assert not sobrepoe, f"painéis sobrepostos em {largura}x{altura}: {a} {b}"
    assert not erros, erros
    assert recortes, "o HUD não mandou o formato dos painéis"
    paineis = json.loads(recortes[-1])["retangulos"]
    assert len(paineis) >= 12
    for x, y, w, h in paineis:
        assert x >= -2 and y >= -2 and x + w <= largura + 2 and y + h <= altura + 2, (x, y, w, h)
    area = sum(w * h for _, _, w, h in paineis) / (largura * altura)
    assert area < 0.5, f"o HUD cobre {area:.0%} da tela; o meio tem que ficar livre"
    centro = (largura / 2, altura / 2)
    assert not any(x <= centro[0] <= x + w and y <= centro[1] <= y + h for x, y, w, h in paineis), "o centro da tela tem que ficar livre"
