param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Instalar', 'Desinstalar')]
    [string]$Acao,
    [ValidateRange(1,65535)]
    [int]$Porta = 3030,
    [switch]$Elevado
)
$ErrorActionPreference = 'Stop'

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao executar $Executable (codigo $LASTEXITCODE)."
    }
}

function Get-MachinePython {
    $locations = @(
        'HKLM:\SOFTWARE\Python\PythonCore\3.12\InstallPath',
        'HKLM:\SOFTWARE\WOW6432Node\Python\PythonCore\3.12\InstallPath'
    )
    foreach ($location in $locations) {
        $install = Get-Item -LiteralPath $location -ErrorAction SilentlyContinue
        if ($install) {
            $base = $install.GetValue('')
            if ($base) {
                $candidate = Join-Path $base 'python.exe'
                if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
            }
        }
    }
    throw 'Instale Python 3.12 para todos os usuarios (opcao Install for all users).'
}

function Test-PortalPort {
    param([int]$PortNumber)
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $PortNumber)
    try {
        $listener.ExclusiveAddressUse = $true
        $listener.Start()
    } catch {
        throw "Nao foi possivel abrir 127.0.0.1:${PortNumber}. A porta pode estar em uso ou reservada pelo Windows. Tente -Porta 3030."
    } finally {
        $listener.Stop()
    }
}

try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        if ($Elevado) { throw 'O Windows nao concedeu acesso administrativo.' }
        $parameters = '-NoProfile -ExecutionPolicy Bypass -File "{0}" -Acao {1} -Porta {2} -Elevado' -f $PSCommandPath, $Acao, $Porta
        $elevated = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -ArgumentList $parameters -Wait -PassThru
        exit $elevated.ExitCode
    }

    $root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
    if ([IO.Path]::GetPathRoot($root) -ine 'C:\') {
        throw 'Extraia a pasta TaskOne para o disco local C: antes de executar.'
    }
    $shortcut = Join-Path $root 'TaskOne.url'
    $service = Get-Service -Name TaskOne -ErrorAction SilentlyContinue
    if ($service) {
        $registered = Get-CimInstance Win32_Service -Filter "Name='TaskOne'"
        $expected = Join-Path $PSScriptRoot 'TaskOneService.exe'
        if (!$registered -or $registered.PathName.Trim().Trim('"') -ine $expected) {
            throw 'A instalacao existente pertence a outra pasta. Use o BAT daquela pasta.'
        }
    }

    $wrapper = Join-Path $PSScriptRoot 'TaskOneService.exe'
    $python = Join-Path $root '.venv\Scripts\python.exe'

    if ($Acao -eq 'Desinstalar' -and !$service) {
        Write-Host 'O servico TaskOne ja esta removido.'
        exit 0
    }

    Set-Location -LiteralPath $root
    if ($Acao -eq 'Desinstalar') {
        $backupPython = if (Test-Path -LiteralPath $python -PathType Leaf) {
            $python
        } else {
            Get-MachinePython
        }
        Invoke-Checked $backupPython @('-m', 'scripts.backup')
        if ($service.Status -ne 'Stopped') {
            Stop-Service -Name TaskOne
            $service.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
        }
        $service.Dispose()
        Invoke-Checked 'sc.exe' @('delete', 'TaskOne')
        if (Get-CimInstance Win32_Service -Filter "Name='TaskOne'") {
            throw 'O registro do servico ainda existe.'
        }
        if (Test-Path -LiteralPath $shortcut -PathType Leaf) {
            Remove-Item -LiteralPath $shortcut
        }
        Write-Host 'Servico removido. Os dados e a pasta do projeto foram preservados.' 
        exit 0
    }

    if (!(Test-Path -LiteralPath $wrapper -PathType Leaf)) {
        throw "WinSW ausente: coloque o executavel oficial em $wrapper. Veja o README."
    }
    if (!$service -or $service.Status -eq 'Stopped') {
        Test-PortalPort $Porta
    }
    $basePython = Get-MachinePython
    Invoke-Checked $basePython @('-m', 'venv', '.venv')
    Invoke-Checked $python @('-m', 'pip', 'install', '-r', 'requirements.txt')
    if ($service) {
        Invoke-Checked $python @('-m', 'scripts.backup')
        if ($service.Status -ne 'Stopped') {
            Stop-Service -Name TaskOne
            $service.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
        }
    }
    Test-PortalPort $Porta

    $data = Join-Path $env:ProgramData 'TaskOne'
    New-Item -ItemType Directory -Path (Join-Path $data 'logs') -Force | Out-Null
    $operatorSid = '*' + $identity.User.Value + ':(OI)(CI)M'
    Invoke-Checked 'icacls.exe' @($data, '/grant:r', '*S-1-5-19:(OI)(CI)M',
        '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F', $operatorSid)
    Invoke-Checked 'icacls.exe' @($data, '/inheritance:r')
    Invoke-Checked 'icacls.exe' @($root, '/grant', '*S-1-5-19:(OI)(CI)RX')

    $config = Join-Path $PSScriptRoot 'TaskOneService.xml'
    [xml]$xml = Get-Content -LiteralPath $config -Raw
    $xml.service.arguments = "-m server.run portal --port $Porta"
    $xml.Save($config)
    if (!$service) { Invoke-Checked $wrapper @('install') }
    Start-Service -Name TaskOne
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Porta/api/v1/health" -TimeoutSec 2
            $portal = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Porta/" -TimeoutSec 2
            if ($health.status -eq 'ok' -and $portal.StatusCode -eq 200) {
                Set-Content -LiteralPath $shortcut -Encoding ASCII -Value @(
                    '[InternetShortcut]', "URL=http://127.0.0.1:$Porta/"
                )
                Write-Host "TaskOne iniciado em http://127.0.0.1:$Porta/."
                Write-Host "Para abrir depois, clique duas vezes em $shortcut."
                exit 0
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    throw "Servico registrado, mas o portal nao respondeu. Confira $data\logs."
} catch {
    Write-Error $_.Exception.Message -ErrorAction Continue
    if ($Elevado) { $null = Read-Host 'Pressione Enter para fechar esta janela' }
    exit 1
}
