from datetime import date
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                      / "src/opnsense/scripts/OPNsense/GeoipStatistics"))

from geoip_lookup import GeoIPLookup
from storage import StorageError, StatisticsStore, daily_logs, read_report
from test_collector import record, RULE, OTHER


class StorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        aliases = self.root / "alias"
        aliases.mkdir()
        (aliases / "DE-IPv4").write_text("192.0.2.0/24\n")
        (aliases / "US-IPv6").write_text("2001:db8:1::/48\n")
        self.lookup = GeoIPLookup(aliases)
        self.path = self.root / "filter_20260115.log"
        self.path.touch()
        self.database = self.root / "statistics.sqlite"
        self.day = date(2026, 1, 15)

    def store(self, rules=(RULE,)):
        return StatisticsStore(self.database, rules)

    def append(self, text):
        with self.path.open("a") as source:
            source.write(text)

    def test_append_and_restart_no_double_count(self):
        self.append(record() + record(version=6) + record(action="pass"))
        with self.store() as store:
            first = store.collect_file(self.path, self.lookup)
            self.assertEqual((first.scanned, first.matched, first.ignored), (3, 2, 1))
            self.assertEqual(store.collect_file(self.path, self.lookup).scanned, 0)
        self.append(record())
        with self.store() as store:
            self.assertEqual(store.collect_file(self.path, self.lookup).matched, 1)
        self.assertEqual(read_report(self.database, self.day), [("DE", 2), ("US", 1)])

    def test_incomplete_tail_retried(self):
        line = record()
        self.append(line[:40])
        with self.store() as store:
            batch = store.collect_file(self.path, self.lookup)
            self.assertEqual((batch.scanned, batch.incomplete_tail), (0, 1))
            self.append(line[40:])
            self.assertEqual(store.collect_file(self.path, self.lookup).matched, 1)
        self.assertEqual(read_report(self.database, self.day), [("DE", 1)])

    def test_daily_rotation_and_ignore_latest(self):
        self.append(record())
        second = self.root / "filter_20260116.log"
        second.write_text(record(timestamp="2026-01-16T00:01:00+01:00", version=6))
        (self.root / "latest.log").symlink_to(second)
        self.assertEqual(daily_logs(self.root), [self.path, second])
        with self.store() as store:
            for path in daily_logs(self.root):
                store.collect_file(path, self.lookup)
        self.assertEqual(read_report(self.database, self.day), [("DE", 1)])
        self.assertEqual(read_report(self.database, date(2026, 1, 16)), [("US", 1)])

    def test_truncation_detected(self):
        self.append(record() * 2)
        with self.store() as store:
            store.collect_file(self.path, self.lookup)
            self.path.write_text(record())
            with self.assertRaises(StorageError):
                store.collect_file(self.path, self.lookup)
        self.assertEqual(read_report(self.database, self.day), [("DE", 2)])

    def test_rewrite_same_size_detected(self):
        self.append(record())
        with self.store() as store:
            store.collect_file(self.path, self.lookup)
            self.path.write_text(record(source="192.0.2.2"))
            with self.assertRaises(StorageError):
                store.collect_file(self.path, self.lookup)
        self.assertEqual(read_report(self.database, self.day), [("DE", 1)])

    def test_replacement_detected(self):
        self.append(record())
        with self.store() as store:
            store.collect_file(self.path, self.lookup)
            replacement = self.root / "replacement"
            replacement.write_text(record() * 2)
            replacement.replace(self.path)
            with self.assertRaises(StorageError):
                store.collect_file(self.path, self.lookup)
        self.assertEqual(read_report(self.database, self.day), [("DE", 1)])

    def test_failure_does_not_commit_partial_batch(self):
        self.append(record() * 2)

        class FailingLookup:
            calls = 0

            def lookup(self, _):
                self.calls += 1
                if self.calls == 2:
                    raise RuntimeError("Simulated failure")
                return "DE"

        with self.store() as store:
            with self.assertRaises(RuntimeError):
                store.collect_file(self.path, FailingLookup())
            self.assertEqual(store.collect_file(self.path, self.lookup).matched, 2)
        self.assertEqual(read_report(self.database, self.day), [("DE", 2)])

    def test_rule_changes_backfill_without_double_count(self):
        self.append(record() + record(rule=OTHER, version=6))
        with self.store() as store:
            self.assertEqual(store.collect_file(self.path, self.lookup).matched, 1)
        with self.store([RULE, OTHER]) as store:
            self.assertEqual(store.collect_file(self.path, self.lookup).matched, 1)
            self.assertEqual(store.collect_file(self.path, self.lookup).scanned, 0)
        self.assertEqual(read_report(self.database, self.day), [("DE", 1), ("US", 1)])
        self.append(record() + record(rule=OTHER, version=6))
        with self.store([OTHER]) as store:
            self.assertEqual(store.collect_file(self.path, self.lookup).matched, 1)
        self.assertEqual(read_report(self.database, self.day), [("US", 2)])
        with self.store([RULE, OTHER]) as store:
            self.assertEqual(store.collect_file(self.path, self.lookup).matched, 1)
            self.assertEqual(store.collect_file(self.path, self.lookup).scanned, 0)
        self.assertEqual(read_report(self.database, self.day), [("DE", 2), ("US", 2)])

    def test_v1_migration_preserves_totals_offsets_and_adds_rule(self):
        self.append(record() + record(rule=OTHER, version=6))
        with self.store() as store:
            store.collect_file(self.path, self.lookup)
        # Reconstruct the exact version 1 schema using a counted log, as it
        # exists on an upgraded firewall. No raw production data is used.
        with sqlite3.connect(self.database) as db:
            db.execute("ALTER TABLE checkpoints RENAME TO new_checkpoints")
            db.execute("""
                CREATE TABLE checkpoints (
                    name TEXT PRIMARY KEY, device INTEGER NOT NULL,
                    inode INTEGER NOT NULL, offset INTEGER NOT NULL,
                    anchor TEXT NOT NULL, scanned INTEGER NOT NULL,
                    ignored INTEGER NOT NULL, malformed INTEGER NOT NULL,
                    matched INTEGER NOT NULL
                )
            """)
            db.execute("""
                INSERT INTO checkpoints SELECT
                    name, device, inode, offset, anchor, scanned, ignored, malformed, matched
                FROM new_checkpoints
            """)
            db.execute("DROP TABLE new_checkpoints")
            db.execute("PRAGMA user_version=1")
        from report_api import build_report
        self.assertEqual(build_report(self.database, self.day)["periods"]["today"]["total"], 1)
        with self.store([RULE, OTHER]) as store:
            self.assertEqual(store.collect_file(self.path, self.lookup).matched, 1)
            self.assertEqual(store.collect_file(self.path, self.lookup).scanned, 0)
            self.assertEqual(store.connection.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertEqual(read_report(self.database, self.day), [("DE", 1), ("US", 1)])
        self.assertEqual(build_report(self.database, self.day)["periods"]["today"]["checkpoint_days"], 1)

    def test_concurrent_selection_change_fails_old_collector(self):
        self.append(record())
        with self.store() as first, self.store([OTHER]) as second:
            with self.assertRaises(StorageError):
                first.collect_file(self.path, self.lookup)
            self.assertEqual(second.collect_file(self.path, self.lookup).matched, 0)

    def test_malformed_complete_record_not_retried(self):
        self.append("bad record\n" + record())
        with self.store() as store:
            self.assertEqual(store.collect_file(self.path, self.lookup).malformed, 1)
            self.assertEqual(store.collect_file(self.path, self.lookup).scanned, 0)
            stored = store.connection.execute("SELECT scanned, malformed FROM checkpoints").fetchone()
            self.assertEqual(stored, (2, 1))
        self.assertEqual(read_report(self.database, self.day), [("DE", 1)])

    def test_no_raw_ips_in_database(self):
        self.append(record())
        with self.store() as store:
            store.collect_file(self.path, self.lookup)
        self.assertNotIn(b"192.0.2.1", self.database.read_bytes())
        self.assertNotIn(b"198.51.100.1", self.database.read_bytes())

    def test_report_does_not_create_database(self):
        with self.assertRaises(sqlite3.Error):
            read_report(self.database, self.day)
        self.assertFalse(self.database.exists())


if __name__ == "__main__":
    unittest.main()
