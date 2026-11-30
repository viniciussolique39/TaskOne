# Arquitetura do TaskOne

## Componentes

- `server/` concentra a API FastAPI, o portal NiceGUI e os serviços do servidor.
- `mobile/` receberá o aplicativo Flet, SQLite local e extensões nativas Android.
- `shared/` receberá contratos e regras que precisam ser consistentes nas duas plataformas.
- `windows/` receberá o serviço, o agente de notificações e os scripts de instalação.
- `tests/` contém a validação automatizada.

## Persistência

O SQLite do servidor e o SQLite do telefone são bancos independentes. A modelagem
prevê tarefas, subtarefas, listas, projetos, categorias, etiquetas, lembretes,
recorrência, anexos e sessões de foco, com UUIDs e referências explícitas.
Contas, dispositivos, sessões, auditoria, operações, conflitos e checkpoints ficam
em tabelas próprias. As migrações do servidor serão versionadas com Alembic.

## Protocolo de sincronização

Uma edição offline deve persistir o registro, a auditoria e a operação de saída
na mesma transação. O servidor compara UUID da operação, versão-base e campos
alterados. O aceite só é retornado depois da gravação. A leitura incremental usa
um cursor definido pelo servidor. O cliente atualiza o cursor na mesma transação
em que aplica os eventos recebidos. Se houver edição concorrente no mesmo campo,
as duas versões ficam disponíveis para revisão. A exclusão lógica prevalece
sobre reenvios antigos e a restauração é uma operação explícita.

## Segurança

Nesta revisão, a API é executada em loopback e expõe somente um indicador genérico
de atividade. A decisão sobre acesso autenticado pelo navegador via IP na rede e
o transporte protegido do APK ainda precisa de confirmação explícita. Antes de
aceitar dados pessoais, validar autenticação, pareamento e proteção de tráfego.
