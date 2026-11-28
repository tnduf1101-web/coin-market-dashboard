"""Numerical and calendar regression tests; no network access required."""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    import fetch_market as market
except ModuleNotFoundError:
    market = None

from refresh_stablecoins import parse_history


class StablecoinHistoryTests(unittest.TestCase):
    def test_daily_values_keep_gaps_and_exclude_todays_open_date(self):
        source = {
            "dates": ["2026-11-25", "2026-11-26", "2026-11-27", "2026-11-28"],
            "total_market_cap_usd": [100, None, 120, 999],
            "generated": "2026-11-28T05:00:00Z",
        }
        result = parse_history(source, date(2026, 11, 28))
        self.assertEqual(result["daily"], [
            ["2026-11-25", 100], ["2026-11-26", None], ["2026-11-27", 120],
        ])
        self.assertEqual(result["publishedAt"], source["generated"])

    def test_misaligned_date_and_value_arrays_fail_instead_of_truncating(self):
        source = {
            "dates": ["2026-11-25", "2026-11-26"],
            "total_market_cap_usd": [100],
            "generated": "2026-11-27T05:00:00Z",
        }
        with self.assertRaises(ValueError):
            parse_history(source, date(2026, 11, 28))


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(market, "fetch_market implementation is missing")

    def test_rsi_wilder_reference_and_warmup(self):
        prices = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42,
                  45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00]
        result = market.rsi(prices)
        self.assertEqual(result[:14], [None] * 14)
        self.assertAlmostEqual(result[14], 70.464135, places=5)
        self.assertAlmostEqual(result[15], 66.249619, places=5)

    def test_rsi_handles_flat_rising_falling_and_missing_prices(self):
        self.assertEqual(market.rsi([3.0] * 15)[-1], 50.0)
        self.assertEqual(market.rsi(list(range(15)))[-1], 100.0)
        self.assertEqual(market.rsi(list(range(15, 0, -1)))[-1], 0.0)
        result = market.rsi(list(range(15)) + [None] + list(range(15)))
        self.assertEqual(result[15:30], [None] * 15)
        self.assertEqual(result[30], 100.0)

    def test_sma_needs_full_contiguous_window(self):
        values = [1.0] * 199 + [201.0, None] + [3.0] * 200
        result = market.sma(values, 200)
        self.assertIsNone(result[198])
        self.assertEqual(result[199], 2.0)
        self.assertEqual(result[200:400], [None] * 200)
        self.assertEqual(result[400], 3.0)

    def test_macd_seeds_emas_and_waits_for_signal_warmup(self):
        line, signal = market.macd([float(i) for i in range(1, 81)])
        self.assertEqual(line[:25], [None] * 25)
        self.assertAlmostEqual(line[25], 7.0)
        self.assertEqual(signal[:33], [None] * 33)
        self.assertAlmostEqual(signal[33], 7.0)
        self.assertAlmostEqual(signal[-1], 7.0)

    def test_weekly_uses_sunday_close_and_excludes_partial_week(self):
        start = date(2026, 1, 5)
        daily = [{"date": (start + timedelta(days=i)).isoformat(), "price": i + 1}
                 for i in range(14)]
        result = market.completed_periods(daily, "weekly", date(2026, 1, 18))
        self.assertEqual([(row["date"], row["price"]) for row in result],
                         [("2026-01-11", 7)])
        result = market.completed_periods(daily, "weekly", date(2026, 1, 19))
        self.assertEqual(result[-1]["date"], "2026-01-18")
        self.assertEqual(result[-1]["price"], 14)

    def test_monthly_excludes_current_month_and_requires_close(self):
        daily = [{"date": "2026-01-30", "price": 5},
                 {"date": "2026-01-31", "price": 6},
                 {"date": "2026-02-01", "price": 7}]
        self.assertEqual(market.completed_periods(daily, "monthly", date(2026, 1, 31)), [])
        result = market.completed_periods(daily, "monthly", date(2026, 2, 2))
        self.assertEqual([(row["date"], row["price"]) for row in result], [("2026-01-31", 6)])
        self.assertEqual(market.completed_periods(daily[:1], "monthly", date(2026, 2, 2)), [])

    def test_btc_valuation_identities_and_independent_metric_dates(self):
        rows = [{"time": "2026-01-01T00:00:00Z", "PriceUSD": "100", "CapMVRVCur": "2"},
                {"time": "2026-01-02T00:00:00Z", "PriceUSD": "120", "CapMVRVCur": None},
                {"time": "2026-01-03T00:00:00Z", "PriceUSD": "500", "CapMVRVCur": "5"}]
        result = market.build_asset("btc", rows, date(2026, 1, 3))
        first, second = result["daily"]
        self.assertEqual(first["realizedPrice"], 50.0)
        self.assertEqual(first["nupl"], 0.5)
        self.assertIsNone(second["mvrv"])
        self.assertIsNone(second["realizedPrice"])
        self.assertIsNone(second["nupl"])
        self.assertEqual(result["summary"]["price"], 120.0)
        self.assertEqual(result["summary"]["date"], "2026-01-02")
        self.assertEqual(result["summary"]["mvrv"], 2.0)
        self.assertEqual(result["summary"]["mvrvDate"], "2026-01-01")

    def test_eth_has_no_substituted_btc_metrics(self):
        rows = [{"time": "2026-01-01T00:00:00Z", "PriceUSD": "100", "CapMVRVCur": "2",
                 "HashRate": "50", "IssTotUSD": "75"}]
        result = market.build_asset("eth", rows, date(2026, 1, 2))
        for key in ["mvrv", "realizedPrice", "nupl", "hash30", "hash60", "puell"]:
            self.assertIsNone(result["daily"][0][key], key)
        self.assertIsNone(result["summary"]["mvrvDate"])
        self.assertIsNone(result["summary"]["hashState"])

    def test_missing_calendar_day_does_not_create_a_valid_sma(self):
        start = date(2025, 1, 1)
        rows = [{"time": (start + timedelta(days=i)).isoformat() + "T00:00:00Z",
                 "PriceUSD": "100"} for i in range(201) if i != 150]
        result = market.build_asset("btc", rows, date(2025, 8, 1))
        self.assertEqual(len(result["daily"]), 201)
        self.assertIsNone(result["daily"][150]["price"])
        self.assertIsNone(result["daily"][-1]["sma200"])

    def test_puell_and_hash_windows_need_real_history(self):
        start = date(2025, 1, 1)
        rows = [{"time": (start + timedelta(days=i)).isoformat() + "T00:00:00Z",
                 "PriceUSD": "100", "HashRate": "10", "IssTotUSD": "20"}
                for i in range(365)]
        rows[-1]["IssTotUSD"] = "40"
        result = market.build_asset("btc", rows, date(2026, 1, 2))["daily"]
        self.assertIsNone(result[28]["hash30"])
        self.assertEqual(result[29]["hash30"], 10.0)
        self.assertIsNone(result[58]["hash60"])
        self.assertEqual(result[59]["hash60"], 10.0)
        self.assertIsNone(result[363]["puell"])
        self.assertAlmostEqual(result[364]["puell"], 40 / (7320 / 365))

    def test_drawdown_uses_observed_all_time_high(self):
        rows = [{"time": f"2026-01-0{i + 1}T00:00:00Z", "PriceUSD": str(value)}
                for i, value in enumerate([100, 200, 150])]
        summary = market.build_asset("btc", rows, date(2026, 1, 4))["summary"]
        self.assertEqual(summary["drawdown"], -0.25)

    def test_hash_recovery_requires_consecutive_valid_calendar_dates(self):
        start = date(2025, 1, 1)
        rows = [{"time": (start + timedelta(days=i)).isoformat() + "T00:00:00Z",
                 "PriceUSD": "100", "HashRate": "20" if i < 30 or i >= 91 else "10"}
                for i in range(121) if i != 60]
        result = market.build_asset("btc", rows, start + timedelta(days=121))
        valid = [row for row in result["daily"] if row["hash60"] is not None]
        self.assertEqual([row["date"] for row in valid], ["2025-03-01", "2025-05-01"])
        self.assertLess(valid[0]["hash30"], valid[0]["hash60"])
        self.assertGreater(valid[-1]["hash30"], valid[-1]["hash60"])
        self.assertEqual(result["summary"]["hashState"], "healthy")

    def test_hash_recovery_detects_actual_adjacent_day_crossing(self):
        start = date(2025, 1, 1)
        rows = [{"time": (start + timedelta(days=i)).isoformat() + "T00:00:00Z",
                 "PriceUSD": "100", "HashRate": "10" if 30 <= i < 60 else "20"}
                for i in range(75)]
        result = market.build_asset("btc", rows, start + timedelta(days=75))
        self.assertEqual(result["summary"]["hashState"], "recovery")

    def test_failed_refresh_preserves_existing_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "market-data.json"
            original = '{"generatedAt":"old","assets":{}}'
            target.write_text(original, encoding="utf-8")
            with patch.object(market, "fetch_asset", side_effect=RuntimeError("network down")):
                with self.assertRaises(RuntimeError):
                    market.refresh(target, datetime(2026, 1, 3, tzinfo=timezone.utc))
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            self.assertEqual(list(target.parent.iterdir()), [target])


if __name__ == "__main__":
    unittest.main()
