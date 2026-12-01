# Identidade visual

Composição: ~70% minimalismo moderno, ~30% inspiração Apple (tipografia
compacta, cantos suaves, desfoque leve no cabeçalho) — sem imitar macOS/iOS.

## Tokens (`server/web/styles/taskone.css`, `mobile/themes/theme.py`)

| Token | Claro | Escuro |
| --- | --- | --- |
| Primária | `#2563EB` (personalizável) | idem |
| Fundo | `#F7F8FA` | `#0C0C0E` |
| Superfície | `#FFFFFF` | `#161618` |
| Borda | `#E4E4E7` | `#27272A` |
| Texto | `#18181B` | `#F4F4F5` |
| Texto secundário | `#71717A` | `#A1A1AA` |
| Sucesso / Alerta / Erro | `#16A34A` / `#D97706` / `#DC2626` | tons equivalentes |

Raios: 8 / 12 / 16 px. Sombras: muito leves (`0 1px 2px`). Animação:
`fade-in` de 280 ms apenas na entrada de conteúdo.

## Tipografia e ícones

- **Inter** (variável), servida localmente (`assets/fonts`, `mobile/assets/fonts`).
- Ícones: Material Icons/Symbols embutidos no NiceGUI e no Flet (offline),
  equivalentes ao Lucide em estilo linear.

## Componentes

Cartões, linhas de tarefa com círculo de conclusão colorido por prioridade,
chips de categoria/etiqueta, *badges* semânticos, estados vazios ilustrados
por ícone, barra de progresso fina, diálogos com rodapé destacado.

## Navegação

- WEB: menu lateral recolhível (abaixo de 900 px vira gaveta), busca e botão
  "Nova tarefa" no cabeçalho; atalho **N** abre o cadastro.
- Android: barra inferior (Hoje, Tarefas, Agenda, Sincronizar, Ajustes) e
  botão flutuante "+".

![Kanban](../assets/screenshots/web-kanban.png)
