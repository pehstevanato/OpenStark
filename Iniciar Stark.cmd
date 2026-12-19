@echo off
rem Abre o Stark so com a janela (sem terminal). Se ja estiver aberto, traz a janela para frente.
cd /d "%~dp0"
rem Instala o que estiver faltando (rapido quando ja esta tudo instalado)
uv sync --quiet
if errorlevel 1 (
  echo.
  echo Nao consegui instalar as dependencias do Stark. Veja a mensagem acima.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m stark
