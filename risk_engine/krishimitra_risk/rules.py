"""Disease-risk rules engine: evaluates the trigger matrix over daily weather.

The matrix (data/trigger_matrix.json) is pure data so agronomists can
review/edit thresholds without touching code. This module only knows how
to interpret criteria; it encodes no disease knowledge itself.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib import resources

LEVELS = ["low", "medium", "high"]  # ascending severity
_CHECK_ORDER = ["high", "medium"]

_AGGS = {
    "sum": sum,
    "mean": lambda xs: sum(xs) / len(xs),
    "min": min,
    "max": max,
}


def load_matrix() -> dict:
    return json.loads(resources.files("krishimitra_risk.data").joinpath("trigger_matrix.json").read_text("utf-8"))


def _compare(x: float, op: str, value) -> bool:
    if op == ">=":
        return x >= value
    if op == "<=":
        return x <= value
    if op == ">":
        return x > value
    if op == "<":
        return x < value
    if op == "between":
        lo, hi = value
        return lo <= x <= hi
    raise ValueError(f"unknown op {op!r}")


def _eval_criterion(crit: dict, window) -> tuple[bool, str]:
    """Return (holds, human-readable explanation) for one criterion."""
    if "count_days" in crit:
        c = crit["count_days"]
        n = sum(1 for d in window if _compare(getattr(d, c["feature"]), c["op"], c["value"]))
        ok = _compare(n, crit["op"], crit["value"])
        return ok, f"{n} day(s) with {c['feature']} {c['op']} {c['value']} (need {crit['op']} {crit['value']})"

    xs = [getattr(d, crit["feature"]) for d in window]
    x = _AGGS[crit["agg"]](xs)
    ok = _compare(x, crit["op"], crit["value"])
    return ok, f"{crit['agg']} {crit['feature']} = {x:.1f} (need {crit['op']} {crit['value']})"


@dataclass
class DiseaseRisk:
    disease: str
    name_en: str
    name_mr: str
    level: str
    weather_level: str          # level before the growth-stage adjustment
    stage_susceptible: bool
    reasons: list[str] = field(default_factory=list)
    validated: bool = False

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def evaluate_day(days, idx: int, stage_key: str | None, matrix: dict | None = None) -> list[DiseaseRisk]:
    """Risk for every disease on days[idx], using windows that end on idx.

    A level whose window needs more history than is available is skipped
    (cannot be confirmed), rather than evaluated on a partial window.
    """
    matrix = matrix or load_matrix()
    results = []
    for key, dz in matrix["diseases"].items():
        weather_level, reasons = "low", []
        for lvl in _CHECK_ORDER:
            spec = dz["levels"].get(lvl)
            if not spec:
                continue
            w = spec["window_days"]
            if idx + 1 < w:
                continue
            window = days[idx + 1 - w: idx + 1]
            checks = [_eval_criterion(c, window) for c in spec["all"]]
            if all(ok for ok, _ in checks):
                weather_level, reasons = lvl, [why for _, why in checks]
                break

        susceptible = stage_key is None or stage_key in dz["susceptible_stages"]
        level = weather_level
        if not susceptible and level != "low":
            level = LEVELS[LEVELS.index(level) - 1]
            reasons.append(f"lowered one step: stage '{stage_key}' is not a susceptible stage")

        results.append(DiseaseRisk(
            disease=key,
            name_en=dz["name_en"],
            name_mr=dz["name_mr"],
            level=level,
            weather_level=weather_level,
            stage_susceptible=susceptible,
            reasons=reasons,
            validated=dz.get("validated", False),
        ))
    return results
