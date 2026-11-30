@echo off
if exist "%~dp0..\TaskOne.url" (
    start "" "%~dp0..\TaskOne.url"
    exit /b 0
)
echo Execute Instalar.bat primeiro para criar o atalho.
pause
exit /b 1
