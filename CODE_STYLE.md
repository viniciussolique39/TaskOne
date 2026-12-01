# Padrão de código

- PEP 8, UTF-8, quatro espaços; formatação pelo `ruff format` (88 colunas).
  Textos de interface podem chegar a 110 colunas (`ruff` E501).
- *Type hints* em todas as funções públicas.
- `snake_case` para funções/variáveis, `PascalCase` para classes,
  `UPPER_CASE` para constantes (sem *magic numbers*).
- Comentários, docstrings e mensagens em português do Brasil.
- Camadas:
  - `server/models`: ORM, sem regra de negócio;
  - `server/services`: regras de negócio, validação e auditoria;
  - `server/synchronization`: protocolo e dispositivos;
  - `server/web`: somente interface — **nunca executa SQL**;
  - `shared`: regras puras reutilizadas pelo servidor e pelo APK.
- Toda alteração de entidade sincronizável passa por `server/services/records.py`
  (versão, `sync_seq`, auditoria e exclusão lógica uniformes).
- SQL dinâmico somente com nomes de tabela da lista fixa `SYNC_FIELDS` e
  valores parametrizados.
- Exceções de negócio derivam de `TaskOneError`; falhas não são ocultadas.
- SOLID, DRY, KISS e YAGNI de forma pragmática: sem camadas de abstração sem
  uso real (por isso não há uma camada de repositório separada no servidor).
