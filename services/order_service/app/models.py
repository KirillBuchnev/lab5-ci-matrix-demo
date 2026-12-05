from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Item:
    sku: str
    quantity: int
    price: int

    @property
    def total(self) -> int:
        return self.quantity * self.price


@dataclass
class Order:
    id: int
    user_id: int
    items: list[Item] = field(default_factory=list)
    status: str = "NEW"
    created_at: datetime | None = None

    @property
    def total(self) -> int:
        return sum(i.total for i in self.items)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "items": [i.__dict__ for i in self.items],
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
