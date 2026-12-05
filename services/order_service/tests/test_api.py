import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.service import OrderService


@pytest.fixture()
def client():
    app.state.service = OrderService(app.state.service._users)
    return TestClient(app)


def test_create_order(client):
    payload = {"user_id": 1, "items": [{"sku": "A", "quantity": 2, "price": 300}]}
    r = client.post("/orders", json=payload)
    assert r.status_code == 201
    assert r.json()["status"] == "NEW"


def test_create_order_validation(client):
    payload = {"user_id": 1, "items": [{"sku": "A", "quantity": 0, "price": 300}]}
    r = client.post("/orders", json=payload)
    assert r.status_code == 422


def test_create_order_bad_user(client):
    payload = {"user_id": 0, "items": [{"sku": "A", "quantity": 1, "price": 1}]}
    r = client.post("/orders", json=payload)
    assert r.status_code == 422


def test_status_flow(client):
    payload = {"user_id": 1, "items": [{"sku": "A", "quantity": 1, "price": 1}]}
    created = client.post("/orders", json=payload).json()
    paid = client.post(f"/orders/{created['id']}/status/paid")
    assert paid.status_code == 200 and paid.json()["status"] == "PAID"

    bad = client.post(f"/orders/{created['id']}/status/shipped")
    assert bad.status_code == 200

    forbidden = client.post(f"/orders/{created['id']}/status/new")
    assert forbidden.status_code == 409


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}
