from datetime import UTC, datetime

import pytest

from app.errors import InvalidTransition, OrderNotFound, UserNotFound, ValidationError
from app.models import Item
from app.service import OrderService, UserChecker


class FakeUsers(UserChecker):
    def __init__(self, known=(1, 2)):
        self._known = set(known)

    def exists(self, user_id: int) -> bool:
        return user_id in self._known


def make_service() -> OrderService:
    return OrderService(FakeUsers(), clock=lambda: datetime(2026, 12, 5, 10, 0, tzinfo=UTC))


def item(sku="A-1", qty=1, price=100) -> Item:
    return Item(sku=sku, quantity=qty, price=price)


def test_create_order():
    order = make_service().create(1, [item(qty=2, price=500), item("B-7", 1, 1200)])
    assert order.status == "NEW"
    assert order.total == 2200
    assert order.created_at is not None


def test_unknown_user():
    with pytest.raises(UserNotFound):
        make_service().create(99, [item()])


def test_empty_items():
    with pytest.raises(ValidationError, match="at least one"):
        make_service().create(1, [])


@pytest.mark.parametrize("bad", [item(qty=0), item(price=0), item(qty=-1)])
def test_invalid_amounts(bad):
    with pytest.raises(ValidationError):
        make_service().create(1, [bad])


def test_happy_path_transitions():
    svc = make_service()
    order = svc.create(1, [item()])
    assert svc.transition(order.id, "PAID").status == "PAID"
    assert svc.transition(order.id, "SHIPPED").status == "SHIPPED"


def test_forbidden_transition():
    svc = make_service()
    order = svc.create(1, [item()])
    with pytest.raises(InvalidTransition):
        svc.transition(order.id, "SHIPPED")
    svc.transition(order.id, "PAID")
    with pytest.raises(InvalidTransition):
        svc.transition(order.id, "PAID")


def test_terminal_state_is_locked():
    svc = make_service()
    order = svc.create(1, [item()])
    svc.transition(order.id, "PAID")
    svc.transition(order.id, "SHIPPED")
    with pytest.raises(InvalidTransition):
        svc.transition(order.id, "CANCELLED")


def test_list_by_user_is_ordered():
    svc = make_service()
    svc.create(1, [item()])
    svc.create(2, [item()])
    svc.create(1, [item()])
    orders = svc.list_by_user(1)
    assert len(orders) == 2
    assert orders[0].id < orders[1].id


def test_get_unknown_order():
    with pytest.raises(OrderNotFound):
        make_service().get(42)
