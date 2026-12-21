@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Gerando as mesmas frases em cada voz. Pode demorar alguns minutos...
uv run python -m stark.fala.comparar_vozes --abrir
pause
