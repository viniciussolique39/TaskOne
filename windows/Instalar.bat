@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Gerenciar.ps1" -Acao Instalar %*
set "taskone_exit=%errorlevel%"
if "%taskone_exit%"=="0" start "" "%~dp0..\TaskOne.url"
if not "%taskone_exit%"=="0" echo TaskOne: falha no script. Codigo %taskone_exit%.
if not "%taskone_exit%"=="0" pause
exit /b %taskone_exit%
