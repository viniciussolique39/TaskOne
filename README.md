# TaskOne

Gerenciador pessoal de tarefas para Windows e Android.

## Versão 0.1.0 em desenvolvimento

Esta revisão contém a base da API e um endpoint de atividade do processo.
O serviço Windows, o portal, o banco, o APK e a sincronização são etapas posteriores.

Com Python 3.12, instale as dependências e execute a API localmente.

```text
python -m pip install -r requirements-dev.txt
python -m uvicorn server.main:app --host 127.0.0.1 --port 3000
```

Consulte `http://localhost:3000/api/v1/health`. O resultado esperado é
`{"status":"ok"}`. Para executar os testes, use `python -m pytest`.

Consulte a [arquitetura](docs/ARQUITETURA.md) para os limites e decisões em aberto.
