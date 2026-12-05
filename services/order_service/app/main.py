from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from .errors import (
    InvalidTransition,
    OrderNotFound,
    UserNotFound,
    ValidationError,
)
from .models import Item
from .service import OrderService, UserChecker

app = FastAPI(title="order-service", version="1.0.0")


class AllowAllUsers(UserChecker):
    """В учебной системе проверка пользователя делегирована user-service."""

    def exists(self, user_id: int) -> bool:
        return user_id > 0


app.state.service = OrderService(AllowAllUsers())


def get_service() -> OrderService:
    return app.state.service


class ItemPayload(BaseModel):
    sku: str
    quantity: int
    price: int


class CreateOrderRequest(BaseModel):
    user_id: int = Field(gt=0)
    items: list[ItemPayload]


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(payload: CreateOrderRequest) -> dict:
    items = [Item(sku=i.sku, quantity=i.quantity, price=i.price) for i in payload.items]
    try:
        order = get_service().create(payload.user_id, items)
    except UserNotFound as exc:
        raise HTTPException(status_code=404, detail="user not found") from exc
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return order.to_dict()


@app.get("/orders/{order_id}")
def get_order(order_id: int) -> dict:
    try:
        return get_service().get(order_id).to_dict()
    except OrderNotFound as exc:
        raise HTTPException(status_code=404, detail="order not found") from exc


@app.post("/orders/{order_id}/status/{target}")
def change_status(order_id: int, target: str) -> dict:
    try:
        return get_service().transition(order_id, target.upper()).to_dict()
    except OrderNotFound as exc:
        raise HTTPException(status_code=404, detail="order not found") from exc
    except InvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
