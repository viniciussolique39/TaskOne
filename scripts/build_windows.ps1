# Compila o pacote Windows do TaskOne (executar no Windows, PowerShell).
#   1. PyInstaller: TaskOne.exe (servidor) e TaskOneAgent.exe (notificações)
#   2. WinSW renomeado para TaskOneService.exe + XML de configuração
#   3. Instalar.bat, Desinstalar.bat, manual e SHA256SUMS.txt
#   4. ZIP final em dist\TaskOne-Windows-v<versão>.zip
param(
    [string]$WinSWVersion = "v2.12.0",
    [string]$WinSWSha256 = ""
)
$ErrorActionPreference = "Stop"
$Root = Resolve-Path "$PSScriptRoot\.."
Set-Location $Root
$Version = (python -c "from shared.constants import APP_VERSION; print(APP_VERSION)").Trim()
$Out = "dist\TaskOne-Windows-v$Version"
Remove-Item -Recurse -Force $Out -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $Out | Out-Null

python -m PyInstaller --noconfirm --clean --name TaskOne --console `
    --collect-all nicegui --collect-all reportlab --collect-submodules server `
    --add-data "server\migrations;server\migrations" `
    --add-data "server\web\styles;server\web\styles" `
    --add-data "assets;assets" `
    server\cli.py
python -m PyInstaller --noconfirm --clean --name TaskOneAgent --noconsole --onefile `
    windows\agent\taskone_agent.py

Copy-Item -Recurse dist\TaskOne\* $Out
Copy-Item dist\TaskOneAgent.exe $Out

# WinSW: baixado somente durante a COMPILAÇÃO (a instalação é offline).
$WinSW = "build\WinSW-x64.exe"
if (-not (Test-Path $WinSW)) {
    New-Item -ItemType Directory -Force build | Out-Null
    Invoke-WebRequest "https://github.com/winsw/winsw/releases/download/$WinSWVersion/WinSW-x64.exe" -OutFile $WinSW
}
if ($WinSWSha256 -and ((Get-FileHash $WinSW -Algorithm SHA256).Hash -ne $WinSWSha256.ToUpper())) {
    throw "Checksum do WinSW não confere."
}
Copy-Item $WinSW "$Out\TaskOneService.exe"
Copy-Item windows\service\TaskOneService.xml "$Out\TaskOneService.xml"
Copy-Item windows\Instalar.bat, windows\Desinstalar.bat $Out
New-Item -ItemType Directory -Force "$Out\resources" | Out-Null
Copy-Item docs\INSTALACAO.md "$Out\resources\INSTALACAO.md"

Push-Location $Out
Get-ChildItem -Recurse -File | Where-Object { $_.Name -ne "SHA256SUMS.txt" } | ForEach-Object {
    $rel = Resolve-Path -Relative $_.FullName
    "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $rel.TrimStart(".\")
} | Set-Content -Encoding utf8 SHA256SUMS.txt
Pop-Location

Compress-Archive -Force -Path "$Out\*" -DestinationPath "dist\TaskOne-Windows-v$Version.zip"
Write-Host "Pacote gerado: dist\TaskOne-Windows-v$Version.zip"
