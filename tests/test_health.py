from datetime import datetime, timedelta
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from service import health, Settings
from check_geoipstatistics import format_check, main


class HealthTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "statistics.sqlite"
        self.db.touch()
        self.now = datetime.fromisoformat("2026-12-31T12:30:00+01:00")
        self.block, self.allow = "a"*32, "b"*32
        self.settings = Settings(True, (self.block,), 10, (self.allow,), 0)
        self.pf = (f'pass in log quick on bridge0 inet from any to any label "{self.allow}"\n'
                   f'block drop in log quick on bridge0 inet from any to any label "{self.block}"')

    def check(self, age=10, *, settings=None, running=True, pf=None, changes=None):
        report = {"rules": [self.block], "pass_rules": [self.allow],
                  "retention_days": 0, "last_success_at": (self.now-timedelta(seconds=age)).isoformat(),
                  "periods": {"today": {"checkpoint_days": 1}}}
        report.update(changes or {})
        with (patch("service.DEFAULT_DATABASE", self.db),
              patch("service.read_settings", return_value=settings or self.settings),
              patch("service.running", return_value=running),
              patch("service.subprocess.run", return_value=SimpleNamespace(stdout=self.pf if pf is None else pf)),
              patch("service.build_report", return_value=report)):
            return health(self.now)

    def test_thresholds(self):
        self.assertEqual(self.check()["level"], 0)
        self.assertEqual(self.check(90)["level"], 1)
        self.assertEqual(self.check(180)["level"], 2)
        slow = Settings(True, (self.block,), 300, (self.allow,), 0)
        self.assertEqual(self.check(899, settings=slow)["level"], 0)
        self.assertEqual(self.check(900, settings=slow)["level"], 1)
        self.assertEqual(self.check(1800, settings=slow)["level"], 2)

    def test_disabled_stopped_and_missing_rule(self):
        self.assertEqual(self.check(settings=Settings(False, (), 10))["level"], 1)
        self.assertEqual(self.check(running=False)["level"], 2)
        self.assertEqual(self.check(pf="")["level"], 2)
        self.assertEqual(self.check(settings=Settings(True, (self.block,), 10))["level"], 2)

    def test_incomplete_or_stale_database(self):
        for changes, level in (
            ({"last_success_at": None}, 2),
            ({"last_success_at": "bad"}, 3),
            ({"last_success_at": "2026-12-31T13:00:00+01:00"}, 3),
            ({"rules": []}, 2),
            ({"retention_days": 7}, 2),
            ({"periods": {"today": {"checkpoint_days": 0}}}, 1),
        ):
            self.assertEqual(self.check(changes=changes)["level"], level)
        self.db.unlink()
        self.assertEqual(self.check()["level"], 2)

    def test_nagios_message_and_performance_data(self):
        state, text = format_check(self.check())
        self.assertEqual(state, 0)
        self.assertIn("collection_age=10s;90;180;0;", text)
        self.assertEqual(format_check(self.check(180))[0], 2)
        self.assertEqual(format_check({"status": "error"})[0], 3)
        self.assertEqual(format_check({"status": "ok", "level": True, "message": "bad"})[0], 3)
        with patch("check_geoipstatistics.subprocess.run", return_value=SimpleNamespace(stdout="invalid JSON")):
            self.assertEqual(main(), 3)
