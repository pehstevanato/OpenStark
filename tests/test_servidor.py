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
