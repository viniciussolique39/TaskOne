# Protocolo de sincronização (v1)

## Princípios

- O aplicativo é **autônomo**: toda alteração é gravada localmente junto com
  uma operação na `sync_outbox` (mesma transação).
- O servidor é a referência de ordenação (`sync_seq`), mas **não** decide por
  relógio: conflitos são detectados por comparação de valores.
- Toda operação tem `op_id`; reenviar é seguro (idempotência).

## Etapas (seção 15.1 do PRD)

1. **Identificar** o servidor (endereço salvo, Zeroconf ou informado).
2. **Validar identidade**: chave pública salva no pareamento (impressão digital).
3. **Autenticar** o dispositivo: envelope AES-GCM com chave derivada do segredo do aparelho.
4. **Compatibilidade**: `/sync/handshake` (protocolo mínimo e `sync_epoch`).
5. **Checkpoint**: lido da tabela `meta` local.
6. **Enviar** operações pendentes em ordem (`seq`), lotes de 200.
7. **Validar** no servidor: UUIDs, entidade, campos permitidos, tipos.
8. **Processar** cada operação em *savepoint*; falha isolada vira `rejected`.
9. **Confirmar**: só após a resposta do servidor a operação sai da fila
   (`rejected` fica registrada para consulta; não é perdida).
10. **Receber** alterações com `sync_seq > checkpoint` (páginas de 500).
11. **Atualizar** o banco local; campos com operação pendente não são sobrescritos.
12. **Conflitos** ficam no servidor para decisão do usuário.
13. **Checkpoint** atualizado na **mesma transação** dos dados recebidos.
14. **Registro**: auditoria `sync` no servidor; relatório local no aparelho.

## Conciliação por campo

Para cada campo enviado, o aparelho informa o valor que conhecia (`base`):

| Situação no servidor | Resultado |
| --- | --- |
| atual = base | aplica o novo valor |
| atual = novo | convergente, nada a fazer |
| outro valor | **conflito**: mantém o atual e registra (base, servidor, aparelho) |

Campos diferentes alterados nos dois lados são conciliados automaticamente.
Ambas as versões ficam no histórico; o usuário escolhe em *Ajustes ›
Sincronização*.

## Exclusões

- `delete` propaga a exclusão lógica.
- `upsert` sobre registro excluído atualiza campos, mas **não restaura**.
- Somente `restore` restaura (UUID preservado).

## Recorrência entre dispositivos

Ocorrências usam `uuid5(regra:data)`; servidor e aparelho geram o mesmo UUID,
e a restrição `UNIQUE (recurrence_rule_id, occurrence_date)` impede duplicatas.

## Falhas e retomada

| Cenário | Comportamento (testado) |
| --- | --- |
| Mesma operação enviada 100× | 1 registro, 1 evento de auditoria |
| Resposta perdida após o servidor gravar | Reenvio devolve `duplicate`; nada duplicado |
| App fechado com fila pendente | Fila persiste e é enviada depois |
| Servidor reiniciado durante o pull | Checkpoint só avança com os dados gravados |
| Dispositivo revogado | `401`; dados locais e fila preservados |
| Servidor restaurado de backup | `sync_epoch` muda → aparelho reenvia estado local e baixa tudo |

## Segundo plano

O aplicativo sincroniza ao abrir, após alterações, a cada 60 s enquanto aberto
e manualmente. Execução com o app encerrado depende de extensão nativa
(WorkManager) ainda não incluída — o Android pode encerrar o processo a
qualquer momento, e isso não é prometido.
