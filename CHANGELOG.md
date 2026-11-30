# Histórico de alterações

## 0.1.0 em desenvolvimento

- Base FastAPI com endpoint local de atividade.
- Testes do contrato HTTP e fluxo de validação para Linux e Windows.
- Regras iniciais de exclusão de arquivos privados e arquitetura documentada.
- Aplicação ASGI separada para a API TLS na rede local.
- Geração da identidade TLS local e validação explícita no cliente Python.
- Portal responsivo com rotas próprias, tema e indicador de atividade da API.
- Porta configurável para o portal local.
- Valida o disco C: na inicialização do portal e da API TLS no Windows.
- Primeiro acesso, login, chave de recuperação e sessões locais.
- Cadastros persistentes, lixeira, auditoria e deduplicação de criação no SQLite.
- Scripts de instalação e remoção do serviço Windows com WinSW externo.
- Reproduz o layout de acesso do protótipo e conecta os formulários à conta local.
- Detecta portas TCP reservadas, valida a instalação de Python para a conta do
  serviço e permite desinstalação com o WinSW ausente.
- Redesenha as oito telas internas conforme as referências do TaskOne, com busca,
  filtros, contadores, ações rápidas e histórico em linha do tempo.
- Adiciona configuração de IP e teste autenticado da API TLS em Ajustes.
- Instalação e desinstalação por duplo clique com solicitação UAC.
- Instalação na porta 3030 por padrão e atalho de navegador para uso diário.
- Prepara automaticamente o WinSW oficial durante a instalação e valida o SHA-256.
