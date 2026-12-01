# Arquitetura

```
┌──────────────────────── Windows ────────────────────────┐      ┌────────── Android ──────────┐
│ TaskOneService.exe (WinSW) ─► TaskOne.exe               │      │ APK (Flet)                  │
│   ├─ FastAPI  /api/*  (sync cifrada, pareamento)        │◄────►│  ├─ Telas próprias          │
│   ├─ NiceGUI  portal WEB (porta 3000)                   │ Wi-Fi│  ├─ LocalStore + outbox     │
│   ├─ Serviços de negócio (server/services)              │ HTTP │  ├─ SyncClient (AES-GCM)    │
│   ├─ APScheduler (recorrência, backup diário)           │      │  └─ SQLite local            │
│   ├─ Zeroconf (_taskone._tcp)                           │      └─────────────────────────────┘
│   └─ SQLite (WAL) em %ProgramData%\TaskOne              │
│ TaskOneAgent.exe (sessão do usuário: bandeja + toasts)  │
└─────────────────────────────────────────────────────────┘
```

## Camadas do servidor

| Pasta | Responsabilidade |
| --- | --- |
| `server/core` | Configuração, caminhos, segurança, logs, rede |
| `server/models` | ORM (entidades de negócio e de sistema) |
| `server/database` | Engine, sessões, migrações, inicialização |
| `server/services` | Regras de negócio, validação, auditoria, backup, exportação |
| `server/synchronization` | Pareamento, autenticação de aparelhos, push/pull, descoberta |
| `server/api` | Rotas REST |
| `server/web` | Portal NiceGUI (layouts, componentes, páginas, estilos) |
| `server/notifications` | Rotinas agendadas |
| `shared` | Constantes, regras puras (recorrência, merge, duplicidade), protocolo e criptografia |
| `mobile` | Aplicativo Flet (banco local, store, sync, telas) |

## Decisões técnicas (com justificativa)

1. **Listas e projetos em uma tabela (`projects.kind`)**: mesma estrutura e
   regras; evita duplicação de código (DRY). `task_lists` do PRD é coberta por
   `kind='list'`.
2. **Sem camada `repositories/` no servidor**: os serviços usam a sessão
   SQLAlchemy diretamente; uma camada extra não traria benefício em um sistema
   individual (KISS/YAGNI). No APK existe `LocalStore` (SQL puro, sem ORM, por
   leveza e compatibilidade com o empacotamento Android).
3. **`BEGIN IMMEDIATE`** em todas as transações do servidor: serializa escritas
   entre portal, sincronização e rotinas, eliminando corridas.
4. **`records.py` centraliza versão, `sync_seq`, auditoria e exclusão lógica**
   para que nenhuma alteração escape do histórico ou da sincronização.
5. **Criptografia na camada de aplicação** para a sincronização, porque o
   transporte definido é HTTP (ver SEGURANCA.md).
6. **Gráficos com ECharts** (embutido no NiceGUI, offline) em vez de Plotly,
   para não carregar uma segunda biblioteca de gráficos.
7. **NiceGUI 3.19**: a 2.24 tinha vulnerabilidades conhecidas.
8. **Agente de notificações separado do serviço**: serviços do Windows não
   exibem notificações na área de trabalho do usuário.

## Fluxos principais

- **Cadastro WEB**: formulário gera UUID na abertura → `task_service.create_task`
  (idempotente por UUID) → `records.create` (versão 1, `sync_seq`, auditoria).
- **Cadastro offline no APK**: `LocalStore.create` grava registro + operação
  na outbox + auditoria local na mesma transação.
- **Sincronização**: ver [SINCRONIZACAO.md](SINCRONIZACAO.md).
- **Backup/restauração**: ver [BACKUP_E_RECUPERACAO.md](BACKUP_E_RECUPERACAO.md).

## Diretórios em produção (Windows)

- Aplicação: `C:\Program Files\TaskOne\`
- Dados: `C:\ProgramData\TaskOne\{database,backups,logs,attachments,config,security,temporary}`

Os caminhos são resolvidos dinamicamente (`%PROGRAMDATA%`, ou
`TASKONE_DATA_DIR`); nada é gravado na pasta do código-fonte.
