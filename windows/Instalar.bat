@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title Instalador do TaskOne

rem ==========================================================================
rem  TaskOne - Instalar.bat
rem  Identifica primeira instalacao, atualizacao ou reparacao. Idempotente.
rem  Preserva sempre o banco de dados, backups e historico.
rem ==========================================================================

set "APP_NAME=TaskOne"
set "SERVICE_ID=TaskOne"
set "PORT=3000"
set "SOURCE=%~dp0"
set "APP_DIR=%ProgramFiles%\TaskOne"
set "DATA_DIR=%ProgramData%\TaskOne"
set "LOG_FILE=%DATA_DIR%\logs\instalacao.log"
set "FW_RULE=TaskOne (rede privada)"

rem --- 1. Permissoes administrativas -------------------------------------------
net session >nul 2>&1
if errorlevel 1 (
    echo [ERRO] Execute este arquivo como Administrador ^(clique com o botao direito ^> Executar como administrador^).
    pause
    exit /b 1
)

rem --- 5. Validacao dos arquivos do pacote --------------------------------------
for %%F in (TaskOne.exe TaskOneService.exe TaskOneService.xml Desinstalar.bat) do (
    if not exist "%SOURCE%%%F" (
        echo [ERRO] Arquivo ausente no pacote: %%F
        echo        Extraia o ZIP completo antes de executar o instalador.
        pause
        exit /b 2
    )
)
if exist "%SOURCE%SHA256SUMS.txt" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "$ok=$true; Get-Content -LiteralPath '%SOURCE%SHA256SUMS.txt' | ForEach-Object { $p=$_ -split '\s+',2; $f=Join-Path '%SOURCE%' $p[1].Trim('*'); if (Test-Path -LiteralPath $f) { if ((Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLower() -ne $p[0].ToLower()) { Write-Host ('[ERRO] Checksum invalido: ' + $p[1]); $ok=$false } } }; if (-not $ok) { exit 1 }"
    if errorlevel 1 (
        echo [ERRO] O pacote esta corrompido. Baixe novamente.
        pause
        exit /b 3
    )
)

rem --- 6. Diretorios ---------------------------------------------------------------
for %%D in (database backups logs attachments config security temporary) do (
    if not exist "%DATA_DIR%\%%D" mkdir "%DATA_DIR%\%%D"
)
call :log "Inicio da instalacao"

rem --- 2/3. Instalacao existente e versao ---------------------------------------------
set "MODE=primeira instalacao"
set "OLD_VERSION="
sc query "%SERVICE_ID%" >nul 2>&1
if not errorlevel 1 set "MODE=atualizacao"
if exist "%APP_DIR%\TaskOne.exe" (
    for /f "usebackq delims=" %%V in (`"%APP_DIR%\TaskOne.exe" --version 2^>nul`) do set "OLD_VERSION=%%V"
    if "!MODE!"=="primeira instalacao" set "MODE=reparacao"
)
for /f "usebackq delims=" %%V in (`"%SOURCE%TaskOne.exe" --version 2^>nul`) do set "NEW_VERSION=%%V"
if "%NEW_VERSION%"=="" (
    echo [ERRO] Nao foi possivel executar TaskOne.exe do pacote.
    call :log "Falha: TaskOne.exe do pacote nao executa"
    pause
    exit /b 4
)
if "%OLD_VERSION%"=="%NEW_VERSION%" if not "%MODE%"=="primeira instalacao" set "MODE=reparacao"
echo.
echo   %APP_NAME% %NEW_VERSION% - modo: %MODE%
if defined OLD_VERSION echo   Versao instalada: %OLD_VERSION%
echo.
call :log "Modo: %MODE% (instalada: %OLD_VERSION%, nova: %NEW_VERSION%)"

rem --- 9. Backup antes de atualizar (banco preservado) ------------------------------------
if exist "%DATA_DIR%\database\taskone.db" if exist "%APP_DIR%\TaskOne.exe" (
    echo Criando backup de seguranca...
    set "TASKONE_DATA_DIR=%DATA_DIR%"
    "%APP_DIR%\TaskOne.exe" --backup pre_update >>"%LOG_FILE%" 2>&1
    if errorlevel 1 (
        echo [ERRO] Falha ao criar o backup. A atualizacao foi cancelada para proteger seus dados.
        call :log "Falha no backup pre-atualizacao"
        pause
        exit /b 5
    )
)

rem --- Para o servico atual (se existir) ------------------------------------------------------
sc query "%SERVICE_ID%" >nul 2>&1
if not errorlevel 1 (
    echo Parando o servico...
    "%APP_DIR%\TaskOneService.exe" stop >>"%LOG_FILE%" 2>&1
    timeout /t 3 /nobreak >nul
)
taskkill /IM TaskOneAgent.exe /F >nul 2>&1

rem --- 4. Porta disponivel -----------------------------------------------------------------------
netstat -ano -p tcp | findstr /R /C:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
    echo [ERRO] A porta %PORT% esta em uso por outro programa.
    echo        Libere a porta e execute novamente.
    call :log "Falha: porta %PORT% ocupada"
    pause
    exit /b 6
)

rem --- 7. Copia dos arquivos da aplicacao (inclui dependencias empacotadas) ------------------------------
echo Copiando arquivos...
if not exist "%APP_DIR%" mkdir "%APP_DIR%"
robocopy "%SOURCE%." "%APP_DIR%" /E /R:2 /W:2 /NFL /NDL /NJH /NJS /XF SHA256SUMS.txt >>"%LOG_FILE%" 2>&1
if errorlevel 8 (
    echo [ERRO] Falha ao copiar arquivos.
    call :log "Falha no robocopy"
    pause
    exit /b 7
)

rem --- Permissoes minimas nos dados ----------------------------------------------------------------------
icacls "%DATA_DIR%" /grant "*S-1-5-19:(OI)(CI)M" /T /Q >nul
icacls "%DATA_DIR%\security" /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-19:(OI)(CI)M" /T /Q >nul
icacls "%DATA_DIR%\config" /grant "*S-1-5-32-545:(OI)(CI)R" /T /Q >nul

rem --- 10. Migracoes -------------------------------------------------------------------------------------
echo Preparando banco de dados...
set "TASKONE_DATA_DIR=%DATA_DIR%"
"%APP_DIR%\TaskOne.exe" --migrate >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERRO] Falha nas migracoes. Seus dados foram preservados e um backup foi criado.
    call :log "Falha nas migracoes"
    pause
    exit /b 8
)
icacls "%DATA_DIR%" /grant "*S-1-5-19:(OI)(CI)M" /T /Q >nul

rem --- 11/12/13. Servico com inicio automatico e recuperacao -------------------------------------------------
sc query "%SERVICE_ID%" >nul 2>&1
if errorlevel 1 (
    echo Registrando servico do Windows...
    "%APP_DIR%\TaskOneService.exe" install >>"%LOG_FILE%" 2>&1
    if errorlevel 1 (
        echo [ERRO] Falha ao registrar o servico.
        call :log "Falha no registro do servico"
        pause
        exit /b 9
    )
) else (
    "%APP_DIR%\TaskOneService.exe" refresh >>"%LOG_FILE%" 2>&1
)
sc config "%SERVICE_ID%" start= auto >nul
sc failure "%SERVICE_ID%" reset= 3600 actions= restart/10000/restart/30000/restart/60000 >nul

rem --- 14. Firewall restrito a rede privada e sub-rede local ------------------------------------------------
netsh advfirewall firewall delete rule name="%FW_RULE%" >nul 2>&1
netsh advfirewall firewall add rule name="%FW_RULE%" dir=in action=allow protocol=TCP localport=%PORT% profile=private remoteip=localsubnet program="%APP_DIR%\TaskOne.exe" >nul
if errorlevel 1 echo [AVISO] Nao foi possivel criar a regra de firewall.

rem --- Agente de notificacoes na sessao do usuario ---------------------------------------------------------------
if exist "%APP_DIR%\TaskOneAgent.exe" (
    reg add "HKLM\Software\Microsoft\Windows\CurrentVersion\Run" /v TaskOneAgent /t REG_SZ /d "\"%APP_DIR%\TaskOneAgent.exe\"" /f >nul
)

rem --- 15. Inicia o servico ------------------------------------------------------------------------------------------
echo Iniciando o servico...
"%APP_DIR%\TaskOneService.exe" start >>"%LOG_FILE%" 2>&1

rem --- 16/17. Verificacoes da API e do portal ------------------------------------------------------------------------------
set "API_OK=0"
for /l %%I in (1,1,30) do (
    if "!API_OK!"=="0" (
        powershell -NoProfile -Command "try { $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:%PORT%/api/health; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
        if not errorlevel 1 (set "API_OK=1") else (timeout /t 2 /nobreak >nul)
    )
)
if "%API_OK%"=="0" (
    echo [ERRO] O servico nao respondeu. Consulte %DATA_DIR%\logs.
    call :log "Falha: API nao respondeu"
    pause
    exit /b 10
)
powershell -NoProfile -Command "try { $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 http://127.0.0.1:%PORT%/login; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if errorlevel 1 (
    echo [AVISO] A API responde, mas o portal WEB nao foi verificado.
    call :log "Aviso: portal nao verificado"
)
if exist "%APP_DIR%\TaskOneAgent.exe" start "" "%APP_DIR%\TaskOneAgent.exe"

rem --- 18/19. Resultado --------------------------------------------------------------------------------------------------------
call :log "Concluido com sucesso (%MODE%, versao %NEW_VERSION%)"
echo.
echo   [OK] %APP_NAME% %NEW_VERSION% instalado com sucesso (%MODE%).
echo        Portal: http://localhost:%PORT%
echo        Dados:  %DATA_DIR%
echo.
start "" "http://localhost:%PORT%"
pause
exit /b 0

:log
if not exist "%DATA_DIR%\logs" mkdir "%DATA_DIR%\logs"
echo [%date% %time%] %~1>>"%LOG_FILE%"
exit /b 0
