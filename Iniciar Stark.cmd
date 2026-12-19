@echo off
rem Abre o Stark so com a janela (sem terminal). Se ja estiver aberto, traz a janela para frente.
cd /d "%~dp0"
if not exist ".venv" uv sync
start "" ".venv\Scripts\pythonw.exe" -m stark
