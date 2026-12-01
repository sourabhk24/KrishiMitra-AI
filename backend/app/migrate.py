"""Minimal SQL migration runner.

Applies, in order and at most once each:
    000_baseline   = db/schema.sql
    NNN_<name>     = db/migrations/NNN_<name>.sql
Each file runs in its own transaction together with its bookkeeping row in
`schema_migrations`, so a failing migration leaves nothing half-applied.

    python -m app.migrate            # apply pending
    python -m app.migrate --status   # list applied / pending
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg

from .config import settings

BOOKKEEPING = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


def migration_files(db_dir: Path) -> list[tuple[str, Path]]:
    files = [("000_baseline", db_dir / "schema.sql")]
    files += [(p.stem, p) for p in sorted((db_dir / "migrations").glob("[0-9][0-9][0-9]_*.sql"))]
    return files


def applied_versions(conn) -> set[str]:
    conn.execute(BOOKKEEPING)
    return {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}


def migrate(dsn: str | None = None, db_dir: Path | None = None, log=print) -> list[str]:
    """Apply pending migrations; returns the versions applied."""
    dsn = dsn or settings.psycopg_url
    db_dir = db_dir or settings.db_dir
    done = []
    with psycopg.connect(dsn, autocommit=True) as conn:
        already = applied_versions(conn)
        for version, path in migration_files(db_dir):
            if version in already:
                continue
            log(f"applying {version} ({path.name})")
            with conn.transaction():
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            done.append(version)
    log(f"{len(done)} migration(s) applied" if done else "database is up to date")
    return done


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.migrate")
    p.add_argument("--status", action="store_true", help="show applied/pending without changing anything")
    args = p.parse_args(argv)
    if args.status:
        with psycopg.connect(settings.psycopg_url, autocommit=True) as conn:
            already = applied_versions(conn)
        for version, path in migration_files(settings.db_dir):
            print(f"{'applied' if version in already else 'PENDING':8} {version}  ({path.name})")
        return 0
    migrate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
