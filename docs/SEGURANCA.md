# Segurança

## Autenticação

- **Argon2id** (`argon2-cffi`, parâmetros RFC 9106) com salt individual;
  rehash automático se os parâmetros mudarem.
- Senha mínima de 8 caracteres combinando letras e números/símbolos.
- **Bloqueio** de 15 min após 5 falhas consecutivas; tentativas registradas
  (`auth_attempts`) e auditadas sem a senha.
- **Sessões WEB**: token aleatório de 256 bits; somente o SHA-256 é salvo;
  expiração de 12 h (30 dias com "manter conectado"); bloqueio por
  inatividade de 30 min; revogação no logout e na troca de senha.
- **Recuperação**: chave de 30 caracteres exibida uma única vez, armazenada
  como hash Argon2id; ao ser usada, é substituída por uma nova.
- **APK offline**: verificador scrypt (`hashlib`, n=2^15) e bloqueio local de
  5 min após 5 falhas.

## Pareamento e sincronização sobre HTTP

O transporte exigido é HTTP. Para proteger o conteúdo sensível sem criar
algoritmos próprios, a camada de aplicação usa a biblioteca `cryptography`:

| Etapa | Primitivas |
| --- | --- |
| Identidade do servidor | Chave estática X25519; impressão digital SHA-256 exibida no portal e no app |
| Pareamento | ECDH X25519 (chave efêmera do app) + HKDF-SHA256 com o código temporário como *salt* + AES-256-GCM |
| Credencial do aparelho | Segredo aleatório de 256 bits, guardado no servidor cifrado com a chave mestra |
| Requisições de sync | AES-256-GCM com chave HKDF do segredo; AAD = método, rota, aparelho, horário e nonce |
| Anti-replay | Janela de ±5 min e nonce único (`sync_nonces`) |
| Revogação | Segredo apagado; requisições seguintes recebem 401 |

Código de pareamento: 8 caracteres, validade de 10 min, uso único. O QR Code
não contém senha nem segredo permanente.

## Riscos residuais (documentados)

1. **Portal WEB por HTTP na rede local**: o navegador envia a senha e recebe o
   conteúdo sem TLS. Um atacante na mesma rede pode interceptar. Mitigação:
   use o portal em `localhost`; a regra de firewall limita a porta à rede
   privada e à sub-rede local. Habilitar HTTPS exigiria certificado local
   confiável — alteração de arquitetura que depende de aprovação.
2. **Pareamento manual sem conferência da impressão digital**: um servidor
   falso poderia receber a senha. O app exibe a impressão digital e exige
   confirmação antes de enviar credenciais.
3. **Segredo do aparelho** fica no armazenamento privado do app (sandbox do
   Android), não no Android Keystore (requer extensão nativa).
4. **Revogação** de aparelho offline só tem efeito na próxima conexão; os
   dados locais permanecem no aparelho.
5. **Chave mestra e chave de backup** ficam em `security\` protegido por ACL
   (SYSTEM, Administradores e LocalService). Quem tem acesso administrativo ao
   computador pode lê-las.

## Outras proteções

- **SQL Injection**: ORM/consultas parametrizadas; SQL dinâmico no APK só com
  nomes de tabela da lista fixa.
- **XSS**: textos renderizados como texto (`ui.label`); `ui.html` apenas para o
  SVG do QR Code gerado pelo próprio servidor (com sanitização do NiceGUI).
- **CSRF**: ações do portal ocorrem via WebSocket da sessão NiceGUI (cookie
  assinado); a API de sync não usa cookies.
- **Anexos**: lista de extensões permitidas, limite de 20 MB, nome sanitizado
  (sem caminhos), armazenamento com nome aleatório e verificação SHA-256.
- **Planilhas**: células iniciadas por `= + - @` são neutralizadas.
- **Logs**: filtro que mascara senha/token/segredo; rotação (5 MB × 10).
- **Diagnóstico**: relatório exportado sem tarefas, nomes ou caminhos.
- **Dependências**: versões fixadas; `pip-audit` sem vulnerabilidades conhecidas
  na data desta versão (NiceGUI atualizado para 3.19.0 por esse motivo).
- **Segredos no Git**: `.gitignore`, Gitleaks (CI e pre-commit) e teste que
  falha se bancos, chaves ou sessões forem versionados.
