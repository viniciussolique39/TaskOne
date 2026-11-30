# TaskOne

Gerenciador pessoal de tarefas para Windows e Android.

## Local obrigatório no Windows

Extraia o projeto para `C:\TaskOne` ou outra pasta do disco local `C:`.
O portal e a API TLS interrompem a inicialização se a pasta real do projeto
estiver em outra unidade ou em um caminho de rede. Uma pasta como
`C:\Users\SeuUsuario\Downloads\TaskOne` também atende ao requisito.

## Versão 0.1.0 em desenvolvimento

Esta revisão inclui o portal local, primeiro acesso com login, cadastro de registros
em SQLite, lixeira e histórico. O APK e a sincronização seguem em desenvolvimento.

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
O portal inclui navegação, acompanhamento da API e ajustes de tema. A camada
visual desta revisão usa HTML, CSS e JavaScript locais servidos por routers
FastAPI, pois NiceGUI não pôde ser instalado no ambiente de desenvolvimento.
Na primeira abertura, crie a conta e guarde a chave de recuperação exibida.
Cadastre tarefas e lembretes, além de listas, projetos, categorias e etiquetas na
tela Cadastros. Os cadastros auxiliares são independentes nesta revisão.


## Serviço do Windows em desenvolvimento

Use Python 3.12 instalado para todos os usuários, de modo que a conta LocalService
consiga executar o interpretador. O BAT baixa automaticamente o WinSW oficial v2.14.2 para a arquitetura do Windows,
verifica o SHA-256 e coloca o executável em `windows/TaskOneService.exe`.
A primeira instalação precisa de acesso ao GitHub e ao índice Python.

Pare qualquer instância manual na porta 3030. No Explorador de Arquivos,
dê duplo clique em `windows/Instalar.bat` e confirme a solicitação do Windows.
A instalação por duplo clique usa a porta 3030. O BAT abre o navegador após
a verificação do serviço e cria o atalho `TaskOne.url` na pasta principal.
Para abrir no dia a dia, use esse atalho ou `windows/Abrir.bat`.

O instalador de desenvolvimento prepara um ambiente virtual e precisa do índice
Python para baixar dependências. Para remover o serviço, dê duplo clique em
`windows/Desinstalar.bat` e confirme a solicitação do Windows.

O desinstalador cria uma cópia consistente do SQLite quando há banco, remove o
registro do serviço e preserva o projeto e os dados. O backup desta revisão é um
arquivo SQLite. Criptografia, restauração pela interface e distribuição sem
dependências externas estão pendentes. A instalação e remoção precisam de
homologação em Windows real.

## Escopo pendente

APK, pareamento, sincronização, notificações do sistema, relacionamentos entre
cadastros, calendário, kanban, modo foco, recorrência, anexos, relatórios e
exportações ainda não integram esta entrega.

## Ajustes de rede para o APK

Em Ajustes, salve o IPv4 privado do computador. O teste de conexão valida a
API TLS que estiver rodando nesse IP na porta 3443. Coloque o certificado
público em `security/servidor.pem` dentro da pasta de dados do TaskOne, ou
defina `TASKONE_LAN_CERTIFICATE` com o caminho absoluto desse certificado
antes de subir o portal. O teste parte do computador servidor. A sincronização
do APK permanece indisponível nesta revisão.
