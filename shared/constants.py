"""Constantes de domínio compartilhadas entre servidor e aplicativo."""

from enum import StrEnum

APP_NAME = "TaskOne"
APP_SLOGAN = "Simples por natureza. Inteligente por dentro."
APP_VERSION = "0.4.0"
SYNC_PROTOCOL_VERSION = 1
MIN_COMPATIBLE_PROTOCOL = 1
DEFAULT_PORT = 3000


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


PRIORITY_LABELS: dict[str, str] = {
    Priority.LOW: "Baixa",
    Priority.MEDIUM: "Média",
    Priority.HIGH: "Alta",
    Priority.URGENT: "Urgente",
}

PRIORITY_ORDER: dict[str, int] = {
    Priority.URGENT: 0,
    Priority.HIGH: 1,
    Priority.MEDIUM: 2,
    Priority.LOW: 3,
}


class TaskStatus(StrEnum):
    """Status de negócio. A exclusão é representada por ``deleted_at``."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    ARCHIVED = "archived"


STATUS_LABELS: dict[str, str] = {
    TaskStatus.PENDING: "Pendente",
    TaskStatus.IN_PROGRESS: "Em andamento",
    TaskStatus.DONE: "Concluída",
    TaskStatus.ARCHIVED: "Arquivada",
}


class Frequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


FREQUENCY_LABELS: dict[str, str] = {
    Frequency.DAILY: "Diária",
    Frequency.WEEKLY: "Semanal",
    Frequency.MONTHLY: "Mensal",
    Frequency.YEARLY: "Anual",
}


class Origin(StrEnum):
    WEB = "web"
    APK = "apk"
    SYSTEM = "system"


class Operation(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    RESTORE = "restore"
    COMPLETE = "complete"
    REOPEN = "reopen"
    ARCHIVE = "archive"
    UNARCHIVE = "unarchive"
    MOVE = "move"
    LOGIN = "login"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    SETUP = "setup"
    PASSWORD_CHANGE = "password_change"  # noqa: S105  # nosec B105
    PASSWORD_RECOVERY = "password_recovery"  # noqa: S105  # nosec B105
    PAIRING = "pairing"
    DEVICE_REVOKE = "device_revoke"
    DEVICE_RENAME = "device_rename"
    SYNC = "sync"
    CONFLICT_RESOLVE = "conflict_resolve"
    BACKUP = "backup"
    BACKUP_RESTORE = "backup_restore"
    SETTINGS_CHANGE = "settings_change"
    SYSTEM_UPDATE = "system_update"


OPERATION_LABELS: dict[str, str] = {
    Operation.CREATE: "Cadastro",
    Operation.UPDATE: "Alteração",
    Operation.DELETE: "Exclusão",
    Operation.RESTORE: "Restauração",
    Operation.COMPLETE: "Conclusão",
    Operation.REOPEN: "Reabertura",
    Operation.ARCHIVE: "Arquivamento",
    Operation.UNARCHIVE: "Desarquivamento",
    Operation.MOVE: "Movimentação",
    Operation.LOGIN: "Login",
    Operation.LOGIN_FAILED: "Tentativa de acesso",
    Operation.LOGOUT: "Logout",
    Operation.SETUP: "Configuração inicial",
    Operation.PASSWORD_CHANGE: "Alteração de senha",
    Operation.PASSWORD_RECOVERY: "Recuperação de senha",
    Operation.PAIRING: "Pareamento",
    Operation.DEVICE_REVOKE: "Revogação de dispositivo",
    Operation.DEVICE_RENAME: "Renomeação de dispositivo",
    Operation.SYNC: "Sincronização",
    Operation.CONFLICT_RESOLVE: "Resolução de conflito",
    Operation.BACKUP: "Backup",
    Operation.BACKUP_RESTORE: "Restauração de backup",
    Operation.SETTINGS_CHANGE: "Alteração de configuração",
    Operation.SYSTEM_UPDATE: "Atualização do sistema",
}

ENTITY_LABELS: dict[str, str] = {
    "tasks": "Tarefa",
    "subtasks": "Subtarefa",
    "projects": "Lista/Projeto",
    "categories": "Categoria",
    "tags": "Etiqueta",
    "task_tags": "Etiqueta da tarefa",
    "reminders": "Lembrete",
    "recurrence_rules": "Recorrência",
    "focus_sessions": "Sessão de foco",
    "attachments": "Anexo",
    "settings": "Configuração",
    "users": "Usuário",
    "devices": "Dispositivo",
    "backups": "Backup",
    "system": "Sistema",
}

# Limites de validação compartilhados.
TITLE_MAX_LENGTH = 200
DESCRIPTION_MAX_LENGTH = 10_000
NAME_MAX_LENGTH = 80
COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"
DEFAULT_COLOR = "#2563EB"

# Similaridade mínima (0-100) para avisar sobre possível tarefa duplicada.
DUPLICATE_SIMILARITY_THRESHOLD = 85
