# Instalação

> **Estado**: os scripts foram escritos seguindo os requisitos, mas ainda não
> foram homologados em um Windows real. Teste em ambiente controlado.

## Pacote Windows

Gerado por `scripts/build_windows.ps1` (ou pelo job `windows` do GitHub
Actions): `TaskOne-Windows-vX.Y.Z.zip` com `TaskOne.exe` (servidor,
PyInstaller — Python embutido), `TaskOneAgent.exe`, `TaskOneService.exe`
(WinSW) + `.xml`, `Instalar.bat`, `Desinstalar.bat`, `resources\` e
`SHA256SUMS.txt`. Nenhum download ocorre durante a instalação.

## Instalar, atualizar ou reparar

1. Extraia o ZIP.
2. Clique com o botão direito em **Instalar.bat › Executar como administrador**.

O script detecta **primeira instalação**, **atualização** ou **reparação** e:
verifica permissões, valida arquivos e checksums, cria
`%ProgramData%\TaskOne\*`, faz **backup antes de atualizar**, verifica a porta
3000, copia a aplicação para `%ProgramFiles%\TaskOne`, aplica permissões
mínimas (serviço como **LocalService**), executa **migrações**, registra o
serviço com início automático e recuperação (10 s / 30 s / 60 s), cria a
regra de firewall **somente rede privada / sub-rede local**, inicia o serviço,
verifica `/api/health` e `/login`, registra o resultado em
`%ProgramData%\TaskOne\logs\instalacao.log` e abre o portal.

O serviço aparece como **TaskOne** em `services.msc` e inicia com o Windows,
sem janela de console.

## Desinstalar

**Desinstalar.bat** como administrador: cria backup `pre_uninstall`, para e
remove o serviço, remove a regra de firewall e os arquivos de
`%ProgramFiles%\TaskOne`. **Os dados são preservados**; para apagá-los é
preciso digitar `EXCLUIR`.

## Android

1. Instale o APK (permitir fontes desconhecidas).
2. Conecte-se à mesma rede Wi-Fi do computador.
3. No portal: **Ajustes › Dispositivos › Vincular dispositivo**.
4. No app: informe endereço e código (ou "Procurar na rede"), usuário e senha.
5. Confira a impressão digital exibida e confirme.
6. A sincronização inicial começa; a partir daí o app funciona offline.

Atualizações do APK exigem a **mesma chave de assinatura** (guardada fora do
repositório, em GitHub Secrets).

## Compilação

- Windows: `pwsh scripts/build_windows.ps1` (Windows + Python 3.13 + PyInstaller).
- Android: `scripts/build_android.sh` (Flutter SDK + Android SDK + Java 17).
