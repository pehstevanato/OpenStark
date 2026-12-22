@echo off
rem Cria a memoria central (dividida com o Claude) na sua conta Cloudflare. Pode rodar de novo sem perder nada.
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
uv sync --quiet
if errorlevel 1 goto fim
uv run python -m stark.nuvem.instalar
:fim
echo.
pause
