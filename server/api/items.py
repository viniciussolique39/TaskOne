import json
from datetime import date
from sqlite3 import Connection
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from server.services.auth import require_session
from server.services.store import audit, transaction

Kind = Literal["tarefa", "lista", "projeto", "categoria", "etiqueta", "lembrete"]
Status = Literal["pendente", "andamento", "concluida", "arquivada"]
router = APIRouter(dependencies=[Depends(require_session)])


class Item(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)
    due: date | None = None
    status: Status = "pendente"

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Informe um título.")
        return value.strip()


class Create(Item):
    operation_id: UUID


class Update(Item):
    version: int = Field(ge=1)


class Removal(BaseModel):
    version: int = Field(ge=1)
    deleted: bool


def find(db: Connection, kind: Kind, item_id: UUID) -> dict:
    record = db.execute("SELECT * FROM items WHERE id=? AND kind=?",
                        (str(item_id), kind)).fetchone()
    if not record:
        raise HTTPException(404, "Registro não encontrado.")
    return dict(record)


def verify_version(record: dict, version: int) -> None:
    if record["version"] != version:
        raise HTTPException(409, "O registro mudou. Recarregue a página.")


@router.get("/items/{kind}")
def listing(kind: Kind, deleted: bool = False) -> list[dict]:
    with transaction() as db:
        rows = db.execute(
            """SELECT * FROM items WHERE kind=? AND (deleted_at IS NOT NULL)=?
               ORDER BY title COLLATE NOCASE, id""", (kind, deleted),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/items/{kind}", status_code=201)
def create(kind: Kind, data: Create) -> dict:
    identifier = uuid4()
    operation_id = str(data.operation_id)
    payload = json.dumps([kind, data.model_dump(mode="json")], sort_keys=True)
    with transaction() as db:
        operation = db.execute(
            "SELECT payload,result FROM create_operations WHERE operation_id=?",
            (operation_id,),
        ).fetchone()
        if operation:
            if operation["payload"] != payload:
                raise HTTPException(409, "Identificador de operação já usado.")
            return json.loads(operation["result"])
        db.execute(
            "INSERT INTO items(id,kind,title,description,due,status) VALUES(?,?,?,?,?,?)",
            (str(identifier), kind, data.title, data.description, data.due, data.status),
        )
        result = find(db, kind, identifier)
        audit(db, "cadastro", str(identifier), current=result)
        db.execute("INSERT INTO create_operations VALUES (?,?,?)",
                   (operation_id, payload, json.dumps(result)))
    return result


@router.put("/items/{kind}/{item_id}")
def update(kind: Kind, item_id: UUID, data: Update) -> dict:
    with transaction() as db:
        previous = find(db, kind, item_id)
        verify_version(previous, data.version)
        if previous["deleted_at"]:
            raise HTTPException(409, "Restaure o registro para editar.")
        db.execute(
            """UPDATE items SET title=?,description=?,due=?,status=?,version=version+1
               WHERE id=?""",
            (data.title, data.description, data.due, data.status, str(item_id)),
        )
        result = find(db, kind, item_id)
        audit(db, "alteração", str(item_id), previous, result)
    return result


@router.patch("/items/{kind}/{item_id}/trash")
def trash(kind: Kind, item_id: UUID, data: Removal) -> dict:
    with transaction() as db:
        previous = find(db, kind, item_id)
        verify_version(previous, data.version)
        if bool(previous["deleted_at"]) == data.deleted:
            return previous
        db.execute(
            """UPDATE items SET deleted_at=CASE WHEN ? THEN CURRENT_TIMESTAMP END,
               version=version+1 WHERE id=?""", (data.deleted, str(item_id)),
        )
        result = find(db, kind, item_id)
        audit(db, "exclusão" if data.deleted else "restauração",
              str(item_id), previous, result)
    return result


@router.get("/history")
def history() -> list[dict]:
    with transaction() as db:
        return [dict(row) for row in db.execute(
            "SELECT * FROM events ORDER BY rowid DESC LIMIT 200"
        )]


@router.get("/items-summary")
def items_summary(today: date) -> dict:
    kinds = ("tarefa", "lista", "projeto", "categoria", "etiqueta", "lembrete")
    active = dict.fromkeys(kinds, 0)
    deleted = dict.fromkeys(kinds, 0)
    with transaction() as db:
        for row in db.execute(
            """SELECT kind, deleted_at IS NOT NULL AS removed, COUNT(*) AS total
               FROM items GROUP BY kind, removed"""
        ):
            (deleted if row["removed"] else active)[row["kind"]] = row["total"]
        completed = db.execute(
            """SELECT COUNT(*) FROM items
               WHERE kind='tarefa' AND deleted_at IS NULL AND status='concluida'"""
        ).fetchone()[0]
        due_today = db.execute(
            """SELECT COUNT(*) FROM items WHERE kind='tarefa' AND deleted_at IS NULL
               AND status!='arquivada' AND (due IS NULL OR due<=?)""",
            (today.isoformat(),),
        ).fetchone()[0]
    return {
        "active": active,
        "deleted": deleted,
        "navigation": {
            "/": due_today,
            "/tarefas": active["tarefa"],
            "/concluidas": completed,
            "/lembretes": active["lembrete"],
            "/lixeira": sum(deleted.values()),
        },
    }
