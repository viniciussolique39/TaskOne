# Contribuindo

## Fluxo de branches

- `main`: versões estáveis (tags `vX.Y.Z`).
- `develop`: integração.
- `feature/*`, `fix/*`, `release/*`, `hotfix/*`.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/pt-br/) em português:

```
feat: adiciona exportação ICS
fix: corrige duplicidade em ocorrências recorrentes
docs: atualiza protocolo de sincronização
```

## Antes de abrir um PR

```bash
pip install -r requirements-dev.txt
pre-commit install
ruff format . && ruff check .
pytest
bandit -q -r server shared mobile -c pyproject.toml
pip-audit -r requirements.txt
```

Toda funcionalidade nova precisa de testes e documentação correspondentes.
Nunca informe um teste como aprovado sem executá-lo.
