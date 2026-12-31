"""Persistent, incremental GeoIP statistics for the collector prototype."""

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

from collector import FilterLogError, parse_block
from geoip_lookup import DEFAULT_DIRECTORY, GeoIPDataError, GeoIPLookup

_LOG_NAME = re.compile(r"filter_(\d{8})\.log")
_ANCHOR_BYTES = 4096
_SCHEMA_VERSION = 1


class StorageError(RuntimeError):
    """Unsafe to continue collecting without operator intervention."""


@dataclass
class Batch:
    scanned: int = 0
    ignored: int = 0
    malformed: int = 0
    matched: int = 0
    incomplete_tail: int = 0


def _anchor(source, offset):
    """Fingerprint the bytes immediately preceding a saved record boundary."""
    source.seek(max(0, offset - _ANCHOR_BYTES))
    content = source.read(min(offset, _ANCHOR_BYTES))
    if len(content) != min(offset, _ANCHOR_BYTES):
        raise StorageError("Log was truncated while reading its checkpoint")
    return hashlib.sha256(content).hexdigest()


def _log_identity(stat):
    return stat.st_dev, stat.st_ino


def _rule_selection(rules):
    rules = sorted(set(rules))
    if not rules or any(not label or label == "0" for label in rules):
        raise ValueError("Select at least one non-empty, non-zero rule label")
    return rules


class StatisticsStore:
    """Aggregate counters and file checkpoints in the same SQLite transaction.

    The rule selection is fixed for a database in this prototype: changing it
    would otherwise silently skip historical records for newly selected rules.
    Log file names are daily and immutable; changed/truncated files fail closed
    instead of restarting at byte zero and double-counting old traffic.
    The trailing anchor detects common rewrites but not every possible in-place
    edit in older bytes. Rotation must retain daily files until collected.
    """

    def __init__(self, path, rules):
        self.rules = frozenset(_rule_selection(rules))
        self.connection = sqlite3.connect(path, timeout=30, isolation_level=None)
        try:
            self._initialize()
        except BaseException:
            self.connection.close()
            raise

    def _initialize(self):
        db = self.connection
        db.execute("BEGIN IMMEDIATE")
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.execute("CREATE TABLE configuration (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                db.execute("""
                    CREATE TABLE country_totals (
                        day TEXT NOT NULL,
                        rule TEXT NOT NULL,
                        country TEXT NOT NULL,
                        packets INTEGER NOT NULL CHECK(packets >= 0),
                        PRIMARY KEY(day, rule, country)
                    )
                """)
                db.execute("""
                    CREATE TABLE checkpoints (
                        name TEXT PRIMARY KEY,
                        device INTEGER NOT NULL,
                        inode INTEGER NOT NULL,
                        offset INTEGER NOT NULL,
                        anchor TEXT NOT NULL,
                        scanned INTEGER NOT NULL,
                        ignored INTEGER NOT NULL,
                        malformed INTEGER NOT NULL,
                        matched INTEGER NOT NULL
                    )
                """)
                db.execute("INSERT INTO configuration VALUES ('rules', ?)",
                           (json.dumps(sorted(self.rules)),))
                db.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
            elif version != _SCHEMA_VERSION:
                raise StorageError(f"Unsupported database schema version {version}")
            saved = db.execute("SELECT value FROM configuration WHERE key='rules'").fetchone()
            if saved is None or json.loads(saved[0]) != sorted(self.rules):
                raise StorageError("Rule selection changed; use a separate database until migration is supported")
            db.commit()
        except BaseException:
            db.rollback()
            raise

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def collect_file(self, path, lookup):
        """Read complete new records from a single daily log, once per offset."""
        path = Path(path)
        if not _LOG_NAME.fullmatch(path.name) or path.is_symlink():
            raise ValueError("Expected a regular daily filter_YYYYMMDD.log file")
        db = self.connection
        # The lock also serializes concurrent collector invocations so that only
        # one of them reads and commits a given offset.
        db.execute("BEGIN IMMEDIATE")
        try:
            previous = db.execute("""
                SELECT device, inode, offset, anchor FROM checkpoints WHERE name=?
            """, (path.name,)).fetchone()
            with path.open("rb") as source:
                stat = os.fstat(source.fileno())
                device, inode = _log_identity(stat)
                limit = stat.st_size
                offset = 0
                if previous is not None:
                    old_device, old_inode, offset, anchor = previous
                    if (device, inode) != (old_device, old_inode):
                        raise StorageError(f"{path.name}: log file replaced; refusing to count it twice")
                    if offset > limit or _anchor(source, offset) != anchor:
                        raise StorageError(f"{path.name}: log truncated or modified at checkpoint")
                source.seek(offset)
                remaining = limit - offset
                batch = Batch()
                counts = Counter()
                while remaining:
                    line = source.readline(remaining)
                    if not line:
                        raise StorageError(f"{path.name}: log truncated while reading")
                    remaining -= len(line)
                    if not line.endswith(b"\n"):
                        batch.incomplete_tail = 1
                        break
                    offset += len(line)
                    batch.scanned += 1
                    try:
                        packet = parse_block(line.decode("utf-8"), self.rules)
                    except (FilterLogError, UnicodeError):
                        batch.malformed += 1
                        continue
                    if packet is None:
                        batch.ignored += 1
                    else:
                        country = lookup.lookup(packet.source)
                        counts[(packet.timestamp.date().isoformat(), packet.rule, country)] += 1
                        batch.matched += 1

                # Verify the original checkpoint still belongs to the same file.
                if previous is not None and _anchor(source, previous[2]) != previous[3]:
                    raise StorageError(f"{path.name}: checkpoint changed during collection")
                if (os.fstat(source.fileno()).st_size < limit
                        or _log_identity(path.stat()) != (device, inode)):
                    raise StorageError(f"{path.name}: log changed during collection")
                new_anchor = _anchor(source, offset)

            db.executemany("""
                INSERT INTO country_totals(day, rule, country, packets) VALUES (?, ?, ?, ?)
                ON CONFLICT(day, rule, country) DO UPDATE SET packets=packets+excluded.packets
            """, ((*key, count) for key, count in counts.items()))
            db.execute("""
                INSERT INTO checkpoints VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET offset=excluded.offset, anchor=excluded.anchor,
                    scanned=scanned+excluded.scanned, ignored=ignored+excluded.ignored,
                    malformed=malformed+excluded.malformed, matched=matched+excluded.matched
            """, (path.name, device, inode, offset, new_anchor, batch.scanned,
                  batch.ignored, batch.malformed, batch.matched))
            db.commit()
            return batch
        except BaseException:
            db.rollback()
            raise


def daily_logs(directory):
    """Ignore latest.log and other aliases, scanning each daily log once."""
    paths = sorted(p for p in Path(directory).iterdir()
                   if _LOG_NAME.fullmatch(p.name) and not p.is_symlink() and p.is_file())
    if not paths:
        raise StorageError(f"No daily firewall log files found in {directory}")
    return paths


def date_argument(value):
    if value == "today":
        return date.today()
    if value == "yesterday":
        return date.today() - timedelta(days=1)
    return date.fromisoformat(value)


def read_report(path, day):
    """Read an existing database without loading the GeoIP index or writing."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version != _SCHEMA_VERSION:
            raise StorageError(f"Unsupported database schema version {version}")
        return db.execute("""
            SELECT country, SUM(packets) AS total FROM country_totals
            WHERE day=? GROUP BY country ORDER BY total DESC, country
        """, (day.isoformat(),)).fetchall()
    finally:
        db.close()


def print_day_report(path, day, output=sys.stdout):
    rows = read_report(path, day)
    total = sum(count for _, count in rows)
    print(f"GeoIP blocked packet report - {day.isoformat()}", file=output)
    print(f"{'Country':<10}{'Blocked':>12}{'Share':>10}", file=output)
    print("-" * 32, file=output)
    for country, count in rows:
        print(f"{country:<10}{count:>12,d}{count / total * 100:>9.1f}%", file=output)
    print("-" * 32, file=output)
    print(f"Total blocked: {total:,}", file=output)
    if not rows:
        print("No matching records collected for this day (coverage not guaranteed).", file=output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect", help="Collect new records from retained daily logs")
    collect.add_argument("--log-dir", type=Path, default=Path("/var/log/filter"))
    collect.add_argument("--geoip-dir", type=Path, default=DEFAULT_DIRECTORY)
    collect.add_argument("--rule", required=True, action="append")
    report = commands.add_parser("report", help="Report stored daily totals without reading logs")
    report.add_argument("--date", default="today", type=date_argument)
    args = parser.parse_args(argv)
    try:
        if args.command == "report":
            print_day_report(args.database, args.date)
            return 0
        # New files created by this command are private to the invoking user.
        os.umask(0o077)
        rules = _rule_selection(args.rule)
        paths = daily_logs(args.log_dir)
        print("Loading GeoIP index...", file=sys.stderr, flush=True)
        started = time.monotonic()
        lookup = GeoIPLookup(args.geoip_dir)
        print(f"GeoIP index ready ({time.monotonic()-started:.1f} s)", file=sys.stderr, flush=True)
        totals = Batch()
        with StatisticsStore(args.database, rules) as store:
            for path in paths:
                print(f"Collecting {path.name}...", file=sys.stderr, flush=True)
                batch = store.collect_file(path, lookup)
                for field in totals.__dataclass_fields__:
                    setattr(totals, field, getattr(totals, field) + getattr(batch, field))
                print(f"  New records: {batch.scanned:,}; blocked: {batch.matched:,}", flush=True)
        print(f"New records: {totals.scanned:,}; blocked: {totals.matched:,}; "
              f"ignored: {totals.ignored:,}; malformed: {totals.malformed:,}; "
              f"incomplete tails (pending): {totals.incomplete_tail}")
        if totals.malformed:
            print("Warning: malformed records were not counted.", file=sys.stderr)
        return 1 if totals.malformed else 0
    except (OSError, GeoIPDataError, ValueError, sqlite3.Error, StorageError) as exc:
        print(f"GeoIP statistics failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
