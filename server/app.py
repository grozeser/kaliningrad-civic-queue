from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from server.db import connect
from server.routing import CATEGORIES, suggest

app = FastAPI(title="Калининград — учебные обращения", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1200)]
Category = Literal["roads", "lighting", "waste"]

CASE_QUERY = """
SELECT c.*, a.label AS address, ST_X(a.point) AS lng, ST_Y(a.point) AS lat
FROM cases c JOIN addresses a ON a.id = c.address_id
"""

TRANSITIONS = {"assigned": "active", "active": "closed"}


class DescriptionBody(BaseModel):
    description: Description


class CreateCase(DescriptionBody):
    address_id: int


class Assign(BaseModel):
    category: Category
    version: int


class Status(BaseModel):
    status: Literal["active", "closed"]
    version: int


@app.middleware("http")
async def response_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; "
        "img-src 'self' data: blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.get("/api/categories")
def categories():
    return CATEGORIES


@app.get("/api/addresses")
def addresses(q: Annotated[str, Query(max_length=100)] = ""):
    with connect() as db:
        return db.execute(
            """SELECT id, label, ST_X(point) AS lng, ST_Y(point) AS lat FROM addresses
               WHERE strpos(lower(label), lower(%s)) > 0 OR %s = ''
               ORDER BY label LIMIT 30""",
            (q.strip(), q.strip()),
        ).fetchall()


@app.get("/api/cases")
def cases():
    with connect() as db:
        return db.execute(CASE_QUERY + " ORDER BY c.id DESC").fetchall()


def case_details(db, case_id):
    row = db.execute(CASE_QUERY + " WHERE c.id = %s", (case_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Обращение не найдено")
    row["events"] = db.execute(
        "SELECT status, category, kind, occurred_at FROM events WHERE case_id = %s ORDER BY id",
        (case_id,),
    ).fetchall()
    return row


@app.get("/api/cases/{case_id}")
def get_case(case_id: int):
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return case_details(db, case_id)


def record_event(db, case_id, status, category, kind):
    db.execute(
        "INSERT INTO events (case_id, status, category, kind) VALUES (%s, %s, %s, %s)",
        (case_id, status, category, kind),
    )


@app.post("/api/cases", status_code=201)
def create_case(body: CreateCase):
    with connect() as db:
        row = db.execute(
            """INSERT INTO cases (address_id, description)
               SELECT id, %s FROM addresses WHERE id = %s RETURNING id""",
            (body.description, body.address_id),
        ).fetchone()
        if not row:
            raise HTTPException(422, "Адрес отсутствует в справочнике")
        record_event(db, row["id"], "new", None, "created")
        return case_details(db, row["id"])


def locked_case(db, case_id, version):
    row = db.execute("SELECT * FROM cases WHERE id = %s FOR UPDATE", (case_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Обращение не найдено")
    if row["version"] != version:
        raise HTTPException(409, "Обращение уже изменилось. Откройте его заново.")
    return row


@app.put("/api/cases/{case_id}/assignment")
def assign(case_id: int, body: Assign):
    with connect() as db:
        row = locked_case(db, case_id, body.version)
        if row["status"] == "closed":
            raise HTTPException(409, "Обращение закрыто")
        if row["category"] == body.category:
            return case_details(db, case_id)
        status = "assigned" if row["status"] == "new" else row["status"]
        db.execute(
            "UPDATE cases SET status = %s, category = %s, version = version + 1 WHERE id = %s",
            (status, body.category, case_id),
        )
        record_event(db, case_id, status, body.category, "assignment")
        return case_details(db, case_id)


@app.put("/api/cases/{case_id}/status")
def update_status(case_id: int, body: Status):
    with connect() as db:
        row = locked_case(db, case_id, body.version)
        if TRANSITIONS.get(row["status"]) != body.status:
            raise HTTPException(409, "Недопустимый переход статуса")
        db.execute(
            "UPDATE cases SET status = %s, version = version + 1 WHERE id = %s",
            (body.status, case_id),
        )
        record_event(db, case_id, body.status, row["category"], "status")
        return case_details(db, case_id)


@app.post("/api/suggestion")
def model_suggestion(body: DescriptionBody):
    return suggest(body.description)


if Path("dist").is_dir():
    app.mount("/", StaticFiles(directory="dist", html=True), name="ui")
