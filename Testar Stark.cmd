@echo off
rem Roda todos os testes do Stark, inclusive os do Windows e os ao vivo na NVIDIA (gastam poucos pedidos).
rem O resultado fica em testes-resultado.txt.
cd /d "%~dp0"
uv sync --quiet
set STARK_TESTES_AO_VIVO=1
set PYTHONUTF8=1
uv run pytest -v -rs > testes-resultado.txt 2>&1
type testes-resultado.txt
echo.
echo Resultado salvo em testes-resultado.txt
pause
