# PRD — TaskOne

## Visão

Organizador pessoal de tarefas, compromissos, projetos e lembretes, com portal
WEB no computador e aplicativo Android que funciona sem conexão.

## Público e plataforma

- Usuário individual (sem multiusuário, sem cadastro público).
- Servidor principal: Windows (serviço local, porta 3000, HTTP na rede local).
- Aplicativo: Android (APK, banco próprio, offline-first).
- Idioma: português do Brasil.

## Requisitos funcionais

| ID | Requisito | Onde |
| --- | --- | --- |
| RF-01 | Configuração inicial (nome, usuário, senha) sem credenciais predefinidas | WEB |
| RF-02 | Login, manter conectado, recuperação por chave | WEB |
| RF-03 | Pareamento e login offline | APK |
| RF-04 | CRUD de tarefas e entidades relacionadas | WEB/APK |
| RF-05 | Hoje, Caixa de entrada, Todas, Concluídas, Lixeira | WEB/APK |
| RF-06 | Calendário (dia/semana/mês) e Kanban | WEB (agenda no APK) |
| RF-07 | Lembretes com adiamento e recorrência | WEB/APK |
| RF-08 | Modo foco (Pomodoro) | WEB |
| RF-09 | Histórico de auditoria com filtros | WEB (local no APK) |
| RF-10 | Relatórios e exportação | WEB |
| RF-11 | Sincronização bidirecional sem duplicidade | WEB ↔ APK |
| RF-12 | Backups, restauração e diagnóstico | WEB |

## Requisitos não funcionais

Prioridade: segurança → integridade → prevenção de duplicidades → offline →
sincronização confiável → qualidade → desempenho → usabilidade → visual →
manutenção.

## Fora do escopo

IA, multiusuário, nuvem, sincronização pela internet, telemetria, pagamentos,
microserviços, Redis, PostgreSQL, contas externas.
