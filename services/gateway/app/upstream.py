from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class User:
    id: int
    email: str


class UpstreamUnavailable(Exception):
    """Сервис пользователей недоступен."""


class UserServiceClient:
    def __init__(self, base_url: str, timeout: float = 3.0, transport=None) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport

    def list_users(self) -> list[User]:
        try:
            with httpx.Client(
                base_url=self._base_url,
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = client.get("/users")
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise UpstreamUnavailable(str(exc)) from exc

        return [User(id=u["id"], email=u["email"]) for u in response.json()]
