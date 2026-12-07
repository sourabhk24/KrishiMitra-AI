"""Import Google Forms responses (CSV export) into the database (run from backend/).

    python -m app.ingest registration responses.csv [--dry-run] [--date-order dmy|mdy]
    python -m app.ingest weekly responses.csv [--dry-run]
    python -m app.ingest rejects                       # responses waiting for review

Get the CSV from the form's Responses tab (⋮ → Download responses (.csv)) or
from the linked Sheet (File → Download → CSV). Always import the whole export,
Registration first.

  * Columns are matched to fields by question title, read from
    google_forms/definitions/*.js, so there is no hand-kept mapping.
  * Answers are converted (Yes/No → bool, checkbox → list, ...) and validated
    with the same generated models as the API.
  * Each response gets a stable id (form + timestamp + mobile), so
    re-importing an export, or a newer one, never duplicates rows.
  * Weekly rows are matched to a farmer by mobile_number, and to the farmer's
    farm when they have exactly one. A reported last pruning is also stored
    in `prunings`, which the risk engine reads.
  * Anything that can't be imported is stored in `ingest_rejects` with the
    reason and retried on every later import.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import Table, delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import DBAPIError

from . import crud
from .config import REPO_ROOT
from .schemas import build_models

FORMS = ("registration", "weekly")
DEFINITIONS_DIR = REPO_ROOT / "google_forms" / "definitions"
DEFINITION_FILES = {"registration": "FarmerQuestions.js", "weekly": "WeeklyQuestions.js"}
# Table that holds one row per response of each form (the "already imported" check).
MAIN_TABLE = {"registration": "farmers", "weekly": "weekly_observations"}

TIMESTAMP_HEADER = "Timestamp"
IGNORED_HEADERS = {"Email Address", "Email address", "Score"}
IST = ZoneInfo("Asia/Kolkata")   # appsscript.json timeZone; naive timestamps are IST


class IngestError(Exception):
    """The file as a whole can't be imported (wrong form, unknown columns, ...)."""


class RowError(Exception):
    """One response can't be imported; it goes to ingest_rejects."""


# ------------------------------------------------------------ codebook

@dataclass(frozen=True)
class Question:
    field: str
    type: str
    title: str
    options: tuple[str, ...] = ()
    required: bool = False


_OBJECT = re.compile(r"\{([^{}]*)\}")
_STRING = r'("(?:[^"\\]|\\.)*")'


def _prop(body: str, name: str) -> str | None:
    m = re.search(rf"\b{name}\s*:\s*{_STRING}", body)
    return json.loads(m.group(1)) if m else None


def norm_title(title: str) -> str:
    """Match key for titles/headers: all whitespace removed.

    The definitions put a line break between the Marathi and English parts;
    Forms may keep it, turn it into a space or drop it.
    """
    return "".join(title.split())


def _js_source(path: Path) -> str:
    src = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
    return re.sub(r"^\s*//.*$", "", src, flags=re.M)


def _strings(array_body: str) -> tuple[str, ...]:
    return tuple(json.loads(s) for s in re.findall(_STRING, array_body))


def load_constants(definitions_dir: Path = DEFINITIONS_DIR) -> dict[str, tuple[str, ...]]:
    """The option lists in constants.js (DISTRICTS, CROPS, ...)."""
    src = _js_source(definitions_dir.parent / "constants.js")
    return {m[1]: _strings(m[2]) for m in re.finditer(r"const\s+(\w+)\s*=\s*\[([^\]]*)\]", src)}


def load_questions(form: str, definitions_dir: Path = DEFINITIONS_DIR) -> list[Question]:
    """Data questions (sections skipped) of a form, read from its definitions/*.js file."""
    src = _js_source(definitions_dir / DEFINITION_FILES[form])
    constants = None
    questions = []
    for m in _OBJECT.finditer(src):
        body = m.group(1)
        name, qtype, title = (_prop(body, p) for p in ("field", "type", "title"))
        if not (name and qtype and title):
            continue
        options: tuple[str, ...] = ()
        if inline := re.search(r"\boptions\s*:\s*\[([^\]]*)\]", body):
            options = _strings(inline.group(1))
        elif ref := re.search(r"\boptions\s*:\s*(\w+)", body):
            constants = constants if constants is not None else load_constants(definitions_dir)
            options = constants[ref.group(1)]
        required = bool(re.search(r"\brequired\s*:\s*true\b", body))
        questions.append(Question(name, qtype, title, options, required))
    return questions


# ------------------------------------------------------------ value parsing

_YEAR_FIRST = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$")
_YEAR_LAST = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$")
_TIMESTAMP = re.compile(r"^(?P<date>\S+)\s+(?P<h>\d{1,2}):(?P<m>\d{2})(?::(?P<s>\d{2}))?\s*(?P<ampm>[AaPp][Mm])?"
                        r"\s*(?:GMT(?P<off>[+-]\d{1,2}(?::?\d{2})?))?$")
_LATLON = re.compile(r"(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)")


def parse_date(text: str, order: str) -> date:
    text = text.strip()
    if m := _YEAR_FIRST.match(text):
        y, mo, d = map(int, m.groups())
    elif m := _YEAR_LAST.match(text):
        a, b, y = map(int, m.groups())
        d, mo = (a, b) if order == "dmy" else (b, a)
    else:
        raise ValueError(f"unreadable date {text!r}")
    return date(y, mo, d)


def parse_timestamp(text: str, order: str) -> datetime:
    """Forms CSV ('2026/12/01 6:30:00 PM GMT+5:30'), Sheets ('01/12/2026 18:30:00') or ISO."""
    text = text.strip()
    try:
        ts = datetime.fromisoformat(text)
    except ValueError:
        m = _TIMESTAMP.match(text)
        if not m:
            raise ValueError(f"unreadable timestamp {text!r}") from None
        hour = int(m["h"])
        if m["ampm"]:
            hour = hour % 12 + (12 if m["ampm"].lower() == "pm" else 0)
        ts = datetime.combine(parse_date(m["date"], order), datetime.min.time()).replace(
            hour=hour, minute=int(m["m"]), second=int(m["s"] or 0))
        if m["off"]:
            sign = -1 if m["off"][0] == "-" else 1
            hh, _, mm = m["off"][1:].partition(":")
            if not mm and len(hh) > 2:          # "+0530"
                hh, mm = hh[:-2], hh[-2:]
            ts = ts.replace(tzinfo=timezone(sign * timedelta(hours=int(hh), minutes=int(mm or 0))))
    return ts if ts.tzinfo else ts.replace(tzinfo=IST)


def detect_date_order(values) -> str | None:
    """'dmy' / 'mdy' when some day/month value is > 12, None when the file can't tell."""
    seen = set()
    for v in values:
        m = _YEAR_LAST.match(v.strip().split(" ")[0]) if v else None
        if m:
            a, b, _ = map(int, m.groups())
            if a > 12:
                seen.add("dmy")
            if b > 12:
                seen.add("mdy")
    if len(seen) > 1:
        raise IngestError("dates mix day/month/year and month/day/year; pass --date-order")
    return seen.pop() if seen else None


def convert(q: Question, raw: str | None, order: str):
    """Form answer text → Python value for the column (pydantic does the final type check)."""
    raw = (raw or "").strip()
    if not raw:
        return None
    if q.type == "yesno":
        head = raw.split("/")[0].strip().lower()
        if head in ("yes", "होय"):
            return True
        if head in ("no", "नाही"):
            return False
        raise RowError(f"{q.field}: expected Yes or No, got {raw!r}")
    if q.type == "checkbox":   # choices joined with ";" (Forms CSV download) or ", " (linked Sheet)
        return [v.strip() for v in re.split(r";|, ", raw) if v.strip()]
    if q.type == "date":
        try:
            return parse_date(raw, order)
        except ValueError as e:
            raise RowError(f"{q.field}: {e}") from None
    if q.type == "number":
        try:
            n = float(raw.replace(",", ""))
        except ValueError:
            raise RowError(f"{q.field}: not a number: {raw!r}") from None
        return int(n) if n.is_integer() else n
    return raw


def parse_lat_lon(text: str | None) -> tuple[float, float] | None:
    """'19.99, 73.78' or a Maps URL with '@19.99,73.78' / 'q=19.99,73.78'. Short links can't be read."""
    m = _LATLON.search(text or "")
    if not m:
        return None
    lat, lon = float(m[1]), float(m[2])
    return (lat, lon) if -90 <= lat <= 90 and -180 <= lon <= 180 else None


# ------------------------------------------------------------ report

@dataclass
class Report:
    form: str
    date_order: str = "dmy"
    dry_run: bool = False
    imported: int = 0
    already_imported: int = 0
    rejected: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"form": self.form, "date_order": self.date_order, "dry_run": self.dry_run,
                "imported": self.imported, "already_imported": self.already_imported,
                "rejected": self.rejected, "warnings": self.warnings}


# ------------------------------------------------------------ import

def _models(tables: dict[str, Table]) -> dict:
    return {name: build_models(tables[name], name)[0] for name in ("farmers", "farms", "weekly_observations")}


def _response_id(form: str, submitted: str, values: dict) -> str:
    key = values.get("mobile_number") or ""
    return f"{form}:" + hashlib.sha256(f"{submitted}|{key}".encode()).hexdigest()[:16]


def _columns(table: Table, values: dict) -> dict:
    return {k: v for k, v in values.items() if k in table.c}


def _import_registration(conn: Connection, t: dict, models: dict, values: dict, meta: dict, report: Report):
    farmers, farms = t["farmers"], t["farms"]
    mobile = values.get("mobile_number")
    existing = conn.execute(select(farmers.c.farmer_id).where(farmers.c.mobile_number == mobile)).scalar()
    if existing:
        raise RowError(f"mobile {mobile} is already registered as {existing} (duplicate registration)")
    farmer = crud.insert(conn, farmers, models["farmers"].model_validate(_columns(farmers, values) | meta))
    farm = _columns(farms, values) | meta | {"farmer_id": farmer["farmer_id"]}
    if latlon := parse_lat_lon(values.get("gps_location")):
        farm["latitude"], farm["longitude"] = latlon
    crud.insert(conn, farms, models["farms"].model_validate(farm))


def _farmer_and_farm(conn: Connection, t: dict, mobile: str | None) -> tuple[str | None, int, str | None]:
    """(farmer_id, number of farms, the farm_id if exactly one) for a mobile number."""
    farmer_id = conn.execute(select(t["farmers"].c.farmer_id).where(t["farmers"].c.mobile_number == mobile)).scalar()
    if farmer_id is None:
        return None, 0, None
    owned = conn.execute(select(t["farms"].c.farm_id).where(t["farms"].c.farmer_id == farmer_id)).scalars().all()
    return farmer_id, len(owned), owned[0] if len(owned) == 1 else None


def _import_weekly(conn: Connection, t: dict, models: dict, values: dict, meta: dict, report: Report):
    weekly = t["weekly_observations"]
    mobile = values.get("mobile_number")
    farmer_id, n_farms, farm_id = _farmer_and_farm(conn, t, mobile)
    if farmer_id is None:
        raise RowError(f"no registered farmer with mobile {mobile or '-'} (import Registration first)")
    if farm_id is None:
        report.warnings.append(f"{meta['source_response_id']}: {farmer_id} has {n_farms} farms; "
                               "imported without farm_id")
    row = _columns(weekly, values) | meta | {"farmer_id": farmer_id, "farm_id": farm_id}
    crud.insert(conn, weekly, models["weekly_observations"].model_validate(row))
    if farm_id:
        _record_pruning(conn, t["prunings"], farm_id, values, meta, report)


def _record_pruning(conn: Connection, prunings: Table, farm_id: str, values: dict, meta: dict, report: Report):
    """The weekly form's last pruning → `prunings`, which the risk engine reads (one row per farm × date)."""
    when, kind_text = values.get("last_pruning_date"), (values.get("last_pruning_type") or "").lower()
    if not when:
        return
    rid = meta["source_response_id"]
    kind = "back" if "back" in kind_text else "forward" if ("forward" in kind_text or "fruit" in kind_text) else None
    if kind is None:
        report.warnings.append(f"{rid}: pruning type {values.get('last_pruning_type')!r} not recognised; "
                               "pruning not recorded")
        return
    if meta["submitted_at"] and when > meta["submitted_at"].astimezone(IST).date():
        report.warnings.append(f"{rid}: last pruning {when} is after the submission date; pruning not recorded")
        return
    conn.execute(pg_insert(prunings).values(farm_id=farm_id, pruning_date=when, pruning_type=kind,
                                            notes=f"from weekly form {rid}").on_conflict_do_nothing())


IMPORTERS = {"registration": _import_registration, "weekly": _import_weekly}


def _db_reason(exc: DBAPIError) -> str:
    diag = getattr(exc.orig, "diag", None)
    return (getattr(diag, "message_detail", None) or getattr(diag, "message_primary", None)
            or str(exc.orig)).strip()


def _validation_reason(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())


def _read_columns(form: str, header: list[str]) -> tuple[str, dict[str, Question]]:
    by_title = {}
    for q in load_questions(form):
        by_title.setdefault(norm_title(q.title), q)
    ts_header, cols, unknown = None, {}, []
    for h in header:
        n = norm_title(h)
        if n == norm_title(TIMESTAMP_HEADER):
            ts_header = h
        elif n in by_title:
            cols[h] = by_title[n]
        elif n and n not in {norm_title(x) for x in IGNORED_HEADERS}:
            unknown.append(" ".join(h.split()))
    if ts_header is None:
        raise IngestError(f"no {TIMESTAMP_HEADER!r} column: is this a Google Forms response export?")
    if unknown:
        raise IngestError(f"columns not in the {form} form definition (wrong form, or the form changed): "
                          + "; ".join(unknown))
    if not cols:
        raise IngestError(f"no {form} questions found in the file")
    return ts_header, cols


def ingest_csv(engine: Engine, tables: dict[str, Table], form: str, text: str, *,
               date_order: str | None = None, dry_run: bool = False) -> Report:
    if form not in FORMS:
        raise IngestError(f"form must be one of {FORMS}")
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    ts_header, cols = _read_columns(form, reader.fieldnames or [])
    rows = [(n, r) for n, r in enumerate(reader, start=2) if any((v or "").strip() for v in r.values())]

    report = Report(form, dry_run=dry_run)
    if date_order:
        report.date_order = date_order
    else:
        dated = [h for h, q in cols.items() if q.type == "date"] + [ts_header]
        detected = detect_date_order(r[h] for _, r in rows for h in dated)
        if detected:
            report.date_order = detected
        elif any(_YEAR_LAST.match((r[h] or "").strip().split(" ")[0]) for _, r in rows for h in dated):
            report.warnings.append("dates could be day/month or month/day; read as day/month/year "
                                   "(pass --date-order mdy if that is wrong)")

    models, main, rejects = _models(tables), tables[MAIN_TABLE[form]], tables["ingest_rejects"]
    with engine.connect() as conn:
        tx = conn.begin()
        for line, row in rows:
            raw = {q.field: (row[h] or "").strip() for h, q in cols.items()}
            reason = None
            try:
                submitted = parse_timestamp(row[ts_header] or "", report.date_order)
                stamp = submitted.isoformat()
            except ValueError as e:
                submitted, stamp, reason = None, (row[ts_header] or "").strip(), str(e)
            rid = _response_id(form, stamp, raw)

            if conn.execute(select(main.c.source_response_id).where(main.c.source_response_id == rid)).first():
                report.already_imported += 1
                continue
            if reason is None:
                meta = {"source_response_id": rid, "submitted_at": submitted}
                try:
                    with conn.begin_nested():
                        values = {q.field: convert(q, raw[q.field], report.date_order) for q in cols.values()}
                        IMPORTERS[form](conn, tables, models, values, meta, report)
                except RowError as e:
                    reason = str(e)
                except ValidationError as e:
                    reason = _validation_reason(e)
                except DBAPIError as e:
                    reason = _db_reason(e)

            if reason is None:
                report.imported += 1
                conn.execute(delete(rejects).where(rejects.c.source_response_id == rid))
                continue
            report.rejected.append({"line": line, "source_response_id": rid, "reason": reason})
            stmt = pg_insert(rejects).values(form=form, source_response_id=rid, submitted_at=submitted,
                                             reason=reason,
                                             answers={k: v for k, v in raw.items() if v} | {TIMESTAMP_HEADER: stamp})
            conn.execute(stmt.on_conflict_do_update(
                index_elements=[rejects.c.source_response_id],
                set_={"reason": stmt.excluded.reason, "answers": stmt.excluded.answers,
                      "last_tried_at": datetime.now(timezone.utc)}))
        if dry_run:
            tx.rollback()
        else:
            tx.commit()
    return report


# ------------------------------------------------------------ CLI

def _print_report(r: Report) -> None:
    print(f"{r.form}: {r.imported} imported, {r.already_imported} already imported, "
          f"{len(r.rejected)} rejected (dates read as {r.date_order})")
    for x in r.rejected:
        print(f"  ✗ line {x['line']:<4} {x['source_response_id']}  {x['reason']}")
    for w in r.warnings:
        print(f"  ! {w}")
    if r.dry_run:
        print("DRY RUN: nothing was saved.")


def main(argv=None) -> int:
    from .config import settings
    from .db import connect

    p = argparse.ArgumentParser(prog="python -m app.ingest", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for form in FORMS:
        s = sub.add_parser(form, help=f"import a {form} responses CSV")
        s.add_argument("csv", type=Path)
        s.add_argument("--dry-run", action="store_true", help="show what would happen, save nothing")
        s.add_argument("--date-order", choices=("dmy", "mdy"),
                       help="how to read 01/02/2026 (default: detect, else dmy)")
    sub.add_parser("rejects", help="list responses waiting for review")
    args = p.parse_args(argv)

    db = connect(settings.database_url)
    if args.cmd == "rejects":
        t = db.tables["ingest_rejects"]
        with db.engine.connect() as conn:
            rows = conn.execute(select(t).order_by(t.c.form, t.c.submitted_at)).mappings().all()
        for r in rows:
            who = r["answers"].get("farmer_name") or "?"
            print(f"{r['form']:12} {r['source_response_id']:30} {str(r['submitted_at'] or '-')[:16]:16} "
                  f"{who[:20]:20} {r['reason']}")
        print(f"{len(rows)} response(s) waiting")
        return 0

    try:
        text = args.csv.read_text(encoding="utf-8-sig")
        report = ingest_csv(db.engine, db.tables, args.cmd, text, date_order=args.date_order, dry_run=args.dry_run)
    except (OSError, UnicodeDecodeError, IngestError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    _print_report(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
