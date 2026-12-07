"""Send pending alerts by hand on WhatsApp (until the WhatsApp Business API).

    python -m app.outbox                          # what to send, one message per farmer
    python -m app.outbox --hold powdery_mildew    # leave a disease out (it stays pending)
    python -m app.outbox sent 12 13               # after sending: mark alerts sent
    python -m app.outbox skip 14 --reason "..."   # decided not to send

Each farmer gets one message with all their pending alerts and a wa.me
link that opens WhatsApp with the text filled in. Nothing is marked sent
until you say so with `sent`.

Pending alerts come from the daily job run with ALERT_SENDER=manual
(or `python -m app.alerts --sender manual`).
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import quote

from sqlalchemy import Table, select
from sqlalchemy.engine import Engine

SEPARATOR = "\n\n— — —\n\n"


@dataclass
class Message:
    recipient: str
    farmer_id: str
    farmer_name: str
    alerts: list[dict] = field(default_factory=list)

    @property
    def alert_ids(self) -> list[int]:
        return [a["alert_id"] for a in self.alerts]

    @property
    def text(self) -> str:
        return SEPARATOR.join(a["message"] for a in self.alerts)

    @property
    def link(self) -> str:
        return f"https://wa.me/{wa_number(self.recipient)}?text={quote(self.text)}"


def wa_number(number: str) -> str:
    """wa.me wants the full international number, digits only (91 for India)."""
    digits = re.sub(r"\D", "", number or "")
    return "91" + digits if len(digits) == 10 else digits


def pending_messages(engine: Engine, tables: dict[str, Table], hold: set[str] = frozenset()) -> list[Message]:
    alerts, farmers = tables["alerts"], tables["farmers"]
    with engine.connect() as conn:
        rows = conn.execute(
            select(alerts, farmers.c.farmer_name)
            .join(farmers, farmers.c.farmer_id == alerts.c.farmer_id)
            .where(alerts.c.status == "pending", alerts.c.disease.not_in(list(hold)))
            .order_by(alerts.c.recipient, alerts.c.alert_id)).mappings().all()
    messages: dict[str, Message] = {}
    for r in rows:
        m = messages.setdefault(r["recipient"], Message(r["recipient"], r["farmer_id"], r["farmer_name"]))
        m.alerts.append(dict(r))
    return list(messages.values())


def _set_status(engine: Engine, tables: dict[str, Table], ids: list[int], **values) -> list[int]:
    """Update only alerts that are still pending; returns the ids changed."""
    alerts = tables["alerts"]
    with engine.begin() as conn:
        return [r[0] for r in conn.execute(
            alerts.update().where(alerts.c.alert_id.in_(ids), alerts.c.status == "pending")
            .values(channel="manual", **values).returning(alerts.c.alert_id))]


def mark_sent(engine: Engine, tables: dict[str, Table], ids: list[int]) -> list[int]:
    return _set_status(engine, tables, ids, status="sent", sent_at=datetime.now(timezone.utc), error=None)


def mark_skipped(engine: Engine, tables: dict[str, Table], ids: list[int], reason: str) -> list[int]:
    return _set_status(engine, tables, ids, status="skipped", error=reason[:500])


def print_messages(messages: list[Message], held: set[str]) -> None:
    if not messages:
        print("Nothing to send: no pending alerts" + (f" (held: {', '.join(sorted(held))})." if held else "."))
        return
    for i, m in enumerate(messages, 1):
        print(f"━━━ {i}/{len(messages)}  {m.farmer_name} ({m.farmer_id}) · {m.recipient} "
              f"· alert(s) {' '.join(map(str, m.alert_ids))}")
        print(m.text)
        print(f"\nOpen in WhatsApp: {m.link}\n")
    ids = " ".join(str(i) for m in messages for i in m.alert_ids)
    print(f"After sending, mark them:  python -m app.outbox sent {ids}")
    if held:
        print(f"Held back (still pending): {', '.join(sorted(held))}")


def main(argv=None) -> int:
    from .config import settings
    from .db import connect

    p = argparse.ArgumentParser(prog="python -m app.outbox", description="Send pending alerts by hand")
    p.add_argument("--hold", action="append", default=[], metavar="DISEASE",
                   help="leave this disease out (repeatable), e.g. powdery_mildew")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("sent", help="mark alerts as sent by hand")
    s.add_argument("ids", type=int, nargs="+")
    k = sub.add_parser("skip", help="decide not to send alerts")
    k.add_argument("ids", type=int, nargs="+")
    k.add_argument("--reason", required=True)
    args = p.parse_args(argv)

    db = connect(settings.database_url)
    if args.cmd is None:
        print_messages(pending_messages(db.engine, db.tables, set(args.hold)), set(args.hold))
        return 0

    if args.cmd == "sent":
        done = mark_sent(db.engine, db.tables, args.ids)
    else:
        done = mark_skipped(db.engine, db.tables, args.ids, args.reason)
    print(f"Marked {args.cmd}: {' '.join(map(str, done)) or 'none'}")
    missed = sorted(set(args.ids) - set(done))
    if missed:
        print(f"Not pending (unknown, or already sent/skipped), left as they were: {' '.join(map(str, missed))}")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
