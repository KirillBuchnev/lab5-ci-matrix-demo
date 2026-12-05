from fastapi import FastAPI, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .errors import DuplicateEmail, NotFound, ValidationError
from .store import UserStore

app = FastAPI(title="user-service", version="1.0.0")


def get_store() -> UserStore:
    return app.state.store


app.state.store = UserStore()


class CreateUserRequest(BaseModel):
    email: str
    name: str


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.get("/users")
def list_users() -> list[dict]:
    return [u.to_dict() for u in get_store().list()]


@app.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(payload: CreateUserRequest) -> dict:
    try:
        user = get_store().create(payload.email, payload.name)
    except DuplicateEmail as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return user.to_dict()


@app.get("/users/{user_id}")
def get_user(user_id: int) -> dict:
    try:
        return get_store().get(user_id).to_dict()
    except NotFound as exc:
        raise HTTPException(status_code=404, detail="user not found") from exc


@app.exception_handler(NotFound)
def _not_found(_request, _exc):
    return JSONResponse(status_code=404, content={"error": "user not found"})
