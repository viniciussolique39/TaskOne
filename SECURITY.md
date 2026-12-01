# Política de segurança

## Reportando vulnerabilidades

O TaskOne é um projeto pessoal. Problemas de segurança devem ser reportados de
forma privada ao mantenedor pelo recurso *Security advisories* do GitHub — não
abra *issues* públicas com detalhes exploráveis.

## Princípios

- Nenhum dado pessoal, credencial ou banco é versionado (`.gitignore`, Gitleaks,
  teste automatizado `test_no_sensitive_files_tracked`).
- Senhas com Argon2id; tokens armazenados somente como SHA-256.
- Sincronização cifrada e autenticada (AES-256-GCM) com anti-replay.
- Backups criptografados; histórico de auditoria imutável e sem segredos.
- Sem telemetria e sem serviços externos.

Detalhes técnicos e riscos residuais: [docs/SEGURANCA.md](docs/SEGURANCA.md).

## Exposição acidental

1. Revogar e substituir a credencial exposta (sessões, dispositivos, chaves).
2. Remover do histórico Git (reescrita do branch afetado) — incluir no
   `.gitignore` não é suficiente.
3. Registrar o ocorrido no CHANGELOG.
