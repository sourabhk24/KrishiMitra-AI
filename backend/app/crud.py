"""Generic CRUD over reflected tables + DB-error → HTTP mapping.

No `from __future__ import annotations` here: the route functions below are
annotated with model classes generated at runtime, and FastAPI must see the
real classes, not strings.
"""

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import Table, select
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError

from . import examples
from .db import get_conn

# ----------------------------------------------------------------- helpers


def pk_col(table: Table):
    (col,) = table.primary_key.columns
    return col


def get_or_404(conn: Connection, table: Table, key: Any) -> dict:
    row = conn.execute(select(table).where(pk_col(table) == key)).mappings().first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{table.name}: {key!r} not found")
    return dict(row)


def insert(conn: Connection, table: Table, payload: BaseModel) -> dict:
    values = payload.model_dump(exclude_unset=True)
    return dict(conn.execute(table.insert().values(**values).returning(*table.columns)).mappings().one())


def update(conn: Connection, table: Table, key: Any, payload: BaseModel) -> dict:
    values = payload.model_dump(exclude_unset=True)
    if not values:
        return get_or_404(conn, table, key)
    row = conn.execute(table.update().where(pk_col(table) == key).values(**values)
                       .returning(*table.columns)).mappings().first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{table.name}: {key!r} not found")
    return dict(row)


def delete(conn: Connection, table: Table, key: Any) -> None:
    if conn.execute(table.delete().where(pk_col(table) == key)).rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{table.name}: {key!r} not found")


def list_rows(conn: Connection, table: Table, *where, order_by=None, limit: int = 50, offset: int = 0) -> list[dict]:
    if order_by is None:
        order_by = tuple(table.primary_key.columns)
    elif not isinstance(order_by, (tuple, list)):
        order_by = (order_by,)
    stmt = select(table).where(*where).order_by(*order_by)
    return [dict(r) for r in conn.execute(stmt.limit(limit).offset(offset)).mappings()]


def paging(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)) -> dict:
    return {"limit": limit, "offset": offset}


def add_item_routes(router: APIRouter, table: Table, models: tuple, *, key_type: type = str) -> None:
    """GET/PATCH/DELETE /{key} and POST / for one table."""
    Create, Update, Read = models
    noun = table.name
    create_examples = examples.openapi(examples.CREATE, noun)
    update_examples = examples.openapi(examples.UPDATE, noun)

    @router.post("", response_model=Read, status_code=status.HTTP_201_CREATED, summary=f"Create {noun} row")
    def create_item(body: Create = Body(openapi_examples=create_examples),  # type: ignore[valid-type]
                    conn: Connection = Depends(get_conn)):
        return insert(conn, table, body)

    @router.get("/{key}", response_model=Read, summary=f"Get one {noun} row")
    def read_item(key: key_type, conn: Connection = Depends(get_conn)):  # type: ignore[valid-type]
        return get_or_404(conn, table, key)

    @router.patch("/{key}", response_model=Read, summary=f"Update {noun} row (partial)")
    def update_item(key: key_type, body: Update = Body(openapi_examples=update_examples),  # type: ignore[valid-type]
                    conn: Connection = Depends(get_conn)):
        return update(conn, table, key, body)

    @router.delete("/{key}", status_code=status.HTTP_204_NO_CONTENT, summary=f"Delete {noun} row")
    def delete_item(key: key_type, conn: Connection = Depends(get_conn)):  # type: ignore[valid-type]
        delete(conn, table, key)


# ----------------------------------------------------------------- errors

# Postgres SQLSTATE → (HTTP status, short explanation)
_PG_ERRORS = {
    "23505": (status.HTTP_409_CONFLICT, "duplicate value"),
    "23503": (status.HTTP_422_UNPROCESSABLE_CONTENT, "referenced row does not exist (or row is still referenced)"),
    "23514": (status.HTTP_422_UNPROCESSABLE_CONTENT, "value violates a check constraint"),
    "23502": (status.HTTP_422_UNPROCESSABLE_CONTENT, "required value missing"),
    "22P02": (status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid value"),
    "22003": (status.HTTP_422_UNPROCESSABLE_CONTENT, "number out of range"),
}


async def db_error_handler(request: Request, exc: DBAPIError) -> JSONResponse:
    code = getattr(exc.orig, "sqlstate", None)
    if code not in _PG_ERRORS:
        raise exc
    http_status, summary = _PG_ERRORS[code]
    diag = getattr(exc.orig, "diag", None)
    return JSONResponse(status_code=http_status, content={
        "detail": summary,
        "db_message": getattr(diag, "message_detail", None) or getattr(diag, "message_primary", None),
        "constraint": getattr(diag, "constraint_name", None),
    })
