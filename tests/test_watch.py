from contextlib import redirect_stdout, redirect_stderr
from datetime import date
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from test_collector import record, RULE
from geoip_lookup import GeoIPLookup
from storage import StatisticsStore, read_report, watch


class WatchTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.aliases = self.root / "alias"
        self.aliases.mkdir()
        (self.aliases / "DE-IPv4").write_text("192.0.2.0/24\n")
        (self.aliases / "US-IPv6").write_text("2001:db8:1::/48\n")
        self.lookup = GeoIPLookup(self.aliases)
        self.path = self.root / "filter_20260115.log"
        self.path.write_text(record())
        self.db = self.root / "stats.sqlite"
        self.day = date(2026, 1, 15)

    def test_watch_reuses_index_and_discovers_new_day(self):
        tick = 0

        def next_cycle(_):
            nonlocal tick
            tick += 1
            if tick == 1:
                with self.path.open("a") as source:
                    source.write(record())
                (self.root / "filter_20260116.log").write_text(
                    record(timestamp="2026-01-16T00:01:00+01:00", version=6)
                )

        output = StringIO()
        with StatisticsStore(self.db, [RULE]) as store, redirect_stdout(output):
            watch(store, self.lookup, self.root, 1, lambda: tick >= 2, next_cycle)
        self.assertEqual(read_report(self.db, self.day), [("DE", 2)])
        self.assertEqual(read_report(self.db, date(2026, 1, 16)), [("US", 1)])
        self.assertIn("Collection cycle:", output.getvalue())

    def test_failed_reload_does_not_consume_new_records(self):
        tick = 0
        (self.aliases / "DE-IPv4").write_text("invalid\n")

        def next_cycle(_):
            nonlocal tick
            tick += 1
            if tick == 1:
                self.assertEqual(read_report(self.db, self.day), [])
                (self.aliases / "DE-IPv4").write_text("192.0.2.0/24\n")

        stderr = StringIO()
        with (StatisticsStore(self.db, [RULE]) as store,
              redirect_stdout(StringIO()), redirect_stderr(stderr)):
            watch(store, self.lookup, self.root, 1, lambda: tick >= 2, next_cycle)
        self.assertEqual(read_report(self.db, self.day), [("DE", 1)])
        self.assertIn("collection skipped", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
