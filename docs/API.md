# API REST local

Base: `http://<ip-do-servidor>:3000/api`. Documentação interativa desabilitada
(`/docs` e `/openapi.json` retornam 404).

| Método | Rota | Autenticação | Descrição |
| --- | --- | --- | --- |
| GET | `/health` | — | Estado, versão e protocolo |
| GET | `/server-info` | — | Chave pública X25519, impressão digital, versões |
| POST | `/pairing` | Código temporário + usuário/senha (cifrados) | Vincula aparelho |
| POST | `/sync/handshake` | Dispositivo (envelope cifrado) | Compatibilidade e `sync_epoch` |
| POST | `/sync/push` | Dispositivo | Envia operações da outbox |
| POST | `/sync/pull` | Dispositivo | Recebe alterações após um checkpoint |
| POST | `/agent/due-reminders` | Somente localhost + token local | Lembretes para o agente do Windows |

## Envelope de sincronização (requisição)

```json
{"device_id": "uuid", "ts": 1764560000, "nonce": "base64url(12 bytes)", "ciphertext": "base64url"}
```

O conteúdo decifrado é JSON. AAD = `MÉTODO|rota|device_id|ts|nonce`.
Resposta: `{"nonce": "...", "ciphertext": "..."}` com AAD `resp|<nonce da requisição>`.

## Push

```json
{"operations": [
  {"op_id": "uuid", "entity": "tasks", "record_id": "uuid", "type": "upsert",
   "changes": {"title": "Novo"}, "base": {"title": "Antigo"}}
]}
```

Resposta por operação: `applied`, `conflict` (com `conflicts: [campos]`) ou
`rejected` (com `error`). Operações repetidas devolvem o mesmo resultado com
`duplicate: true`. Máximo de 500 operações por lote.

## Pull

Requisição `{"since": 120}` → `{"changes": [{"entity": "tasks", "record": {...}}], "next_seq": 160, "has_more": false, "server_seq": 160}`.

## Códigos de erro

`400` validação · `401` dispositivo não autorizado, revogado, envelope inválido
ou repetido · `403` agente sem permissão · `503` restauração em andamento.
