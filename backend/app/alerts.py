"""Daily disease-risk run + alert creation + delivery.

    python -m app.alerts              # run for all farms (schedule daily, e.g. 06:00 IST)
    python -m app.alerts --days 10

For every farm:
  1. resolve location + latest pruning, fetch weather, run the engine
  2. upsert every (day, disease) result into risk_assessments
  3. if a disease is HIGH on any day in the forecast window, create ONE alert
     for it, unless the farm already got an alert for that disease within
     DEDUP_DAYS (so a week-long high spell = one message, not seven)
Then every pending alert is delivered through the configured sender
(ALERT_SENDER). With "manual" they stay pending and you send them by hand:
see app/outbox.py.

Alerts never contain spray/dosage advice (architecture-review gap #4).
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import Table, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine

from krishimitra_risk import __version__ as ENGINE_VERSION

from .risk_service import RiskInputError, WeatherUnavailable, farm_context, forecast

log = logging.getLogger("krishimitra.alerts")

DEDUP_DAYS = 7          # at most one alert per farm × disease per week
ALERT_LEVEL = "high"    # only HIGH risk notifies farmers; medium is stored, not sent


# ----------------------------------------------------------------- senders

class LogSender:
    """Development sender: writes the message to the log instead of sending it.

    A WhatsApp sender will implement the same `channel` + `send()` interface.
    Note: WhatsApp Business only allows business-initiated messages via
    pre-approved TEMPLATES, so the real sender will send a template with
    (farm, disease, date) parameters rather than this free text.
    """
    channel = "log"

    def send(self, recipient: str, message: str) -> None:
        log.info("ALERT to %s:\n%s", recipient, message)


class ManualSender:
    """Sends nothing: alerts stay `pending` until you send them by hand
    (`python -m app.outbox`), which marks them sent with channel `manual`."""
    channel = "manual"

    def send(self, recipient: str, message: str) -> None:
        raise RuntimeError("manual alerts are sent from `python -m app.outbox`")


SENDERS = {"log": LogSender, "manual": ManualSender}


def make_sender(name: str):
    try:
        return SENDERS[name]()
    except KeyError:
        raise ValueError(f"unknown ALERT_SENDER {name!r}; use one of {sorted(SENDERS)}") from None


# ----------------------------------------------------------------- message

LEVEL_TEXT = {"high": ("जास्त धोका", "HIGH risk"), "medium": ("मध्यम धोका", "MEDIUM risk")}


def build_message(farm: dict, risk: dict, risk_from: date) -> str:
    mr, en = LEVEL_TEXT[risk["level"]]
    plot = f"{farm['farm_name']} ({farm['farm_id']})" if farm.get("farm_name") else farm["farm_id"]
    return (
        f"⚠️ KrishiMitra इशारा / Alert\n"
        f"{plot}\n"
        f"{risk['name_mr']} / {risk['name_en']}: {mr} / {en}\n"
        f"{risk_from.strftime('%d-%m-%Y')} पासून / from {risk_from.strftime('%d %b %Y')}\n\n"
        f"बागेतील पाने व घड तपासा. फवारणीपूर्वी कृषी तज्ज्ञांचा सल्ला घ्या.\n"
        f"Inspect leaves and bunches. Consult your agri advisor before spraying.\n\n"
        f"(Prototype — weather-based estimate, not yet NRCG-validated)"
    )


# ----------------------------------------------------------------- run

@dataclass
class RunSummary:
    run_date: date
    farms_assessed: int = 0
    assessments_saved: int = 0
    alerts_created: int = 0
    alerts_sent: int = 0
    alerts_failed: int = 0
    alerts_skipped: int = 0
    farms_skipped: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = self.__dict__.copy()
        d["run_date"] = self.run_date.isoformat()
        return d


def _first_day_at(report, disease: str, level: str):
    for day in report:
        for r in day.risks:
            if r.disease == disease and r.level == level:
                return day.day, r
    return None, None


def _assess_farm(conn, tables: dict[str, Table], farm: dict, today: date, days: int,
                 weather_cache: dict, summary: RunSummary, fetch=None) -> None:
    ra, alerts, farmers = tables["risk_assessments"], tables["alerts"], tables["farmers"]

    ctx = farm_context(conn, tables, farm, today)
    report = forecast(ctx.lat, ctx.lon, ctx.pruning["pruning_date"] if ctx.pruning else None,
                      None, days, today, weather_cache, fetch)

    rows = [{
        "farm_id": farm["farm_id"], "assessed_for": day.day, "disease": r.disease,
        "level": r.level, "weather_level": r.weather_level, "stage": day.stage,
        "gdd_cumulative": day.gdd_cumulative, "is_forecast": day.is_forecast,
        "reasons": r.reasons, "engine_version": ENGINE_VERSION,
    } for day in report for r in day.risks]
    if rows:
        stmt = pg_insert(ra).values(rows)
        conn.execute(stmt.on_conflict_do_update(
            index_elements=["farm_id", "assessed_for", "disease"],
            set_={c: stmt.excluded[c] for c in ("level", "weather_level", "stage", "gdd_cumulative",
                                                 "is_forecast", "reasons", "engine_version")}
                | {"assessed_at": datetime.now(timezone.utc)}))
    summary.assessments_saved += len(rows)

    farmer = conn.execute(select(farmers).where(farmers.c.farmer_id == farm["farmer_id"])).mappings().one()
    diseases = {r.disease for day in report for r in day.risks}
    for disease in sorted(diseases):
        risk_from, risk = _first_day_at(report, disease, ALERT_LEVEL)
        if risk_from is None:
            continue
        recent = conn.execute(select(alerts.c.alert_id).where(
            alerts.c.farm_id == farm["farm_id"], alerts.c.disease == disease,
            alerts.c.risk_from > risk_from - timedelta(days=DEDUP_DAYS)).limit(1)).first()
        if recent:
            continue

        consent = bool(farmer["consent"])
        recipient = farmer["whatsapp_number"] or farmer["mobile_number"]
        # RETURNING tells us whether a row was inserted (rowcount is -1 for ON CONFLICT DO NOTHING)
        created = conn.execute(pg_insert(alerts).values(
            farm_id=farm["farm_id"], farmer_id=farmer["farmer_id"], disease=disease, level=risk.level,
            risk_from=risk_from, message=build_message(farm, risk.to_dict(), risk_from),
            recipient=recipient,
            status="pending" if consent else "skipped",
            error=None if consent else "farmer has not given consent",
        ).on_conflict_do_nothing().returning(alerts.c.alert_id)).first() is not None
        summary.alerts_created += int(created)
        summary.alerts_skipped += int(created and not consent)


def deliver_pending(engine: Engine, tables: dict[str, Table], sender, summary: RunSummary) -> None:
    alerts = tables["alerts"]
    with engine.begin() as conn:
        pending = conn.execute(select(alerts).where(alerts.c.status == "pending")
                               .order_by(alerts.c.alert_id)).mappings().all()
    for a in pending:
        try:
            sender.send(a["recipient"], a["message"])
            values = {"status": "sent", "sent_at": datetime.now(timezone.utc), "error": None}
            summary.alerts_sent += 1
        except Exception as e:  # one failed message must not stop the others
            log.exception("alert %s failed", a["alert_id"])
            values = {"status": "failed", "error": str(e)[:500]}
            summary.alerts_failed += 1
        with engine.begin() as conn:
            conn.execute(alerts.update().where(alerts.c.alert_id == a["alert_id"])
                         .values(channel=sender.channel, **values))


def run_daily(engine: Engine, tables: dict[str, Table], *, today: date | None = None,
              days: int = 7, sender=None, fetch=None) -> RunSummary:
    """fetch: weather source (default live Open-Meteo); app.demo passes archive data to replay a season."""
    today = today or date.today()
    sender = sender or LogSender()
    summary = RunSummary(run_date=today)
    weather_cache: dict = {}

    with engine.begin() as conn:
        farms = [dict(r) for r in conn.execute(select(tables["farms"])
                                               .order_by(tables["farms"].c.farm_id)).mappings()]

    for farm in farms:
        try:
            with engine.begin() as conn:  # one transaction per farm: a bad farm can't spoil the run
                _assess_farm(conn, tables, farm, today, days, weather_cache, summary, fetch)
            summary.farms_assessed += 1
        except (RiskInputError, WeatherUnavailable) as e:
            summary.farms_skipped.append({"farm_id": farm["farm_id"], "reason": str(e)})
            log.warning("skipped %s: %s", farm["farm_id"], e)

    if not isinstance(sender, ManualSender):
        deliver_pending(engine, tables, sender, summary)
    return summary


def main(argv=None) -> int:
    from .config import settings
    from .db import connect

    p = argparse.ArgumentParser(prog="python -m app.alerts", description="Daily disease-risk run + alerts")
    p.add_argument("--days", type=int, default=7, help="forecast days to assess (1-16)")
    p.add_argument("--sender", choices=sorted(SENDERS), default=settings.alert_sender,
                   help="log: write to the log; manual: leave pending for `python -m app.outbox` "
                        "(default: ALERT_SENDER, now %(default)s)")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    db = connect(settings.database_url)
    s = run_daily(db.engine, db.tables, days=args.days, sender=make_sender(args.sender))
    log.info("run %s: %d farm(s) assessed, %d skipped, %d assessment row(s), "
             "%d alert(s) created, %d sent, %d failed, %d without consent",
             s.run_date, s.farms_assessed, len(s.farms_skipped), s.assessments_saved,
             s.alerts_created, s.alerts_sent, s.alerts_failed, s.alerts_skipped)
    if args.sender == "manual" and s.alerts_created:
        log.info("send them by hand: python -m app.outbox")
    return 1 if s.alerts_failed else 0


if __name__ == "__main__":
    sys.exit(main())
