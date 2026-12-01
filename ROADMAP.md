# Roadmap

Legenda: ✅ concluído e testado · 🟡 implementado, validação pendente · ⏳ pendente

| Versão | Escopo | Estado |
| --- | --- | --- |
| 0.1.0 | Repositório, arquitetura, dependências, gitignore, padronização, Actions | ✅ |
| 0.2.0 | Identidade visual, temas, layout WEB e Android, telas de login | ✅ |
| 0.3.0 | SQLite, modelos, migrações, segurança, autenticação, configuração inicial | ✅ |
| 0.4.0 | CRUD, subtarefas, listas, projetos, categorias, etiquetas, lixeira | ✅ |
| 0.5.0 | Eventos, histórico, rastreabilidade, exclusão lógica, restauração | ✅ |
| 0.6.0 | Calendário, Kanban, lembretes, recorrência, foco, pesquisa, relatórios | ✅ |
| 0.7.0 | APK, banco local, autenticação offline, operações offline | 🟡 código e testes prontos; APK não compilado |
| 0.7.x | Notificações locais nativas no Android, biometria, leitura de QR | ⏳ exigem extensões nativas |
| 0.8.0 | Pareamento, API, outbox, idempotência, versões, conflitos | ✅ |
| 0.9.0 | Serviço Windows, Instalar.bat, Desinstalar.bat, backups, diagnóstico | 🟡 scripts prontos; falta homologação em Windows |
| 0.9.x | Sincronização de anexos com o APK | ⏳ |
| 1.0.0 | Homologação, builds assinados, documentação final, GitHub Release | ⏳ |

## Próximos passos para 1.0.0

1. Executar o workflow `android` com a keystore em GitHub Secrets e testar o
   APK em aparelho real (instalação, modo avião, reinício, atualização).
2. Executar `scripts/build_windows.ps1` e homologar Instalar/Desinstalar em
   Windows limpo (serviço, reinicialização, porta ocupada, firewall).
3. Extensão nativa Flet para notificações agendadas (WorkManager/AlarmManager),
   biometria (BiometricPrompt) e câmera para QR Code.
4. Sincronização de anexos com verificação SHA-256.
