"""Login + authorization for the API.

- Passwords: scrypt (Python stdlib), random 16-byte salt per user.
- Tokens:    signed JWT (HS256) with an expiry; sent as `Authorization: Bearer <token>`.
- Roles:     viewer (read only) < staff (read + write) < admin (+ users, alert runs).

Every request re-loads the user from the database, so deactivating a user or
changing their role takes effect immediately, even for tokens already issued.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints
from sqlalchemy import select

ROLES = ("viewer", "staff", "admin")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
MIN_PASSWORD_LEN = 8
MAX_FAILED = 5          # wrong passwords in a row before the account is locked
LOCK_MINUTES = 15
JWT_ALG = "HS256"

# ----------------------------------------------------------------- passwords

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${b64(salt)}${b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, expected = stored.split("$")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt),
                            n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(dk, base64.b64decode(expected))
    except (ValueError, TypeError):
        return False


# Used when the username doesn't exist, so a wrong username takes as long as
# a wrong password (doesn't reveal which usernames exist).
_DUMMY_HASH = hash_password("not-a-real-password")

# ----------------------------------------------------------------- tokens


def create_token(user: dict, secret: str, minutes: int) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": user["username"], "uid": user["user_id"], "role": user["role"],
                       "iat": now, "exp": now + timedelta(minutes=minutes)}, secret, algorithm=JWT_ALG)


# ----------------------------------------------------------------- dependencies

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token", auto_error=False)
PUBLIC_USER_COLS = ("user_id", "username", "full_name", "role", "is_active", "created_at", "last_login_at")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


def current_user(request: Request, token: Annotated[str | None, Depends(oauth2_scheme)]) -> dict:
    if not token:
        raise _unauthorized("not logged in")
    try:
        claims = jwt.decode(token, request.app.state.jwt_secret, algorithms=[JWT_ALG])
    except jwt.ExpiredSignatureError:
        raise _unauthorized("session expired, please log in again")
    except jwt.InvalidTokenError:
        raise _unauthorized("invalid token")
    if claims.get("kind") == "farmer":   # farmer app tokens only work on /farmer/*
        raise _unauthorized("farmer sign-ins can't use the staff API")

    users = request.app.state.db.tables["users"]
    with request.app.state.db.engine.connect() as conn:
        user = conn.execute(select(*(users.c[c] for c in PUBLIC_USER_COLS))
                            .where(users.c.user_id == claims.get("uid"))).mappings().first()
    if user is None or not user["is_active"]:
        raise _unauthorized("account disabled or removed")
    return dict(user)


CurrentUser = Annotated[dict, Depends(current_user)]


def authorize(request: Request, user: CurrentUser) -> dict:
    """Router-wide guard: any logged-in user may read; viewers may not write."""
    if request.method not in SAFE_METHODS and user["role"] == "viewer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "viewer accounts are read-only")
    return user


def require_admin(user: CurrentUser) -> dict:
    if user["role"] != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin only")
    return user


# ----------------------------------------------------------------- API models

# Normalise (strip + lowercase) BEFORE the pattern check, so "Asha.K " is accepted as "asha.k".
Username = Annotated[str, BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
                     StringConstraints(pattern=r"^[a-z0-9._-]{3,32}$")]
Password = Annotated[str, Field(min_length=MIN_PASSWORD_LEN, max_length=128)]
Role = Annotated[str, Field(pattern="^(viewer|staff|admin)$")]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserCreate(_In):
    username: Username
    password: Password
    role: Role = "viewer"
    full_name: str | None = None


class UserUpdate(_In):
    role: Role | None = None
    is_active: bool | None = None
    full_name: str | None = None
    password: Password | None = None


class PasswordChange(_In):
    current_password: str
    new_password: Password


class UserOut(BaseModel):
    user_id: int
    username: str
    full_name: str | None
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


# ----------------------------------------------------------------- router


def build(db) -> APIRouter:
    users = db.tables["users"]
    router = APIRouter(prefix="/auth", tags=["auth"])
    public = [users.c[c] for c in PUBLIC_USER_COLS]

    def get_user(conn, username: str) -> dict:
        row = conn.execute(select(*public).where(users.c.username == username.lower())).mappings().first()
        if row is None:
            raise HTTPException(404, f"no user {username!r}")
        return dict(row)

    @router.post("/token", response_model=TokenOut, summary="Log in (username + password → access token)")
    def login(request: Request, form: Annotated[OAuth2PasswordRequestForm, Depends()]):
        # Raise only after the block: the failed-attempt count must be committed.
        error = None
        with db.engine.begin() as conn:
            row = conn.execute(select(users).where(users.c.username == form.username.strip().lower())
                               ).mappings().first()
            now = datetime.now(timezone.utc)
            ok = verify_password(form.password, row["password_hash"] if row else _DUMMY_HASH)
            if row and row["locked_until"] and row["locked_until"] > now:
                error = "too many wrong passwords; try again later"
            elif not (row and ok and row["is_active"]):
                error = "wrong username or password"
                if row and not ok:
                    failed = row["failed_attempts"] + 1
                    locked = now + timedelta(minutes=LOCK_MINUTES) if failed >= MAX_FAILED else None
                    conn.execute(users.update().where(users.c.user_id == row["user_id"])
                                 .values(failed_attempts=0 if locked else failed, locked_until=locked))
                    if locked:
                        error = "too many wrong passwords; try again later"
            else:
                conn.execute(users.update().where(users.c.user_id == row["user_id"])
                             .values(last_login_at=now, failed_attempts=0, locked_until=None))
                user = get_user(conn, row["username"])
        if error:
            raise _unauthorized(error)
        minutes = request.app.state.token_minutes
        return {"access_token": create_token(user, request.app.state.jwt_secret, minutes),
                "expires_in": minutes * 60, "user": user}

    @router.get("/me", response_model=UserOut, summary="Who am I")
    def me(user: CurrentUser):
        return user

    @router.post("/me/password", status_code=204, summary="Change my password")
    def change_my_password(body: PasswordChange, user: CurrentUser):
        with db.engine.begin() as conn:
            stored = conn.execute(select(users.c.password_hash)
                                  .where(users.c.user_id == user["user_id"])).scalar_one()
            if not verify_password(body.current_password, stored):
                raise HTTPException(400, "current password is wrong")
            conn.execute(users.update().where(users.c.user_id == user["user_id"])
                         .values(password_hash=hash_password(body.new_password)))

    @router.get("/users", response_model=list[UserOut], summary="List users (admin)",
                dependencies=[Depends(require_admin)])
    def list_users():
        with db.engine.connect() as conn:
            return [dict(r) for r in conn.execute(select(*public).order_by(users.c.username)).mappings()]

    @router.post("/users", response_model=UserOut, status_code=201, summary="Create user (admin)",
                 dependencies=[Depends(require_admin)])
    def create_user(body: UserCreate):
        with db.engine.begin() as conn:
            row = conn.execute(users.insert().values(
                username=body.username, full_name=body.full_name, role=body.role,
                password_hash=hash_password(body.password)).returning(*public)).mappings().one()
        return dict(row)

    @router.patch("/users/{username}", response_model=UserOut, summary="Update user: role, active, password (admin)")
    def update_user(username: str, body: UserUpdate, admin: Annotated[dict, Depends(require_admin)]):
        values = body.model_dump(exclude_unset=True)
        if username.lower() == admin["username"] and (values.get("is_active") is False
                                                      or values.get("role", "admin") != "admin"):
            raise HTTPException(400, "you cannot deactivate or demote your own account")
        if "password" in values:   # a new password also unlocks a locked account
            values |= {"password_hash": hash_password(values.pop("password")),
                       "failed_attempts": 0, "locked_until": None}
        with db.engine.begin() as conn:
            target = get_user(conn, username)
            if values:
                conn.execute(users.update().where(users.c.user_id == target["user_id"]).values(**values))
            return get_user(conn, username)

    return router
