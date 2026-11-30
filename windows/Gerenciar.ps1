param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Instalar', 'Desinstalar')]
    [string]$Acao,
    [ValidateRange(1,65535)]
    [int]$Porta = 3000
)
$ErrorActionPreference = 'Stop'

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao executar $Executable (codigo $LASTEXITCODE)."
    }
}

try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Abra o PowerShell como administrador e execute o BAT novamente.'
    }

    $root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
    if ([IO.Path]::GetPathRoot($root) -ine 'C:\') {
        throw 'Extraia a pasta TaskOne para o disco local C: antes de executar.'
    }
    $service = Get-Service -Name TaskOne -ErrorAction SilentlyContinue
    if ($service) {
        $registered = Get-CimInstance Win32_Service -Filter "Name='TaskOne'"
        if ($registered.PathName.Trim('"') -ine (Join-Path $PSScriptRoot 'TaskOneService.exe')) {
            throw 'A instalacao existente pertence a outra pasta. Use o BAT daquela pasta.'
        }
    }

    $wrapper = Join-Path $PSScriptRoot 'TaskOneService.exe'
    $python = Join-Path $root '.venv\Scripts\python.exe'

    if ($Acao -eq 'Desinstalar' -and !$service) {
        Write-Host 'O servico TaskOne ja esta removido.'
        exit 0
    }
    if (!(Test-Path -LiteralPath $wrapper -PathType Leaf)) {
        throw 'Coloque o binario WinSW oficial em windows\TaskOneService.exe. Veja o README.'
    }

    Set-Location -LiteralPath $root
    if ($Acao -eq 'Desinstalar') {
        Invoke-Checked $python @('-m', 'scripts.backup')
        if ($service.Status -ne 'Stopped') {
            Stop-Service -Name TaskOne
            $service.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
        }
        Invoke-Checked $wrapper @('uninstall')
        if (Get-Service -Name TaskOne -ErrorAction SilentlyContinue) {
            throw 'O registro do servico ainda existe.'
        }
        Write-Host 'Servico removido. Os dados e a pasta do projeto foram preservados.'
        exit 0
    }

    if (!$service -and (Get-NetTCPConnection -LocalPort $Porta -State Listen -ErrorAction SilentlyContinue)) {
        throw "A porta $Porta esta ocupada. Use -Porta 3030 ou libere a porta."
    }
    if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
        Invoke-Checked 'py' @('-3.12', '-m', 'venv', '.venv')
    }
    if ($service) {
        Invoke-Checked $python @('-m', 'scripts.backup')
        if ($service.Status -ne 'Stopped') {
            Stop-Service -Name TaskOne
            $service.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
        }
    }
    Invoke-Checked $python @('-m', 'pip', 'install', '-r', 'requirements.txt')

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
                Write-Host "TaskOne iniciado em http://127.0.0.1:$Porta/"
                exit 0
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    throw "Servico registrado, mas o portal nao respondeu. Confira $data\logs."
} catch {
    Write-Error $_.Exception.Message -ErrorAction Continue
    exit 1
}
