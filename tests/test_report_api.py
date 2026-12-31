from datetime import date, datetime
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout

from test_collector import record, RULE
from geoip_lookup import GeoIPLookup
from report_api import build_report, main
from storage import StatisticsStore


class ReportingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        alias = self.root / "alias"
        alias.mkdir()
        (alias / "DE-IPv4").write_text("192.0.2.0/24\n")
        (alias / "US-IPv6").write_text("2001:db8:1::/48\n")
        self.lookup = GeoIPLookup(alias)
        self.db = self.root / "statistics.sqlite"
        day1 = self.root / "filter_20260115.log"
        day1.write_text(record() + record(source="203.0.113.1"))
        day2 = self.root / "filter_20260116.log"
        day2.write_text(record(timestamp="2026-01-16T00:01:00+01:00", version=6) + "broken\n")
        with StatisticsStore(self.db, [RULE]) as store:
            store.collect_file(day1, self.lookup)
            store.collect_file(day2, self.lookup)

    def test_periods_and_coverage(self):
        result = build_report(self.db, date(2026, 1, 16))
        periods = result["periods"]
        self.assertEqual(periods["today"]["total"], 1)
        self.assertEqual(periods["yesterday"]["total"], 2)
        self.assertEqual(periods["yesterday"]["unknown"], 1)
        self.assertEqual(periods["last7"]["total"], 3)
        self.assertEqual(periods["last7"]["checkpoint_days"], 2)
        self.assertEqual(periods["last7"]["period_days"], 7)
        self.assertEqual(periods["last30"]["period_days"], 30)
        self.assertEqual(periods["last30"]["total"], 3)
        self.assertEqual(periods["year"]["period_days"], 16)
        self.assertEqual(periods["year"]["total"], 3)
        self.assertEqual(result["malformed_records"], 1)
        self.assertNotIn("192.0.2.1", json.dumps(result))

    def test_older_window_returns_zero_not_complete_coverage(self):
        result = build_report(self.db, date(2025, 1, 1))
        self.assertEqual(result["periods"]["today"]["total"], 0)
        self.assertEqual(result["periods"]["today"]["checkpoint_days"], 0)

    def test_live_bucket_and_rollover(self):
        now = datetime.fromisoformat("2026-01-16T00:30:00+01:00")
        report = build_report(self.db, now=now)
        periods = report["periods"]
        today = periods["today"]["series"]
        self.assertEqual(report["generated_at"], now.isoformat())
        self.assertEqual(today[0]["blocked"], 1)
        self.assertTrue(today[0]["in_progress"])
        self.assertTrue(all(not row["in_progress"] and row["blocked"] is None for row in today[1:]))
        self.assertFalse(any(row["in_progress"] for row in periods["yesterday"]["series"]))
        for key in ("last7", "last30", "year"):
            self.assertEqual([row["label"] for row in periods[key]["series"] if row["in_progress"]], ["2026-01-16"])
            self.assertEqual(periods[key]["series"][-1]["blocked"], 1)

        later = build_report(self.db, now=datetime.fromisoformat("2026-01-16T01:00:00+01:00"))
        series = later["periods"]["today"]["series"]
        self.assertEqual(series[0]["blocked"], 1)
        self.assertFalse(series[0]["in_progress"])
        self.assertTrue(series[1]["in_progress"])
        self.assertEqual(series[1]["blocked"], 0)

        tomorrow = build_report(self.db, now=datetime.fromisoformat("2026-01-17T00:00:00+01:00"))
        self.assertFalse(any(row["in_progress"] for row in tomorrow["periods"]["yesterday"]["series"]))
        self.assertTrue(tomorrow["periods"]["today"]["series"][0]["in_progress"])
        self.assertIsNone(tomorrow["periods"]["today"]["series"][0]["blocked"])
        self.assertFalse(tomorrow["periods"]["last7"]["series"][-2]["in_progress"])
        self.assertTrue(tomorrow["periods"]["last7"]["series"][-1]["in_progress"])

    def test_today_only_dashboard_report_matches_full_report(self):
        now = datetime.fromisoformat("2026-01-16T00:30:00+01:00")
        full = build_report(self.db, now=now)
        widget = build_report(self.db, now=now, only_today=True)
        self.assertEqual(list(widget["periods"]), ["today"])
        self.assertEqual(widget["periods"]["today"], full["periods"]["today"])
        self.assertEqual(widget["last_success_at"], full["last_success_at"])

    def test_unavailable_database(self):
        missing = self.root / "absent.sqlite"
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["--database", str(missing)]), 0)
        self.assertEqual(json.loads(out.getvalue()), {"status": "unavailable"})
        self.assertFalse(missing.exists())

    def test_damaged_database(self):
        bad = self.root / "bad.sqlite"
        bad.write_text("invalid database")
        out = io.StringIO()
        with redirect_stdout(out):
            main(["--database", str(bad)])
        self.assertEqual(json.loads(out.getvalue()), {"status": "error"})


if __name__ == "__main__":
    unittest.main()
