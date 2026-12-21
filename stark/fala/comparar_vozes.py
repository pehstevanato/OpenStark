"""Gera as MESMAS frases em cada voz e monta uma página para você ouvir lado a lado e escolher.

  uv run python -m stark.fala.comparar_vozes                  (Edge + Piper; XTTS se estiver instalado e aceito)
  uv run python -m stark.fala.comparar_vozes --motores edge piper
  uv run python -m stark.fala.comparar_vozes --xtts "Damien Black,Viktor Eka,ref:minha-voz.wav"
  uv run python -m stark.fala.comparar_vozes --motores fish --fish ID1,ID2   (Fish Audio, modelo gratuito; só se você pedir)
  uv run python -m stark.fala.comparar_vozes --abrir          (abre a página no navegador)

Os áudios ficam em  amostras/<motor>-<voz>/NN.wav  e a página em  amostras/index.html.
Mede, para cada voz, quanto tempo levou para gerar e o quanto isso é maior ou menor que a duração do áudio
(fator de tempo real: abaixo de 1 dá para falar ao vivo; acima de 1 o Stark vai demorar entre as frases).
"""

from __future__ import annotations

import argparse
import html
import json
import os
import time
import wave
import webbrowser
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from stark.fala import voz
from stark.fala.motores import xtts
from stark.nucleo.config import carregar_chaves

FRASES = (
    "Boa noite. Espero que esteja tudo funcionando perfeitamente.",
    "Pode deixar comigo. Já estou cuidando disso.",
    "Sério? Você realmente achou que eu não tinha previsto isso?",
    "Analisando os dados, encontrei algo interessante.",
    "Muito bem. Vamos resolver esse problema.",
)

EDGE_VOZES = ("pt-BR-AntonioNeural", "pt-BR-MacerioMultilingualNeural")
# Vozes masculinas que já vêm dentro do XTTS-v2. Só entram as que o modelo realmente tiver.
XTTS_CANDIDATAS = (
    "Damien Black",
    "Viktor Eka",
    "Ludvig Milivoj",
    "Marcos Rudaski",
    "Baldur Sanjin",
    "Craig Gutsy",
    "Andrew Chipper",
    "Gilberto Mathias",
)
PASTA_PADRAO = Path("amostras")


@contextmanager
def _ambiente(**valores: str):
    """Troca variáveis de ambiente só durante a geração de uma voz."""
    antes = {nome: os.environ.get(nome) for nome in valores}
    os.environ.update(valores)
    try:
        yield
    finally:
        for nome, valor in antes.items():
            if valor is None:
                os.environ.pop(nome, None)
            else:
                os.environ[nome] = valor


def _slug(texto: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in texto.lower()).strip("-")


def salvar_wav(caminho: Path, audio: np.ndarray, taxa: int) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(caminho), "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(taxa)
        arquivo.writeframes(pcm.tobytes())


def candidatas(
    motores: list[str], vozes_xtts: list[str] | None, vozes_fish: list[str] | None = None, estilos_fish: list[str] | None = None
) -> list[dict]:
    """Lista de vozes a testar: {motor, voz, ambiente, funcao}."""
    lista: list[dict] = []
    if "edge" in motores:
        for nome in EDGE_VOZES:
            lista.append({"motor": "edge", "voz": nome, "ambiente": {"STARK_VOZ": nome}, "funcao": voz.sintetizar_edge})
    if "piper" in motores:
        for nome in voz.VOZES_PIPER:
            lista.append({"motor": "piper", "voz": nome, "ambiente": {"STARK_VOZ_PIPER": nome}, "funcao": voz.sintetizar_piper})
    if "xtts" in motores:
        nomes = vozes_xtts or list(XTTS_CANDIDATAS)
        if not vozes_xtts and xtts.PASTA_REFERENCIAS.is_dir():  # gravações suas, se existirem
            nomes += [f"ref:{a.name}" for a in sorted(xtts.PASTA_REFERENCIAS.glob("*.wav"))]
        for nome in nomes:
            lista.append({"motor": "xtts", "voz": nome, "ambiente": {"STARK_VOZ_XTTS": nome}, "funcao": voz.sintetizar_xtts})
    if "fish" in motores:  # só quando você pede de propósito: cada frase é uma chamada à API
        for ref in vozes_fish or [voz.voz_fish_atual()]:
            for estilo in estilos_fish or [voz.estilo_fish()]:  # a mesma voz com jeitos de falar diferentes
                nome = (ref or "(voz padrão do Fish)") + (f" · {estilo}" if estilo else "")
                ambiente = {"STARK_VOZ_FISH": ref, "STARK_FISH_ESTILO": estilo}
                lista.append({"motor": "fish", "voz": nome, "ambiente": ambiente, "funcao": voz.sintetizar_fish})
    return lista


def gerar(candidata: dict, pasta: Path) -> dict:
    """Gera as frases de uma voz. Um erro vira resultado (não derruba a comparação)."""
    nome = f"{candidata['motor']}-{_slug(candidata['voz'])}"
    saida = {"motor": candidata["motor"], "voz": candidata["voz"], "pasta": nome, "frases": [], "erro": None}
    try:
        with _ambiente(**candidata["ambiente"]):
            for i, frase in enumerate(FRASES, 1):
                inicio = time.perf_counter()
                audio, taxa = candidata["funcao"](frase)
                gasto = time.perf_counter() - inicio
                duracao = len(audio) / taxa
                salvar_wav(pasta / nome / f"{i:02d}.wav", audio, taxa)
                saida["frases"].append({"arquivo": f"{nome}/{i:02d}.wav", "geracao_s": round(gasto, 2), "duracao_s": round(duracao, 2)})
    except Exception as erro:
        saida["erro"] = f"{type(erro).__name__}: {erro}"
    gasto_total = sum(f["geracao_s"] for f in saida["frases"])
    duracao_total = sum(f["duracao_s"] for f in saida["frases"])
    saida["fator_tempo_real"] = round(gasto_total / duracao_total, 2) if duracao_total else None
    return saida


def montar_pagina(resultados: list[dict], pasta: Path) -> Path:
    linhas = []
    for r in resultados:
        titulo = html.escape(f"{r['motor']} · {r['voz']}")
        if r["erro"]:
            linhas.append(f"<tr class='erro'><th>{titulo}</th><td colspan='{len(FRASES)}'>não gerou: {html.escape(r['erro'])}</td></tr>")
            continue
        fator = r["fator_tempo_real"]
        nota = "ao vivo" if fator is not None and fator < 1 else "mais lento que a fala"
        celulas = "".join(
            f"<td><audio controls preload='none' src='{html.escape(f['arquivo'])}'></audio>"
            f"<small>gerou em {f['geracao_s']} s ({f['duracao_s']} s de áudio)</small></td>"
            for f in r["frases"]
        )
        linhas.append(f"<tr><th>{titulo}<small>fator {fator} · {nota}</small></th>{celulas}</tr>")
    cabecalho = "".join(f"<th>{i}. {html.escape(f)}</th>" for i, f in enumerate(FRASES, 1))
    pagina = f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Vozes do Stark</title>
<style>body{{font:14px system-ui;background:#111;color:#eee;margin:24px}}table{{border-collapse:collapse}}
th,td{{border:1px solid #333;padding:8px;vertical-align:top;max-width:230px}}th small,td small{{display:block;color:#999;font-weight:400}}
tr.erro td{{color:#f88}}audio{{width:210px}}</style>
<h1>Vozes do Stark: as mesmas frases em cada voz</h1>
<p>Fator de tempo real = tempo para gerar ÷ duração do áudio. Abaixo de 1 o Stark fala ao vivo; acima, haverá pausa entre as frases.</p>
<table><tr><th>Voz</th>{cabecalho}</tr>{''.join(linhas)}</table></html>"""
    caminho = pasta / "index.html"
    caminho.write_text(pagina, encoding="utf-8")
    return caminho


def comparar(
    motores: list[str],
    pasta: Path = PASTA_PADRAO,
    vozes_xtts: list[str] | None = None,
    vozes_fish: list[str] | None = None,
    estilos_fish: list[str] | None = None,
) -> tuple[list[dict], Path]:
    pasta.mkdir(parents=True, exist_ok=True)
    resultados = []
    for candidata in candidatas(motores, vozes_xtts, vozes_fish, estilos_fish):
        print(f"[comparar] {candidata['motor']} · {candidata['voz']} ...", flush=True)
        r = gerar(candidata, pasta)
        print(f"           {'ERRO ' + r['erro'] if r['erro'] else 'fator de tempo real ' + str(r['fator_tempo_real'])}", flush=True)
        resultados.append(r)
    (pasta / "resultado.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    return resultados, montar_pagina(resultados, pasta)


def principal(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Gera as mesmas frases em cada voz para você ouvir.")
    ap.add_argument("--motores", nargs="+", choices=voz.MOTORES, default=None)
    ap.add_argument("--xtts", help='vozes do XTTS separadas por vírgula, ex.: "Damien Black,ref:minha-voz.wav"')
    ap.add_argument("--fish", help='reference_id das vozes do Fish Audio separados por vírgula (use com --motores fish)')
    ap.add_argument("--estilos", help='estilos de fala do Fish separados por ponto e vírgula, ex.: "confiante;debochado, rápido;calmo"')
    ap.add_argument("--pasta", type=Path, default=PASTA_PADRAO)
    ap.add_argument("--abrir", action="store_true")
    args = ap.parse_args(argv)
    carregar_chaves()  # lê ~/.stark/chaves.env (aceite da licença, vozes escolhidas)

    motores = args.motores or ["edge", "piper"] + (["xtts"] if voz.xtts_licenca_aceita() else [])
    if "xtts" in motores and not voz.xtts_licenca_aceita():
        print("[comparar] XTTS pulado: aceite a licença (CPML, só uso não comercial) nas configurações do Stark primeiro.")
        motores.remove("xtts")
    if "fish" in motores and not os.environ.get("FISH_API_KEY", "").strip():
        print("[comparar] Fish pulado: falta FISH_API_KEY no ~/.stark/chaves.env.")
        motores.remove("fish")
    vozes_fish = [v.strip() for v in args.fish.split(",") if v.strip()] if args.fish else None
    vozes_xtts = [v.strip() for v in args.xtts.split(",") if v.strip()] if args.xtts else None
    estilos = [e.strip() for e in args.estilos.split(";")] if args.estilos else None
    _, pagina = comparar(motores, args.pasta, vozes_xtts, vozes_fish, estilos)
    print(f"\nPronto. Abra: {pagina.resolve()}")
    if args.abrir:
        webbrowser.open(pagina.resolve().as_uri())


if __name__ == "__main__":
    principal()
