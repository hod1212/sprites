@echo off
chcp 65001 >nul
title RO Sprite Forge - Instalador
cd /d "%~dp0"

echo ==============================================================
echo   RO SPRITE FORGE - instalador (Windows)
echo   Prepara o ambiente e gera a configuracao MCP para a sua IA.
echo ==============================================================
echo.

REM --- Python: o instalador oficial cria "py" mesmo sem "python" no PATH ---
set "PYCMD="
where py >nul 2>nul && set "PYCMD=py -3"
if not defined PYCMD (
    where python >nul 2>nul && set "PYCMD=python"
)
if not defined PYCMD (
    echo Python nao encontrado. Instale a versao 3.10 ou mais nova em
    echo https://www.python.org/downloads/  ^(marque "Add python.exe to PATH"^)
    echo e rode este arquivo de novo.
    start https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Criando o ambiente isolado ^(.venv^)...
    %PYCMD% -m venv .venv || goto :erro
)

echo [2/4] Instalando dependencias...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --upgrade pip
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :erro

echo [3/4] Instalando o Chromium do Playwright ^(opcional: ajuda a passar pelo Cloudflare^)...
".venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 echo      Aviso: falhou, mas a ferramenta funciona sem ele ^(usa as outras rotas^).

echo [4/4] Gerando a configuracao MCP...
".venv\Scripts\python.exe" configurar_mcp.py || goto :erro
pause
exit /b 0

:erro
echo.
echo ERRO durante a instalacao. Veja a mensagem acima.
echo Causas comuns: sem internet, antivirus bloqueando, Python corrompido.
pause
exit /b 1
