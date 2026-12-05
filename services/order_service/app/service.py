import threading
from datetime import UTC, datetime

from .errors import (
    InvalidTransition,
    OrderNotFound,
    UserNotFound,
    ValidationError,
)
from .models import Item, Order

TRANSITIONS: dict[str, set[str]] = {
    "NEW": {"PAID", "CANCELLED"},
    "PAID": {"SHIPPED", "CANCELLED"},
    "SHIPPED": set(),
    "CANCELLED": set(),
}


class UserChecker:
    def exists(self, user_id: int) -> bool:
        raise NotImplementedError


class OrderService:
    def __init__(self, users: UserChecker, clock=None) -> None:
        self._users = users
        self._clock = clock or (lambda: datetime.now(UTC))
        self._lock = threading.RLock()
        self._next_id = 1
        self._orders: dict[int, Order] = {}

    def create(self, user_id: int, items: list[Item]) -> Order:
        if not self._users.exists(user_id):
            raise UserNotFound(user_id)
        if not items:
            raise ValidationError("order must contain at least one item")
        for item in items:
            if item.quantity <= 0 or item.price <= 0:
                raise ValidationError(f"quantity and price must be positive: {item.sku}")

        with self._lock:
            order = Order(
                id=self._next_id,
                user_id=user_id,
                items=list(items),
                created_at=self._clock(),
            )
            self._orders[order.id] = order
            self._next_id += 1
            return order

    def get(self, order_id: int) -> Order:
        with self._lock:
            try:
                return self._orders[order_id]
            except KeyError:
                raise OrderNotFound(order_id) from None

    def transition(self, order_id: int, target: str) -> Order:
        with self._lock:
            order = self.get(order_id)
            if target not in TRANSITIONS.get(order.status, set()):
                raise InvalidTransition(f"{order.status} -> {target}")
            order.status = target
            return order

    def list_by_user(self, user_id: int) -> list[Order]:
        with self._lock:
            return [
                o for o in sorted(self._orders.values(), key=lambda o: o.id) if o.user_id == user_id
            ]
