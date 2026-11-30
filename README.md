# TaskOne

Gerenciador pessoal de tarefas para Windows e Android.

## Local obrigatório no Windows

Extraia o projeto para `C:\TaskOne` ou outra pasta do disco local `C:`.
O portal e a API TLS interrompem a inicialização se a pasta real do projeto
estiver em outra unidade ou em um caminho de rede. Uma pasta como
`C:\Users\SeuUsuario\Downloads\TaskOne` também atende ao requisito.

## Versão 0.1.0 em desenvolvimento

Esta revisão contém a base da API e um endpoint de atividade do processo.
O serviço Windows, o portal, o banco, o APK e a sincronização são etapas posteriores.

Com Python 3.12, instale as dependências e execute a API localmente.

```text
python -m pip install -r requirements-dev.txt
python -m server.run portal
```

Consulte `http://localhost:3000/api/v1/health`. O resultado esperado é
`{"status":"ok"}`. Para executar os testes, use `python -m pytest`.

Consulte a [arquitetura](docs/ARQUITETURA.md) para os limites e decisões em aberto.

## API TLS para desenvolvimento

Escolha o IPv4 privado real do computador. No exemplo abaixo, substitua
`192.168.1.50` pelo IP da sua máquina. Use um diretório novo e privado.

```text
python -m scripts.gerar_certificado 192.168.1.50 secrets
python -m server.run lan 192.168.1.50 secrets
```

O cliente Python em `mobile/transport.py` recebe o arquivo público
`servidor.pem` por um canal confiável, como uma transferência USB feita pelo
usuário. A chave `servidor.key` fica no computador. Em caso de mudança do IP ou
vencimento do certificado, gere uma nova identidade em um diretório novo e
importe o novo certificado no cliente. O pareamento pelo APK será integrado em
uma etapa posterior.

## Interface web de desenvolvimento

Use `python -m server.run portal --port 3030` e abra
`http://127.0.0.1:3030/`. Sem a opção `--port`, o padrão permanece 3000.
A prévia inclui navegação, acompanhamento da API e ajustes de tema. A camada
visual desta revisão usa HTML, CSS e JavaScript locais servidos por routers
FastAPI, pois NiceGUI não pôde ser instalado no ambiente de desenvolvimento.
O cadastro e a persistência de tarefas, o login e o APK seguem pendentes.
