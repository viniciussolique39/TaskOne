# Backup e recuperação

## Tipos

| Tipo | Quando | Remoção automática |
| --- | --- | --- |
| `daily` | Uma vez por dia após o horário configurado (padrão 03h) | Sim, mantém os N mais recentes (padrão 30) |
| `manual` | Ajustes › Backups › Criar backup agora | Não |
| `pre_update` | Instalar.bat, antes de atualizar | Não |
| `pre_uninstall` | Desinstalar.bat | Não |
| `pre_restore` | Antes de qualquer restauração | Não |

## Formato `.t1bak`

ZIP com `manifest.json` (versão, revisão do esquema, data, identificador da
chave, chave envelopada, SHA-256) e `payload.bin` (banco + anexos, cifrados
com AES-256-GCM). A cópia do banco usa a API de backup do SQLite — consistente
mesmo com escritas em andamento. Cada backup é verificado após a criação
(decifragem + `PRAGMA integrity_check`).

## Chaves

- `security\backup.key`: chave AES de 256 bits desta instalação.
- `security\backup.key.wrapped`: a mesma chave envelopada pela **chave de
  recuperação** (scrypt + AES-GCM) e copiada para cada backup. Assim é possível
  restaurar em outro computador informando a chave de recuperação.
- Ao redefinir a senha pela chave de recuperação, uma nova chave é gerada e o
  envelope é refeito; backups antigos continuam abríveis com a chave antiga.

## Restauração (Ajustes › Backups)

1. Valida estrutura, integridade (SHA-256) e decifra.
2. Verifica a compatibilidade da revisão do esquema.
3. Cria backup de segurança (`pre_restore`).
4. Suspende a sincronização (API responde 503).
5. Restaura via API de backup do SQLite e devolve os anexos.
6. Aplica migrações (se o backup for mais antigo) e verifica a integridade.
7. Registra `backup_restore` no histórico.
8. Altera o `sync_epoch`: na próxima conexão, cada aparelho reenvia seu estado
   local e baixa tudo novamente (nada do aparelho é perdido).

Após restaurar, é necessário entrar novamente no portal.

## Limitações

- Sincronização **não** substitui backup: exporte cópias para outro disco.
- Backup de outra instalação exige a chave de recuperação vigente quando ele foi criado.
