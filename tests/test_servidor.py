"""Servidor local: as rotas que a janela e o HUD consultam."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from stark import servidor


@pytest.fixture
def cliente():
    return TestClient(servidor.app)


def test_estado_e_telemetria(cliente):
    e = cliente.get("/estado").json()
    assert {"modo", "mudo", "modelo", "ferramentas"} <= e.keys()
    t = cliente.get("/telemetria").json()
    assert {"cpu", "memoria_usada", "rede", "uso", "bateria_pc"} <= t.keys()
    assert 0 <= t["uso"]["bateria"] <= 100


def test_paginas_da_interface_existem(cliente):
    for caminho in ("/", "/hud.html", "/hud.js", "/hud.css", "/holograma/index.html", "/app.js"):
        assert cliente.get(caminho).status_code == 200, caminho


def test_recorte_do_hud_converte_para_pixels_da_tela(cliente, monkeypatch):
    recebidos = []
    monkeypatch.setattr(servidor, "ao_recortar_hud", recebidos.append)
    cliente.post("/hud/recorte", json={"escala": 1.5, "retangulos": [[10, 20, 100, 50]]})
    assert recebidos == [[(15, 30, 150, 75)]]


def test_agenda_sem_configuracao(cliente):
    assert cliente.get("/agenda").json() == {"configurada": False, "eventos": []}


def test_conversa_recente(cliente):
    servidor.cerebro._registrar("voce", "Vai chover?")
    servidor.cerebro._registrar("stark", "Não hoje, chefe.")
    m = cliente.get("/conversa_recente").json()["mensagens"]
    assert [x["autor"] for x in m] == ["voce", "stark"]


def test_versao_igual_em_todo_lugar():
    import re
    from pathlib import Path

    from stark import __version__

    raiz = Path(__file__).resolve().parent.parent
    pyproject = re.search(r'^version = "(.+)"', (raiz / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    assert pyproject == __version__
    assert f"v{__version__.rsplit('.', 1)[0]}<" in (raiz / "stark/interface/index.html").read_text(encoding="utf-8")
    assert f"## v{__version__}" in (raiz / "CHANGELOG.md").read_text(encoding="utf-8")


def test_versao_da_tela_acompanha_a_do_pacote():
    """A tela mostra v<maior>.<menor>; ela não pode ficar para trás quando a versão sobe."""
    from pathlib import Path

    from stark import __version__

    maior_menor = ".".join(__version__.split(".")[:2])
    html = (Path(servidor.__file__).parent / "interface" / "index.html").read_text(encoding="utf-8")
    assert f"v{maior_menor}<" in html, f"index.html precisa mostrar v{maior_menor}"
    projeto = (Path(servidor.__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{__version__}"' in projeto, "pyproject.toml e stark/__init__.py com versões diferentes"
