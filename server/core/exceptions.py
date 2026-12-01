"""Exceções de domínio do TaskOne."""


class TaskOneError(Exception):
    """Erro de negócio com mensagem apresentável ao usuário."""


class ValidationError(TaskOneError):
    pass


class NotFoundError(TaskOneError):
    pass


class AuthenticationError(TaskOneError):
    pass


class AccountLockedError(AuthenticationError):
    pass


class ConflictError(TaskOneError):
    pass
