import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.upstream import UpstreamUnavailable, User, UserServiceClient


@pytest.fixture()
def client():
    return TestClient(app)


def mock_transport(handler):
    return httpx.MockTransport(handler)


def test_users_ok(client):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/users"
        return httpx.Response(200, json=[{"id": 1, "email": "a@example.com", "name": "A"}])

    client.app.state.upstream = UserServiceClient("http://users", transport=mock_transport(handler))
    r = client.get("/api/users")

    assert r.status_code == 200
    assert r.json() == {"count": 1, "items": [{"id": 1, "email": "a@example.com"}]}


def test_users_upstream_failure(client):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client.app.state.upstream = UserServiceClient("http://users", transport=mock_transport(handler))
    r = client.get("/api/users")

    assert r.status_code == 502
    assert "upstream" in r.json()["error"]


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_client_wraps_http_error():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(UpstreamUnavailable):
        UserServiceClient("http://users", transport=mock_transport(handler)).list_users()


def test_client_parses_payload():
    def handler(request):
        return httpx.Response(200, json=[{"id": 7, "email": "x@y.z", "name": "X"}])

    users = UserServiceClient("http://users", transport=mock_transport(handler)).list_users()
    assert users == [User(id=7, email="x@y.z")]
