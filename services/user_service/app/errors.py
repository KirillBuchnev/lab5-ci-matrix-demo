class NotFound(Exception):
    """Пользователь не найден."""


class ValidationError(Exception):
    """Некорректные входные данные."""


class DuplicateEmail(ValidationError):
    """E-mail уже зарегистрирован."""
