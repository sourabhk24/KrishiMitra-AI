"""Farmer app sign-in: mobile number + 6-digit PIN.

Staff hand out PINs (no SMS costs):

    python -m app.farmer_pins set KMF00003       # new random PIN, printed once
    python -m app.farmer_pins list
    python -m app.farmer_pins revoke KMF00003

Farmer tokens are JWTs with kind="farmer". They only work on /farmer/*;
staff endpoints reject them, and farmer endpoints reject staff tokens.
After MAX_FAILED wrong PINs the login is locked for LOCK_MINUTES.
"""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Table, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection

from .auth import JWT_ALG, _DUMMY_HASH, hash_password, verify_password

PIN_RE = re.compile(r"^\d{6}$")
MAX_FAILED = 5
LOCK_MINUTES = 15
TOKEN_DAYS = 30          # farmers stay signed in on their phone for a month


def new_pin() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def set_pin(conn: Connection, logins: Table, farmer_id: str, pin: str) -> None:
    values = {"pin_hash": hash_password(pin), "failed_attempts": 0, "locked_until": None}
    conn.execute(pg_insert(logins).values(farmer_id=farmer_id, **values)
                 .on_conflict_do_update(index_elements=["farmer_id"], set_=values))


def mobile_digits(text: str) -> str:
    """Last 10 digits, so '+91 87667 08777' matches '8766708777'."""
    return re.sub(r"\D", "", text or "")[-10:]


class LoginFailed(Exception):
    pass


def check_login(conn: Connection, tables: dict[str, Table], mobile: str, pin: str) -> dict:
    """Returns the farmer row, or raises LoginFailed with a farmer-facing reason."""
    farmers, logins = tables["farmers"], tables["farmer_logins"]
    row = conn.execute(select(farmers.c.farmer_id, farmers.c.farmer_name, logins)
                       .join(logins, logins.c.farmer_id == farmers.c.farmer_id)
                       .where(farmers.c.mobile_number == mobile_digits(mobile))).mappings().first()
    now = datetime.now(timezone.utc)
    if row and row["locked_until"] and row["locked_until"] > now:
        raise LoginFailed("too many wrong PINs; try again later")
    ok = verify_password(pin, row["pin_hash"] if row else _DUMMY_HASH) and bool(PIN_RE.match(pin))
    if not row:
        raise LoginFailed("wrong mobile number or PIN")
    where = logins.c.farmer_id == row["farmer_id"]
    if not ok:
        failed = row["failed_attempts"] + 1
        locked = now + timedelta(minutes=LOCK_MINUTES) if failed >= MAX_FAILED else None
        conn.execute(logins.update().where(where).values(
            failed_attempts=0 if locked else failed, locked_until=locked))
        raise LoginFailed("too many wrong PINs; try again later" if locked else "wrong mobile number or PIN")
    conn.execute(logins.update().where(where).values(failed_attempts=0, locked_until=None, last_login_at=now))
    return {"farmer_id": row["farmer_id"], "farmer_name": row["farmer_name"]}


def create_farmer_token(farmer_id: str, secret: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": farmer_id, "kind": "farmer", "iat": now, "exp": now + timedelta(days=TOKEN_DAYS)},
                      secret, algorithm=JWT_ALG)


_bearer = HTTPBearer(auto_error=False, scheme_name="FarmerPIN")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


def current_farmer(request: Request,
                   creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> dict:
    """The signed-in farmer. Router-wide guard for /farmer/* (except /farmer/login)."""
    if not creds:
        raise _unauthorized("not signed in")
    try:
        claims = jwt.decode(creds.credentials, request.app.state.jwt_secret, algorithms=[JWT_ALG])
    except jwt.ExpiredSignatureError:
        raise _unauthorized("session expired, please sign in again")
    except jwt.InvalidTokenError:
        raise _unauthorized("invalid token")
    if claims.get("kind") != "farmer":
        raise _unauthorized("not a farmer sign-in")

    t = request.app.state.db.tables
    farmers, logins = t["farmers"], t["farmer_logins"]
    with request.app.state.db.engine.connect() as conn:
        farmer = conn.execute(select(farmers).join(logins, logins.c.farmer_id == farmers.c.farmer_id)
                              .where(farmers.c.farmer_id == claims.get("sub"))).mappings().first()
    if farmer is None:   # PIN revoked or farmer removed
        raise _unauthorized("sign-in no longer valid, ask for a new PIN")
    return dict(farmer)


CurrentFarmer = Annotated[dict, Depends(current_farmer)]
