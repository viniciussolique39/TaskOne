# TaskOne

**Simples por natureza. Inteligente por dentro.**

Sistema pessoal de tarefas e produtividade, com **portal WEB** servido pelo
computador (Windows) e **aplicativo Android offline-first** que sincroniza pela
rede Wi-Fi local — sem nuvem, sem telemetria, sem depender da internet.

![Portal WEB — Hoje](assets/screenshots/web-hoje.png)

| Modo escuro | Calendário | Aplicativo |
| --- | --- | --- |
| ![](assets/screenshots/web-hoje-escuro.png) | ![](assets/screenshots/web-calendario.png) | ![](assets/screenshots/app-hoje.png) |

## Situação atual — versão 0.8.0 (desenvolvimento)

| Componente | Estado | Validação |
| --- | --- | --- |
| Servidor (API + portal WEB) | Funcional | Testes automatizados + navegação real (Playwright) |
| Autenticação, sessões, recuperação | Funcional | Testes automatizados |
| CRUD, lixeira, histórico, recorrência | Funcional | Testes automatizados |
| Calendário, Kanban, foco, lembretes, relatórios | Funcional | Navegação real |
| Sincronização cifrada e idempotente | Funcional | Testes ponta a ponta servidor ↔ aplicativo |
| Backups criptografados e restauração | Funcional | Testes automatizados |
| Aplicativo Android (código Flet) | Funcional no modo web do Flet | **APK ainda não compilado** (ver limitações) |
| Instalar.bat / Desinstalar.bat / serviço | Escritos | **Não executados em Windows real** |
| Pacotes de release | Pipeline configurado | **Ainda não gerados** |

Veja [ROADMAP.md](ROADMAP.md) e a seção de limitações abaixo antes de usar em produção.

## Funcionalidades

- **Hoje**, **Caixa de entrada**, **Todas as tarefas**, **Concluídas**, **Lixeira**
- **Calendário** (dia, semana, mês) e **Kanban** com arrastar e soltar
- Listas e projetos, categorias, etiquetas, subtarefas, anexos, lembretes e recorrência
- **Modo foco** (Pomodoro) com histórico
- **Relatórios** de produtividade e exportação PDF, Excel, CSV, JSON e ICS
- **Histórico de auditoria permanente** (imutável no banco)
- Aviso de **tarefa possivelmente duplicada** (RapidFuzz), sem bloquear cadastros legítimos
- **Backups** diários, manuais e de segurança, criptografados (AES-256-GCM) e verificados
- **Central de diagnóstico** com relatório técnico sanitizado
- Temas **claro, escuro e automático**, cor de destaque personalizável

## Arquitetura em uma frase

Monólito modular em Python (FastAPI + NiceGUI + SQLAlchemy/SQLite) no Windows;
aplicativo Flet com SQLite próprio e fila *outbox* no Android; sincronização
incremental por API REST local, cifrada na camada de aplicação. Detalhes em
[docs/ARQUITETURA.md](docs/ARQUITETURA.md).

## Executar em desenvolvimento

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m server.main           # http://localhost:3000
```

No Windows, se o PowerShell bloquear o `activate` ("execução de scripts foi
desabilitada"), libere apenas para a janela atual:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\activate
```

Se `%ProgramData%\TaskOne` já tiver um banco de outra versão do TaskOne, ele é
movido intacto para `%ProgramData%\TaskOne\backups\legado` e um banco novo é
criado.

Na primeira execução o portal abre a **configuração inicial** (nome, usuário e
senha) e exibe a **chave de recuperação** — guarde-a.

Aplicativo (modo desktop/web do Flet, para desenvolvimento):

```bash
pip install flet==1.1.4
python mobile/main.py
```

Testes:

```bash
pytest                    # 60+ testes: unidade, integração, sincronização e segurança
ruff check . && ruff format --check .
```

## Documentação

| Documento | Conteúdo |
| --- | --- |
| [docs/PRD.md](docs/PRD.md) | Requisitos do produto |
| [docs/ARQUITETURA.md](docs/ARQUITETURA.md) | Componentes, fluxos e decisões técnicas |
| [docs/REGRAS_DE_NEGOCIO.md](docs/REGRAS_DE_NEGOCIO.md) | Regras de negócio |
| [docs/BANCO_DE_DADOS.md](docs/BANCO_DE_DADOS.md) | Modelo de dados |
| [docs/API.md](docs/API.md) | Endpoints |
| [docs/SINCRONIZACAO.md](docs/SINCRONIZACAO.md) | Protocolo de sincronização |
| [docs/SEGURANCA.md](docs/SEGURANCA.md) | Estratégia de segurança e riscos residuais |
| [docs/IDENTIDADE_VISUAL.md](docs/IDENTIDADE_VISUAL.md) | Design system |
| [docs/INSTALACAO.md](docs/INSTALACAO.md) | Instalação, atualização e desinstalação |
| [docs/MANUAL_DO_USUARIO.md](docs/MANUAL_DO_USUARIO.md) | Manual do usuário |
| [docs/TESTES.md](docs/TESTES.md) | Estratégia e resultados de testes |
| [docs/BACKUP_E_RECUPERACAO.md](docs/BACKUP_E_RECUPERACAO.md) | Backups e restauração |
| [docs/DIAGNOSTICO.md](docs/DIAGNOSTICO.md) | Central de diagnóstico |

## Limitações conhecidas (honestas)

1. **APK não compilado neste ambiente**: requer Flutter SDK + Android SDK. O
   workflow `.github/workflows/ci.yml` (job `android`) compila com
   `scripts/build_android.sh`; a assinatura exige a keystore em GitHub Secrets.
2. **Windows não validado**: `Instalar.bat`, `Desinstalar.bat`, WinSW e o agente
   de notificações foram escritos, mas não executados em um Windows real.
3. **Leitura de QR Code pela câmera** e **biometria** no APK dependem de
   extensões nativas ainda não incluídas. O pareamento funciona por endereço +
   código (com conferência da impressão digital) ou descoberta Zeroconf.
4. **Notificações locais no Android**: exibidas apenas com o app aberto; o
   agendamento nativo em segundo plano exige extensão nativa (pendente).
5. **Anexos** existem no portal WEB, mas ainda não são sincronizados com o APK.
6. **Portal WEB por HTTP na rede local**: senha e conteúdo trafegam sem TLS no
   navegador. Use o portal preferencialmente em `localhost`. A sincronização do
   APK é cifrada na camada de aplicação. Ver [docs/SEGURANCA.md](docs/SEGURANCA.md).

## Licença

Uso pessoal. Fonte Inter © The Inter Project Authors (SIL Open Font License).
