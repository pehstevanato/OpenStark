@echo off
rem Abre o Stark. Se ele ja estiver rodando, so avisa e fecha.
cd /d "%~dp0"
uv run stark
pause
