import re
import threading

from .errors import DuplicateEmail, NotFound, ValidationError
from .models import User

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class UserStore:
    """Потокобезопасный in-memory реестр пользователей."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._next_id = 1
        self._items: dict[int, User] = {}

    def create(self, email: str, name: str) -> User:
        email = (email or "").strip().lower()
        name = (name or "").strip()

        if not EMAIL_RE.match(email):
            raise ValidationError(f"invalid email: {email!r}")
        if not name:
            raise ValidationError("name must not be empty")

        with self._lock:
            if any(u.email == email for u in self._items.values()):
                raise DuplicateEmail(email)
            user = User(id=self._next_id, email=email, name=name)
            self._items[user.id] = user
            self._next_id += 1
            return user

    def get(self, user_id: int) -> User:
        with self._lock:
            try:
                return self._items[user_id]
            except KeyError:
                raise NotFound(user_id) from None

    def list(self) -> list[User]:
        with self._lock:
            return [self._items[i] for i in sorted(self._items)]

    def delete(self, user_id: int) -> None:
        with self._lock:
            if user_id not in self._items:
                raise NotFound(user_id)
            del self._items[user_id]

    def count(self) -> int:
        with self._lock:
            return len(self._items)
