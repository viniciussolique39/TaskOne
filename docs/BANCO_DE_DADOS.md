# Banco de dados

SQLite no servidor (`%ProgramData%\TaskOne\database\taskone.db`) e no APK
(armazenamento privado do app). Migrações versionadas com Alembic
(`server/migrations`). Configuração: `foreign_keys=ON`, `journal_mode=WAL`,
`busy_timeout=10s`, transações `BEGIN IMMEDIATE`.

## Colunas comuns às entidades sincronizáveis

| Coluna | Uso |
| --- | --- |
| `id` | UUID (texto) — chave primária global |
| `version` | Incrementada a cada alteração |
| `sync_seq` | Sequência global (tabela `sync_state`), base do pull incremental |
| `created_at` / `updated_at` | UTC |
| `deleted_at` | Exclusão lógica |
| `origin_device_id` / `updated_by_device_id` | Dispositivo de origem e da última alteração |

## Entidades de negócio

| Tabela | Campos principais | Restrições |
| --- | --- | --- |
| `projects` | name, description, color, kind (list/project), position, archived_at | CHECK kind |
| `categories` | name, color | nome único entre ativos (regra de serviço) |
| `tags` | name, color | idem |
| `tasks` | title, description, notes, category_id, project_id, priority, status, start_date, due_date, due_time, is_favorite, in_inbox, completed_at, archived_at, recurrence_rule_id, occurrence_date, position | CHECK priority/status; UNIQUE (recurrence_rule_id, occurrence_date); FKs SET NULL |
| `subtasks` | task_id, title, done, position | FK CASCADE |
| `task_tags` | task_id, tag_id | UNIQUE par; id = uuid5(par) |
| `reminders` | task_id, title, remind_at, snoozed_until, dismissed_at, notified_at (local) | |
| `recurrence_rules` | task_id, frequency, interval, weekdays, start_date, end_date, count | CHECK frequency, interval ≥ 1 |
| `focus_sessions` | task_id, kind, planned_minutes, started_at, ended_at, elapsed_seconds, status | CHECK status |
| `attachments` | task_id, filename, stored_name, mime_type, size_bytes, sha256 | stored_name único |

## Entidades de sistema

| Tabela | Uso |
| --- | --- |
| `users` | Conta única: hash Argon2id da senha e da chave de recuperação, bloqueio |
| `devices` | Servidor e aparelhos; segredo do aparelho cifrado (AES-GCM, chave mestra) |
| `sessions` | Sessões WEB (somente SHA-256 do token), expiração, revogação |
| `auth_attempts` | Tentativas de autenticação |
| `pairing_codes` | Códigos temporários (cifrados), validade e uso único |
| `settings` | Preferências (JSON) |
| `audit_events` | Histórico imutável (gatilhos) com `operation_id` único |
| `sync_state` | Contador global `last_seq` |
| `sync_operations` | Operações processadas (idempotência) |
| `sync_conflicts` | Conflitos por campo (base, servidor, aparelho, resolução) |
| `sync_checkpoints` | Progresso por aparelho |
| `sync_nonces` | Nonces recentes (anti-replay) |
| `backups` | Catálogo de backups (hash, tipo, verificação) |
| `alembic_version` | Versão do esquema (equivale a `schema_migrations`) |

## Banco do aplicativo

Mesmas entidades de negócio (campos de `shared/protocol/sync.py`), além de:
`sync_outbox` (fila persistente), `meta` (configuração e checkpoint),
`audit_local` (histórico local imutável por gatilho) e `notified`.
Chaves estrangeiras são validadas no servidor; localmente as exclusões são lógicas.

## Integridade

- `PRAGMA integrity_check` e `foreign_key_check` na central de diagnóstico.
- Verificação de ocorrências recorrentes duplicadas.
- Backups via API de backup do SQLite (consistentes sob escrita).
