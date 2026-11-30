import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from server.services.auth import (
    COOKIE, SESSION_SECONDS, digest, matches, password_hash, require_session,
)
from server.services.store import audit, transaction

router = APIRouter(prefix="/account")


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=256)
    remember: bool = False


class Setup(Login):
    name: str = Field(min_length=1, max_length=100)


class Recovery(Login):
    recovery: str = Field(min_length=1, max_length=100)


@router.get("/state")
def state() -> dict[str, bool]:
    with transaction() as db:
        return {"configured": db.execute("SELECT id FROM account").fetchone() is not None}


@router.post("/setup", status_code=201)
def setup(data: Setup) -> dict[str, str]:
    if len(data.password) < 12 or not data.username.strip() or not data.name.strip():
        raise HTTPException(422, "Informe nome, usuário e senha com pelo menos 12 caracteres.")
    with transaction() as db:
        if db.execute("SELECT id FROM account").fetchone():
            raise HTTPException(409, "Conta já configurada.")
        recovery = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO account(id,name,username,password,recovery) VALUES(1,?,?,?,?)",
            (data.name.strip(), data.username.strip(), password_hash(data.password),
             digest(recovery)),
        )
        audit(db, "conta criada")
    return {"recovery": recovery}


@router.post("/login")
def login(data: Login, response: Response) -> dict[str, str]:
    now = int(time.time())
    with transaction() as db:
        account = db.execute("SELECT * FROM account").fetchone()
        if not account:
            raise HTTPException(401, "Conta ainda não configurada.")
        if account["blocked_until"] > now:
            raise HTTPException(429, "Acesso temporariamente bloqueado.")
        valid = matches(data.password, account["password"])
        valid = valid and account["username"] == data.username.strip()
        if not valid:
            failures = account["failures"] + 1
            db.execute(
                "UPDATE account SET failures=?, blocked_until=?",
                (0 if failures >= 5 else failures, now + 300 if failures >= 5 else 0),
            )
            audit(db, "tentativa de login recusada")
        else:
            token = secrets.token_urlsafe(32)
            db.execute("UPDATE account SET failures=0, blocked_until=0")
            db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
            db.execute("INSERT INTO sessions VALUES (?,?,?)",
                       (digest(token), now + SESSION_SECONDS, now))
            audit(db, "login")
    if not valid:
        raise HTTPException(401, "Usuário ou senha inválidos.")
    response.set_cookie(
        COOKIE, token, httponly=True, samesite="strict",
        max_age=SESSION_SECONDS if data.remember else None,
    )
    return {"name": account["name"]}


@router.post("/recover")
def recover(data: Recovery) -> dict[str, str]:
    if len(data.password) < 12:
        raise HTTPException(422, "A nova senha precisa ter pelo menos 12 caracteres.")
    with transaction() as db:
        account = db.execute("SELECT * FROM account").fetchone()
        if not account or account["username"] != data.username.strip() or not secrets.compare_digest(
            account["recovery"], digest(data.recovery)
        ):
            raise HTTPException(401, "Dados de recuperação inválidos.")
        recovery = secrets.token_urlsafe(32)
        db.execute(
            "UPDATE account SET password=?, recovery=?, failures=0, blocked_until=0",
            (password_hash(data.password), digest(recovery)),
        )
        db.execute("DELETE FROM sessions")
        audit(db, "senha recuperada")
    return {"recovery": recovery}


@router.post("/logout")
def logout(response: Response, session: str = Depends(require_session)) -> dict:
    with transaction() as db:
        db.execute("DELETE FROM sessions WHERE digest=?", (session,))
        audit(db, "logout")
    response.delete_cookie(COOKIE)
    return {}


@router.get("/session", dependencies=[Depends(require_session)])
def session() -> dict[str, bool | str]:
    with transaction() as db:
        account = db.execute("SELECT name, username FROM account WHERE id=1").fetchone()
    return {"authenticated": True, "name": account["name"], "username": account["username"]}
