"""Pydantic API models generated from reflected tables.

For each table we build three models:
  <Name>Create  — writable columns; NOT NULL columns without a DB default are required
  <Name>Update  — same columns, all optional (PATCH semantics)
  <Name>Read    — every column, as returned by the API
Unknown fields are rejected (extra="forbid") so typos in field names fail
loudly instead of being silently dropped.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Optional

from pydantic import BaseModel, ConfigDict, StringConstraints, create_model
from sqlalchemy import Boolean, Date, DateTime, Integer, Numeric, Table
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

# Same patterns as google_forms/Validators.js
MOBILE = Annotated[str, StringConstraints(pattern=r"^[6-9][0-9]{9}$")]
PINCODE = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{5}$")]
FIELD_TYPES: dict[str, Any] = {
    "mobile_number": MOBILE,
    "whatsapp_number": MOBILE,
    "pincode": PINCODE,
}

# Set by the database, never by clients.
SERVER_MANAGED = {"ingested_at", "created_at"}


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _ReadBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _py_type(col) -> Any:
    if col.name in FIELD_TYPES:
        return FIELD_TYPES[col.name]
    t = col.type
    if isinstance(t, ARRAY):
        return list[str]
    if isinstance(t, JSONB):
        return dict[str, Any]
    if isinstance(t, Boolean):
        return bool
    if isinstance(t, Integer):          # SMALLINT / INTEGER / BIGINT
        return int
    if isinstance(t, Numeric):          # NUMERIC(p,s)
        return float
    if isinstance(t, DateTime):
        return datetime
    if isinstance(t, Date):
        return date
    return str


def _is_generated_pk(col) -> bool:
    return col.primary_key and col.server_default is not None


def writable_columns(table: Table):
    return [c for c in table.columns if c.name not in SERVER_MANAGED and not _is_generated_pk(c)]


def build_models(table: Table, name: str) -> tuple[type[BaseModel], type[BaseModel], type[BaseModel]]:
    create_fields, update_fields, read_fields = {}, {}, {}
    for col in writable_columns(table):
        typ = _py_type(col)
        required = not col.nullable and col.server_default is None
        create_fields[col.name] = (typ, ...) if required else (Optional[typ], None)
        update_fields[col.name] = (Optional[typ], None)
    for col in table.columns:
        typ = _py_type(col)
        # Read side: don't re-validate patterns on data already in the DB.
        if col.name in FIELD_TYPES:
            typ = str
        read_fields[col.name] = (Optional[typ], None)

    create = create_model(f"{name}Create", __base__=_Base, **create_fields)
    update = create_model(f"{name}Update", __base__=_Base, **update_fields)
    read = create_model(f"{name}Read", __base__=_ReadBase, **read_fields)
    return create, update, read
