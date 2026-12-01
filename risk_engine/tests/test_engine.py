import unittest
from datetime import date, timedelta

from krishimitra_risk.assess import assess
from krishimitra_risk.gdd import daily_gdd, stage_for_gdd, STAGE_KEYS
from krishimitra_risk.rules import evaluate_day, load_matrix
from krishimitra_risk.weather import DayWeather, aggregate_hourly


def day(d, tmin=18, tmax=28, rh=60, rain=0.0, wet=0, warm=0, hot=0):
    return DayWeather(day=d, tmin=tmin, tmax=tmax, tmean=(tmin + tmax) / 2, rh_mean=rh,
                      rain_mm=rain, wet_hours=wet, warm_hours=warm, hot_hours=hot)


def series(n, start=date(2026, 11, 1), **kw):
    return [day(start + timedelta(days=i), **kw) for i in range(n)]


def risk(results, key):
    return next(r for r in results if r.disease == key)


class TestGDD(unittest.TestCase):
    def test_floor_at_zero_below_base(self):
        self.assertEqual(daily_gdd(2, 8), 0.0)

    def test_simple_average(self):
        self.assertEqual(daily_gdd(15, 25), 10.0)

    def test_capped_at_30(self):
        self.assertEqual(daily_gdd(20, 40), 15.0)  # (30 + 20)/2 - 10

    def test_tmin_raised_to_base(self):
        self.assertEqual(daily_gdd(5, 25), 7.5)  # (25 + 10)/2 - 10

    def test_stage_progression(self):
        self.assertEqual(stage_for_gdd(0).key, "budbreak")
        self.assertEqual(stage_for_gdd(500).key, "flowering")
        self.assertEqual(stage_for_gdd(5000).key, "harvest")


class TestAggregateHourly(unittest.TestCase):
    def test_features(self):
        times = [f"2026-11-01T{h:02d}:00" for h in range(24)]
        temps = [15] * 6 + [25] * 12 + [36] * 2 + [15] * 4
        rhs = [95] * 6 + [60] * 18
        precip = [0.0] * 23 + [2.5]
        (d,) = aggregate_hourly(times, temps, rhs, precip)
        self.assertEqual((d.tmin, d.tmax), (15, 36))
        self.assertEqual(d.wet_hours, 7)       # 6 humid + 1 rainy
        self.assertEqual(d.warm_hours, 12)
        self.assertEqual(d.hot_hours, 2)
        self.assertEqual(d.rain_mm, 2.5)

    def test_drops_incomplete_days(self):
        times = [f"2026-11-01T{h:02d}:00" for h in range(10)]
        self.assertEqual(aggregate_hourly(times, [20] * 10, [50] * 10, [0] * 10), [])


class TestRules(unittest.TestCase):
    def setUp(self):
        self.matrix = load_matrix()

    def test_matrix_stages_are_known(self):
        for key, dz in self.matrix["diseases"].items():
            for s in dz["susceptible_stages"]:
                self.assertIn(s, STAGE_KEYS, f"{key}: unknown stage {s}")

    def test_dry_mild_weather_is_low_for_downy(self):
        days = series(5)
        self.assertEqual(risk(evaluate_day(days, 4, "vegetative", self.matrix), "downy_mildew").level, "low")

    def test_downy_high_after_heavy_rain(self):
        days = series(5, tmin=18, tmax=26, rh=90, rain=8, wet=10)
        r = risk(evaluate_day(days, 4, "vegetative", self.matrix), "downy_mildew")
        self.assertEqual(r.level, "high")
        self.assertTrue(r.reasons)

    def test_powdery_high_on_three_warm_dry_days(self):
        days = series(4, tmin=18, tmax=29, rh=55, warm=8)
        self.assertEqual(risk(evaluate_day(days, 3, "flowering", self.matrix), "powdery_mildew").level, "high")

    def test_powdery_suppressed_by_heat(self):
        days = series(4, tmin=24, tmax=38, rh=55, warm=8, hot=5)
        self.assertNotEqual(risk(evaluate_day(days, 3, "flowering", self.matrix), "powdery_mildew").level, "high")

    def test_non_susceptible_stage_lowers_level(self):
        days = series(5, tmin=18, tmax=26, rh=90, rain=8, wet=10)
        r = risk(evaluate_day(days, 4, "harvest", self.matrix), "downy_mildew")
        self.assertEqual((r.weather_level, r.level), ("high", "medium"))

    def test_insufficient_history_skips_level(self):
        days = series(1, tmin=18, tmax=29, rh=55, warm=8)
        r = risk(evaluate_day(days, 0, "flowering", self.matrix), "powdery_mildew")
        self.assertEqual(r.level, "low")


class TestAssess(unittest.TestCase):
    def test_only_today_onward_and_gdd_from_pruning(self):
        start = date(2026, 11, 1)
        days = series(10, start=start, tmin=15, tmax=25)  # 10 GDD/day
        today = start + timedelta(days=5)
        out = assess(days, today, pruning_date=start)
        self.assertEqual(out[0].day, today)
        self.assertEqual(out[0].gdd_cumulative, 60.0)
        self.assertFalse(out[0].is_forecast)
        self.assertTrue(out[1].is_forecast)
        self.assertEqual(out[0].stage, "budbreak")

    def test_stage_override_validated(self):
        with self.assertRaises(ValueError):
            assess(series(3), date(2026, 11, 1), stage_override="bogus")


if __name__ == "__main__":
    unittest.main()
