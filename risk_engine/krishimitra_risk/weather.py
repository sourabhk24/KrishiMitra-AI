"""Weather ingest: Open-Meteo hourly data → daily disease-model features.

Open-Meteo is free and keyless, which suits the sensor-free MVP (P1).
Hourly data is fetched so we can derive leaf-wetness and temperature-band
hour counts that daily summaries can't give us.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass, asdict
from datetime import date, timedelta

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY_VARS = "temperature_2m,relative_humidity_2m,precipitation"
TIMEZONE = "Asia/Kolkata"
# Forecast API serves up to 92 past days; keep a margin.
FORECAST_MAX_PAST_DAYS = 85
# Archive (reanalysis) lags real time by a few days.
ARCHIVE_LAG_DAYS = 6

WET_RH = 90.0
WARM_BAND = (21.0, 30.0)
HOT_T = 35.0


@dataclass
class DayWeather:
    day: date
    tmin: float
    tmax: float
    tmean: float
    rh_mean: float
    rain_mm: float
    wet_hours: int
    warm_hours: int
    hot_hours: int
    is_forecast: bool = False

    def to_dict(self) -> dict:
        d = asdict(self)
        d["day"] = self.day.isoformat()
        return d


def aggregate_hourly(times, temps, rhs, precips, today: date | None = None) -> list[DayWeather]:
    """Collapse parallel hourly arrays (ISO local times) into DayWeather rows.

    Hours with a missing temperature or humidity are skipped; days with
    fewer than 18 valid hours are dropped as unreliable.
    """
    buckets: "OrderedDict[str, list[tuple[float, float, float]]]" = OrderedDict()
    for t, temp, rh, p in zip(times, temps, rhs, precips):
        if temp is None or rh is None:
            continue
        buckets.setdefault(t[:10], []).append((temp, rh, p or 0.0))

    days = []
    for day_str, hours in buckets.items():
        if len(hours) < 18:
            continue
        ts = [h[0] for h in hours]
        rh = [h[1] for h in hours]
        rain = [h[2] for h in hours]
        d = date.fromisoformat(day_str)
        days.append(DayWeather(
            day=d,
            tmin=min(ts),
            tmax=max(ts),
            tmean=round(sum(ts) / len(ts), 2),
            rh_mean=round(sum(rh) / len(rh), 1),
            rain_mm=round(sum(rain), 1),
            wet_hours=sum(1 for r, p in zip(rh, rain) if r >= WET_RH or p > 0),
            warm_hours=sum(1 for x in ts if WARM_BAND[0] <= x <= WARM_BAND[1]),
            hot_hours=sum(1 for x in ts if x >= HOT_T),
            is_forecast=today is not None and d > today,
        ))
    return days


def _get_json(url: str, params: dict, timeout: float = 30) -> dict:
    full = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full, headers={"User-Agent": "krishimitra-risk/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _hourly(payload: dict):
    h = payload["hourly"]
    return h["time"], h["temperature_2m"], h["relative_humidity_2m"], h["precipitation"]


def fetch_daily_weather(lat: float, lon: float, start: date,
                        forecast_days: int = 7, today: date | None = None) -> list[DayWeather]:
    """Daily features from `start` through today + forecast_days.

    Uses the forecast API alone when `start` is recent, otherwise stitches
    the archive API (older history) with the forecast API (recent + future).
    """
    today = today or date.today()
    base = {"latitude": lat, "longitude": lon, "hourly": HOURLY_VARS, "timezone": TIMEZONE}

    past_days = (today - start).days
    chunks = []
    if past_days > FORECAST_MAX_PAST_DAYS:
        archive_end = today - timedelta(days=ARCHIVE_LAG_DAYS)
        chunks.append(_get_json(ARCHIVE_URL, {**base,
                                              "start_date": start.isoformat(),
                                              "end_date": archive_end.isoformat()}))
        past_days = ARCHIVE_LAG_DAYS - 1
    chunks.append(_get_json(FORECAST_URL, {**base,
                                           "past_days": max(past_days, 0),
                                           "forecast_days": forecast_days}))

    by_day: dict[date, DayWeather] = {}
    for payload in chunks:  # later chunk (forecast) wins on overlap
        for dw in aggregate_hourly(*_hourly(payload), today=today):
            if dw.day >= start:
                by_day[dw.day] = dw
    return [by_day[d] for d in sorted(by_day)]


def fetch_archive_weather(lat: float, lon: float, start: date, end: date) -> list[DayWeather]:
    """Daily features for a past period from the archive (reanalysis) API.

    Data ends about ARCHIVE_LAG_DAYS before today. Used to replay a past
    season through the engine.
    """
    payload = _get_json(ARCHIVE_URL, {"latitude": lat, "longitude": lon, "hourly": HOURLY_VARS,
                                      "timezone": TIMEZONE, "start_date": start.isoformat(),
                                      "end_date": end.isoformat()})
    return [dw for dw in aggregate_hourly(*_hourly(payload)) if start <= dw.day <= end]
