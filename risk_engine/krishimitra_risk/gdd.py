"""Growing Degree Days (GDD) and GDD-based phenology stage estimation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources


def _load_phenology() -> dict:
    return json.loads(resources.files("krishimitra_risk.data").joinpath("phenology.json").read_text("utf-8"))


PHENOLOGY = _load_phenology()
T_BASE = PHENOLOGY["_meta"]["t_base_c"]
T_CAP = PHENOLOGY["_meta"]["t_cap_c"]
STAGES = PHENOLOGY["stages"]
STAGE_KEYS = [s["key"] for s in STAGES]


def daily_gdd(tmin: float, tmax: float, base: float = T_BASE, cap: float = T_CAP) -> float:
    """Modified-average GDD: temps clamped to [base, cap], result floored at 0."""
    hi = min(max(tmax, base), cap)
    lo = min(max(tmin, base), cap)
    return max(0.0, (hi + lo) / 2.0 - base)


def cumulative_gdd(days) -> list[float]:
    """Running GDD total over DayWeather-like objects (need .tmin/.tmax)."""
    total, out = 0.0, []
    for d in days:
        total += daily_gdd(d.tmin, d.tmax)
        out.append(round(total, 1))
    return out


@dataclass(frozen=True)
class Stage:
    key: str
    name_en: str
    name_mr: str
    form_crop_stage: str


def stage_for_gdd(gdd: float) -> Stage:
    current = STAGES[0]
    for s in STAGES:
        if gdd >= s["gdd_from"]:
            current = s
    return Stage(current["key"], current["name_en"], current["name_mr"], current["form_crop_stage"])
