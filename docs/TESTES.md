# Testes

Execução: `pytest` (70 testes) · cobertura: `pytest --cov` (≈73% total; núcleos
de sincronização, registros e exportação entre 85% e 95%; a interface WEB e
as telas Flet são validadas por navegação real, não por testes unitários).

## Resultado desta versão (executado)

| Verificação | Resultado |
| --- | --- |
| `pytest` | 70 aprovados |
| `ruff check` / `ruff format --check` | sem apontamentos |
| `mypy server shared mobile` | sem erros |
| `bandit -r server shared mobile` | sem apontamentos (exceções justificadas com `# nosec`) |
| `pip-audit -r requirements.txt` | nenhuma vulnerabilidade conhecida |
| Navegação real (Playwright) | todas as páginas do portal, claro/escuro/celular, sem erros no servidor |
| App Flet (modo web) | pareamento real com o servidor, login offline, abas e cadastro |

## Cobertura dos cenários obrigatórios

| Área | Cenário | Teste |
| --- | --- | --- |
| Funcional | CRUD, conclusão, reabertura, arquivamento, lixeira, restauração | `tests/unit/test_tasks.py` |
| Funcional | Recorrência idempotente e não recriação de excluídas | `test_tasks.py` |
| Funcional | Lembretes, foco, relatórios, filtros, configurações | `tests/unit/test_productivity.py` |
| Funcional | Exportações PDF/Excel/CSV/JSON/ICS | `tests/integration/test_backup_export.py` |
| Autenticação | Primeiro acesso, login, senha incorreta, bloqueio, expiração, inatividade, recuperação, troca de senha | `tests/unit/test_auth.py` |
| Autenticação | Login offline e bloqueio local do APK | `tests/unit/test_mobile_auth.py`, `test_mobile_sync.py` |
| Sincronização | Mesma operação 100× | `tests/synchronization/test_sync.py` |
| Sincronização | Conexão interrompida após o servidor gravar | `test_mobile_sync.py::test_interrupted_push_is_retried_without_duplicates` |
| Sincronização | Fechar o app com fila pendente | `test_queue_survives_app_restart` |
| Sincronização | Edição simultânea (mesmo campo e campos diferentes) | `test_bidirectional_and_conflict`, `test_field_level_merge_and_conflict` |
| Sincronização | Exclusão offline e não ressurreição | `test_offline_delete_*` |
| Sincronização | Recorrências duplicadas entre dispositivos | `test_recurrence_generated_on_both_sides_without_duplicates` |
| Sincronização | Revogação, replay, adulteração, impressão digital errada | `test_sync.py`, `test_mobile_sync.py` |
| Backup | Criptografia, verificação, restauração, arquivo adulterado, outra instalação | `test_backup_export.py` |
| Segurança | SQL injection, XSS, segredos na auditoria/logs, agente local, arquivos sensíveis no Git | `tests/security/test_security.py` |

## Não executados (dependem de ambiente indisponível aqui)

- **Windows**: instalação limpa, `services.msc`, inicialização automática,
  reinício, recuperação após falha, porta ocupada, atualização, reparação,
  desinstalação, firewall. Roteiro manual em [INSTALACAO.md](INSTALACAO.md).
- **Android**: instalação do APK, modo avião em aparelho, reinício do aparelho,
  notificações nativas, atualização do APK, restrições de segundo plano.

Esses itens **não** estão aprovados e serão executados na homologação da 1.0.0.
