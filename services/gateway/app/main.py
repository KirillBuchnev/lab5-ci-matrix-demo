import os

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .upstream import UpstreamUnavailable, UserServiceClient

app = FastAPI(title="gateway", version="1.0.0")
app.state.upstream = UserServiceClient(os.getenv("USER_SERVICE_URL", "http://localhost:8081"))


class UserOut(BaseModel):
    id: int
    email: str


class UsersResponse(BaseModel):
    count: int
    items: list[UserOut]


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.get("/api/users", response_model=UsersResponse)
def list_users():
    try:
        users = app.state.upstream.list_users()
    except UpstreamUnavailable as exc:
        return JSONResponse(status_code=502, content={"error": f"upstream unavailable: {exc}"})
    return {"count": len(users), "items": [u.__dict__ for u in users]}
