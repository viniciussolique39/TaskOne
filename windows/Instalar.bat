@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Gerenciar.ps1" -Acao Instalar %*
exit /b %errorlevel%
