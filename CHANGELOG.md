# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/);
versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não publicado] — 0.8.0

### Adicionado
- Núcleo do servidor: modelos SQLAlchemy, migração Alembic inicial, SQLite em WAL
  com transações `BEGIN IMMEDIATE` e gatilhos que tornam a auditoria imutável.
- Autenticação Argon2id, sessões com expiração absoluta e por inatividade,
  bloqueio após 5 tentativas, chave de recuperação e registro de tentativas.
- CRUD de tarefas, subtarefas, listas/projetos, categorias, etiquetas,
  lembretes, recorrência, anexos e sessões de foco, com exclusão lógica.
- Recorrência idempotente com UUID v5 determinístico por ocorrência.
- Portal WEB (NiceGUI 3.19): Hoje, Caixa de entrada, Tarefas, Calendário,
  Kanban, Listas, Categorias/Etiquetas, Lembretes, Foco, Concluídas,
  Relatórios, Histórico, Lixeira e Ajustes; temas claro/escuro/automático.
- Pareamento X25519 + HKDF + AES-256-GCM e sincronização cifrada com proteção
  contra repetição; push idempotente com conciliação por campo e conflitos.
- Aplicativo Flet offline-first com banco local, fila outbox persistente,
  login offline (scrypt) e central de sincronização.
- Backups criptografados e verificados, restauração com backup de segurança e
  ressincronização dos aparelhos; exportação PDF/Excel/CSV/JSON/ICS.
- Central de diagnóstico e relatório técnico sanitizado.
- Instalar.bat, Desinstalar.bat, configuração WinSW, agente de notificações.
- GitHub Actions: lint, testes (Linux e Windows), Bandit, pip-audit, Gitleaks,
  builds Windows/Android e publicação de release por tag.

### Corrigido
- Inicialização falhava com `table settings already exists` quando já havia em
  `%ProgramData%\TaskOne` um banco de outra versão (protótipo anterior). O banco
  incompatível agora é preservado intacto em `backups\legado` e um banco novo
  é criado.
- Porta 3000 ocupada gerava erro técnico do Uvicorn depois de iniciar o banco
  e as rotinas. Agora a porta é verificada antes, e o servidor informa qual
  processo a ocupa e como liberar (ou usar `TASKONE_PORT`).

### Segurança
- NiceGUI atualizado de 2.24.2 para 3.19.0 por vulnerabilidades apontadas pelo
  pip-audit (path traversal em uploads/mídia, XSS em `run_method`).
- Armazenamento de sessões do NiceGUI movido para `security/web-sessions`.
  Arquivos de sessão de um ambiente de teste descartável chegaram a ser
  publicados no branch de desenvolvimento: os tokens foram revogados e o
  histórico do branch foi reescrito para removê-los.
