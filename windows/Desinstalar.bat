@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title Desinstalador do TaskOne

rem ==========================================================================
rem  TaskOne - Desinstalar.bat
rem  Remove a aplicacao. Os dados pessoais sao PRESERVADOS por padrao.
rem  Idempotente: trata instalacoes incompletas.
rem ==========================================================================

set "SERVICE_ID=TaskOne"
set "APP_DIR=%ProgramFiles%\TaskOne"
set "DATA_DIR=%ProgramData%\TaskOne"
set "FW_RULE=TaskOne (rede privada)"
set "TEMP_LOG=%TEMP%\TaskOne-desinstalacao.log"

rem O script nao pode apagar a pasta de onde esta sendo executado:
rem copia-se para a pasta temporaria e reinicia a partir de la.
if /I "%~dp0"=="%APP_DIR%\" (
    copy /Y "%~f0" "%TEMP%\TaskOne-Desinstalar.bat" >nul
    "%TEMP%\TaskOne-Desinstalar.bat"
    exit /b
)

rem --- 1. Permissoes administrativas -----------------------------------------------
net session >nul 2>&1
if errorlevel 1 (
    echo [ERRO] Execute este arquivo como Administrador.
    pause
    exit /b 1
)

rem --- 2. Identifica a instalacao -----------------------------------------------------
set "FOUND=0"
sc query "%SERVICE_ID%" >nul 2>&1 && set "FOUND=1"
if exist "%APP_DIR%" set "FOUND=1"
if "%FOUND%"=="0" (
    echo Nenhuma instalacao do TaskOne foi encontrada.
)

rem --- 3. Backup consistente antes de remover ---------------------------------------------
if exist "%DATA_DIR%\database\taskone.db" if exist "%APP_DIR%\TaskOne.exe" (
    echo Criando backup de seguranca...
    set "TASKONE_DATA_DIR=%DATA_DIR%"
    "%APP_DIR%\TaskOne.exe" --backup pre_uninstall >"%TEMP_LOG%" 2>&1
    if errorlevel 1 (
        echo [AVISO] Nao foi possivel criar o backup. Deseja continuar mesmo assim?
        choice /C SN /M "Continuar"
        if errorlevel 2 exit /b 2
    )
)

rem --- 4/5. Para e remove o servico ---------------------------------------------------------
sc query "%SERVICE_ID%" >nul 2>&1
if not errorlevel 1 (
    echo Parando o servico...
    if exist "%APP_DIR%\TaskOneService.exe" (
        "%APP_DIR%\TaskOneService.exe" stop >>"%TEMP_LOG%" 2>&1
        "%APP_DIR%\TaskOneService.exe" uninstall >>"%TEMP_LOG%" 2>&1
    ) else (
        sc stop "%SERVICE_ID%" >nul 2>&1
        sc delete "%SERVICE_ID%" >nul 2>&1
    )
    timeout /t 3 /nobreak >nul
)
taskkill /IM TaskOneAgent.exe /F >nul 2>&1
taskkill /IM TaskOne.exe /F >nul 2>&1
reg delete "HKLM\Software\Microsoft\Windows\CurrentVersion\Run" /v TaskOneAgent /f >nul 2>&1

rem --- 6. Firewall ---------------------------------------------------------------------------------
netsh advfirewall firewall delete rule name="%FW_RULE%" >nul 2>&1

rem --- 7. Arquivos da aplicacao (copia o desinstalador para fora antes) -------------------------------------
if exist "%APP_DIR%" (
    echo Removendo arquivos da aplicacao...
    rmdir /S /Q "%APP_DIR%" 2>nul
)

rem --- 8/9. Dados pessoais: preservados, salvo confirmacao explicita ---------------------------------------
if exist "%DATA_DIR%" (
    echo.
    echo Seus dados ^(tarefas, historico e backups^) foram PRESERVADOS em:
    echo     %DATA_DIR%
    echo.
    echo Para excluir DEFINITIVAMENTE todos os dados, digite EXCLUIR e pressione Enter.
    set "ANSWER="
    set /p "ANSWER=Qualquer outra resposta mantem os dados: "
    if /I "!ANSWER!"=="EXCLUIR" (
        rmdir /S /Q "%DATA_DIR%"
        echo Dados excluidos definitivamente.
    ) else (
        echo Dados mantidos.
    )
)

rem --- 10/11. Verificacao e resultado --------------------------------------------------------------------------------
set "OK=1"
sc query "%SERVICE_ID%" >nul 2>&1 && set "OK=0"
if exist "%APP_DIR%\TaskOne.exe" set "OK=0"
netsh advfirewall firewall show rule name="%FW_RULE%" >nul 2>&1 && set "OK=0"
echo.
if "%OK%"=="1" (
    echo   [OK] TaskOne desinstalado.
) else (
    echo   [AVISO] A desinstalacao nao foi concluida por completo. Reinicie o computador e execute novamente.
)
pause
exit /b 0
