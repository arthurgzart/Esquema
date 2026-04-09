@echo off
title JARVIS Launcher
echo.
echo  Iniciando JARVIS em modo app...
echo.

cd /d "%~dp0"

:: Iniciar backend
start "JARVIS Backend" /min cmd /k ".venv\Scripts\activate && python server.py"

:: Esperar backend
timeout /t 4 /nobreak >nul

:: Iniciar frontend
start "JARVIS Frontend" /min cmd /k "cd frontend && npm run dev"

:: Esperar frontend
timeout /t 5 /nobreak >nul

:: Abrir Chrome em modo app (sem barra de endereço, sem guias)
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --app=http://localhost:5173 --window-size=1200,800 --window-position=center

echo.
echo  JARVIS rodando em modo app!
echo  Feche esta janela quando quiser parar.
echo.
pause
