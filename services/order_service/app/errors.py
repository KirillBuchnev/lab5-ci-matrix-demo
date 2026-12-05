class UserNotFound(Exception):
    """Нет такого пользователя."""


class OrderNotFound(Exception):
    """Нет такого заказа."""


class ValidationError(Exception):
    """Некорректные данные заказа."""


class InvalidTransition(Exception):
    """Недопустимый переход статуса."""
