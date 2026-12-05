import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client():
    from app.store import UserStore

    app.state.store = UserStore()
    return TestClient(app)


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_create_and_list_user(client):
    r = client.post("/users", json={"email": "py@example.com", "name": "Py"})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "py@example.com"

    listing = client.get("/users").json()
    assert any(u["id"] == body["id"] for u in listing)


def test_create_user_validation_error(client):
    r = client.post("/users", json={"email": "bad", "name": "X"})
    assert r.status_code == 422


def test_get_unknown_user_returns_404(client):
    r = client.get("/users/99999")
    assert r.status_code == 404
