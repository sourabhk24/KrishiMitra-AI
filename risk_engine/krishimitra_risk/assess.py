"""Glue: weather days + pruning date → per-day GDD, stage and disease risk."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from importlib import resources

from .gdd import daily_gdd, stage_for_gdd, STAGE_KEYS
from .rules import evaluate_day, load_matrix, DiseaseRisk

HISTORY_DAYS = 7  # enough to fill the longest rule window before today


def load_districts() -> dict:
    data = json.loads(resources.files("krishimitra_risk.data").joinpath("districts.json").read_text("utf-8"))
    data.pop("_meta", None)
    return data


@dataclass
class DayAssessment:
    day: date
    is_forecast: bool
    gdd_cumulative: float | None
    stage: str | None
    weather: dict
    risks: list[DiseaseRisk] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "day": self.day.isoformat(),
            "is_forecast": self.is_forecast,
            "gdd_cumulative": self.gdd_cumulative,
            "stage": self.stage,
            "weather": self.weather,
            "risks": [r.to_dict() for r in self.risks],
        }


def weather_start(pruning_date: date | None, today: date) -> date:
    earliest = today - timedelta(days=HISTORY_DAYS)
    return min(pruning_date, earliest) if pruning_date else earliest


def assess(days, today: date, pruning_date: date | None = None,
           stage_override: str | None = None) -> list[DayAssessment]:
    """Assess each day from today onwards (history days only feed windows/GDD).

    days: chronologically sorted DayWeather list covering weather_start()..future.
    """
    if stage_override and stage_override not in STAGE_KEYS:
        raise ValueError(f"unknown stage {stage_override!r}; expected one of {STAGE_KEYS}")

    matrix = load_matrix()
    out = []
    gdd_total = 0.0
    for idx, d in enumerate(days):
        gdd_today = None
        if pruning_date and d.day >= pruning_date:
            gdd_total += daily_gdd(d.tmin, d.tmax)
            gdd_today = round(gdd_total, 1)

        if d.day < today:
            continue

        stage = stage_override or (stage_for_gdd(gdd_today).key if gdd_today is not None else None)
        out.append(DayAssessment(
            day=d.day,
            is_forecast=d.day > today,
            gdd_cumulative=gdd_today,
            stage=stage,
            weather={k: v for k, v in d.to_dict().items() if k not in ("day", "is_forecast")},
            risks=evaluate_day(days, idx, stage, matrix),
        ))
    return out
