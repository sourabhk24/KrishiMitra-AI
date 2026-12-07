"""Give farmers a PIN for the farmer app (run from backend/).

    python -m app.farmer_pins set KMF00003     # new random 6-digit PIN, printed once
    python -m app.farmer_pins list             # who can sign in, last sign-in
    python -m app.farmer_pins revoke KMF00003  # sign-in stops working at once

Send the PIN to the farmer yourself (e.g. WhatsApp) with the app link.
Running `set` again replaces the old PIN and unlocks a locked sign-in.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import select

from .config import settings
from .db import connect
from .farmer_auth import new_pin, set_pin


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.farmer_pins", description="Farmer app PINs")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("set", "revoke"):
        sub.add_parser(name).add_argument("farmer_id")
    sub.add_parser("list")
    args = p.parse_args(argv)

    db = connect(settings.database_url)
    farmers, logins = db.tables["farmers"], db.tables["farmer_logins"]
    with db.engine.begin() as conn:
        if args.cmd == "list":
            rows = conn.execute(select(farmers.c.farmer_id, farmers.c.farmer_name, farmers.c.mobile_number,
                                       logins.c.last_login_at, logins.c.locked_until)
                                .join(logins, logins.c.farmer_id == farmers.c.farmer_id)
                                .order_by(farmers.c.farmer_id)).all()
            for r in rows:
                locked = f"  LOCKED until {r.locked_until:%d %b %H:%M}" if r.locked_until else ""
                last = f"{r.last_login_at:%d %b %Y %H:%M}" if r.last_login_at else "never"
                print(f"{r.farmer_id}  {r.farmer_name}  {r.mobile_number}  last sign-in: {last}{locked}")
            print(f"{len(rows)} farmer(s) with a PIN")
            return 0

        farmer = conn.execute(select(farmers.c.farmer_id, farmers.c.farmer_name, farmers.c.mobile_number)
                              .where(farmers.c.farmer_id == args.farmer_id.upper())).first()
        if farmer is None:
            print(f"no farmer {args.farmer_id}", file=sys.stderr)
            return 1
        if args.cmd == "revoke":
            n = conn.execute(logins.delete().where(logins.c.farmer_id == farmer.farmer_id)).rowcount
            print(f"{farmer.farmer_id}: sign-in revoked" if n else f"{farmer.farmer_id} had no PIN")
            return 0
        pin = new_pin()
        set_pin(conn, logins, farmer.farmer_id, pin)
    print(f"{farmer.farmer_id} {farmer.farmer_name}: mobile {farmer.mobile_number}, PIN {pin}")
    print("Send this PIN to the farmer; it isn't stored in readable form and can't be shown again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
