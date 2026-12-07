"""Manage API users from the command line (run from backend/).

    python -m app.users create <username> --role admin [--full-name "..."]   # asks for password
    python -m app.users list
    python -m app.users set-password <username>
    python -m app.users deactivate <username>
    python -m app.users activate <username>

Passwords are typed at a hidden prompt (never passed as arguments, so they
don't end up in shell history).
"""

from __future__ import annotations

import argparse
import getpass
import re
import sys

from sqlalchemy import MetaData, create_engine, select
from sqlalchemy.exc import IntegrityError

from .auth import MIN_PASSWORD_LEN, ROLES, hash_password
from .config import settings

USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,32}$")


def _users_table(engine):
    md = MetaData()
    md.reflect(bind=engine, only=["users"])
    return md.tables["users"]


def _ask_password() -> str:
    while True:
        pw = getpass.getpass("Password: ")
        if len(pw) < MIN_PASSWORD_LEN:
            print(f"  at least {MIN_PASSWORD_LEN} characters, please")
            continue
        if pw != getpass.getpass("Repeat password: "):
            print("  passwords don't match")
            continue
        return pw


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.users", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("username")
    c.add_argument("--role", choices=ROLES, default="viewer")
    c.add_argument("--full-name")
    sub.add_parser("list")
    for name in ("set-password", "deactivate", "activate"):
        sub.add_parser(name).add_argument("username")
    args = p.parse_args(argv)

    engine = create_engine(settings.database_url)
    users = _users_table(engine)
    username = getattr(args, "username", "").strip().lower()

    if args.cmd == "list":
        with engine.connect() as conn:
            rows = conn.execute(select(users.c.username, users.c.role, users.c.is_active,
                                       users.c.full_name, users.c.last_login_at)
                                .order_by(users.c.username)).all()
        for u in rows:
            print(f"{u.username:20} {u.role:7} {'active' if u.is_active else 'DISABLED':9} "
                  f"{u.full_name or '':25} last login: {u.last_login_at or '-'}")
        print(f"{len(rows)} user(s)")
        return 0

    if args.cmd == "create":
        if not USERNAME_RE.match(username):
            print("username: 3-32 chars, lowercase letters, digits, . _ -", file=sys.stderr)
            return 2
        pw = _ask_password()
        try:
            with engine.begin() as conn:
                conn.execute(users.insert().values(username=username, role=args.role,
                                                   full_name=args.full_name, password_hash=hash_password(pw)))
        except IntegrityError:
            print(f"user {username!r} already exists", file=sys.stderr)
            return 1
        print(f"created {username} ({args.role})")
        return 0

    values = {"set-password": lambda: {"password_hash": hash_password(_ask_password()),
                                       "failed_attempts": 0, "locked_until": None},   # also unlocks
              "deactivate": lambda: {"is_active": False},
              "activate": lambda: {"is_active": True}}[args.cmd]()
    with engine.begin() as conn:
        n = conn.execute(users.update().where(users.c.username == username).values(**values)).rowcount
    if not n:
        print(f"no user {username!r}", file=sys.stderr)
        return 1
    print(f"{args.cmd}: {username} ✔")
    return 0


if __name__ == "__main__":
    sys.exit(main())
