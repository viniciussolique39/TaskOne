# Central de diagnóstico

Ajustes › Diagnóstico apresenta: estado do serviço Windows, servidor, API,
porta, versão instalada, revisão do banco (atual e esperada), integridade do
SQLite, tamanho do banco, memória e CPU do processo, espaço em disco,
dispositivos vinculados, última sincronização, operações processadas,
conflitos pendentes, inconsistências (chaves estrangeiras inválidas e
ocorrências recorrentes duplicadas), último backup e falhas recentes.

## Relatório técnico

"Exportar relatório técnico" gera `TaskOne-diagnostico.json` **sanitizado**:
sem tarefas, nomes, usuários, nomes de dispositivos, caminhos ou credenciais
(verificado por `test_diagnostics_report_is_sanitized`).

## Linha de comando

```
TaskOne.exe --check      # integridade do banco (código de saída 0 = íntegro)
TaskOne.exe --version
```

Logs técnicos: `%ProgramData%\TaskOne\logs\taskone.log` (rotação 5 MB × 10,
compactados). O histórico de negócio fica no banco e não sofre rotação.
