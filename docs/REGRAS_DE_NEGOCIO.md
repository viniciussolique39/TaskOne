# Regras de negócio

| Regra | Implementação |
| --- | --- |
| **RN-001 Integridade e unicidade** | UUID por registro e por operação; `UNIQUE` em `sync_operations.op_id`, `audit_events.operation_id`, `(recurrence_rule_id, occurrence_date)`, `(task_id, tag_id)`; criação idempotente por UUID; UUID v5 para ocorrências e vínculos de etiqueta |
| **RN-002 Histórico permanente** | `audit_events` com antes/depois/campos alterados; gatilhos SQLite bloqueiam UPDATE/DELETE; sem limpeza automática |
| **RN-003 Offline** | APK com SQLite próprio, outbox persistente (`synchronous=FULL`) e login offline |
| **RN-004 Sincronização bidirecional** | push/pull incremental; merge por campo; conflitos registrados |
| **RN-005 Exclusão lógica** | `deleted_at`; lixeira; restauração mantém o UUID |
| **RN-006 Banco vazio** | Migração cria somente estrutura; nenhum exemplo é inserido |
| **RN-007 Preservação** | Instalador/desinstalador fazem backup e não apagam dados sem confirmação explícita |
| **RN-008 Autenticação** | Todas as páginas exigem sessão válida; API de sync exige dispositivo autenticado |
| **RN-009 Privacidade** | Sem chamadas externas; relatório de diagnóstico sanitizado |
| **RN-010 Sem internet** | Fontes, ícones e scripts servidos localmente |

## Tarefas

- Prioridades: baixa, média, alta, urgente. Status: pendente, em andamento,
  concluída, arquivada (+ exclusão lógica).
- Concluir registra `completed_at`; reabrir limpa. Mover no Kanban altera o
  mesmo registro e gera evento `move`.
- **Caixa de entrada**: tarefa sem lista, categoria e data entra na caixa;
  ao receber organização, sai automaticamente.
- **Duplicação intencional** sempre gera novo UUID e copia subtarefas e etiquetas.
- **Cadastros semelhantes**: similaridade textual (RapidFuzz `token_sort_ratio`)
  ajustada por data (+5 igual / −15 diferente), horário, projeto e categoria.
  Pontuação ≥ 85 mostra aviso; salvar novamente confirma.

## Recorrência

Diária, semanal, mensal, anual e personalizada (dias da semana + intervalo,
término por data ou quantidade). A tarefa original é a primeira ocorrência;
as demais são geradas até 30 dias à frente com UUID determinístico
`uuid5(regra:data)`. Ocorrência excluída não é recriada.

## Exclusão e restauração

Excluir marca `deleted_at`, gera auditoria e propaga na sincronização.
Atualizações vindas de cópias antigas **não** restauram um registro excluído;
somente uma operação `restore` explícita restaura.
