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

O portal usa HTTP em loopback na porta 3000. Uma aplicação ASGI separada
expõe a API para o Android em TLS no IP privado do servidor, na porta 3443.
O cliente usa o certificado público recebido diretamente do computador e valida
o IP no certificado. A API de rede expõe o endpoint de atividade nesta etapa.
A autenticação de dispositivos e a sincronização serão adicionadas a essa API.

O acesso autenticado pelo navegador em HTTP fica restrito ao computador.
A chave privada TLS fica no servidor. A configuração do serviço Windows deverá
restringir a ACL desse arquivo à conta do serviço e aos administradores.
