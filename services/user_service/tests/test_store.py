import pytest

from app.errors import DuplicateEmail, NotFound, ValidationError
from app.store import UserStore


def test_create_normalizes_email_and_name():
    store = UserStore()
    user = store.create("  Ivan@Example.COM ", " Иван ")
    assert user.id == 1
    assert user.email == "ivan@example.com"
    assert user.name == "Иван"


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@b", "user@ domain.com"])
def test_create_rejects_invalid_email(email):
    with pytest.raises(ValidationError):
        UserStore().create(email, "Test")


def test_create_rejects_empty_name():
    with pytest.raises(ValidationError, match="name"):
        UserStore().create("ok@example.com", "   ")


def test_create_rejects_duplicate_email():
    store = UserStore()
    store.create("dup@example.com", "A")
    with pytest.raises(DuplicateEmail):
        store.create("DUP@example.com", "B")


def test_get_and_delete():
    store = UserStore()
    user = store.create("a@example.com", "A")

    assert store.get(user.id).email == "a@example.com"

    store.delete(user.id)
    with pytest.raises(NotFound):
        store.get(user.id)
    with pytest.raises(NotFound):
        store.delete(user.id)


def test_list_is_ordered_and_counted():
    store = UserStore()
    for email in ("a@example.com", "b@example.com", "c@example.com"):
        store.create(email, "U")

    ids = [u.id for u in store.list()]
    assert ids == sorted(ids)
    assert len(ids) == 3
    assert store.count() == 3
