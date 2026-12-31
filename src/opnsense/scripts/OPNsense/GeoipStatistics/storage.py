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
import signal
import sqlite3
import sys
import time

from collector import FilterLogError, parse_packet
from geoip_lookup import DEFAULT_DIRECTORY, GeoIPDataError, GeoIPLookup

_LOG_NAME = re.compile(r"filter_(\d{8})\.log")
_ANCHOR_BYTES = 4096
_SCHEMA_VERSION = 3


class StorageError(RuntimeError):
    """Unsafe to continue collecting without operator intervention."""


@dataclass
class Batch:
    scanned: int = 0
    ignored: int = 0
    malformed: int = 0
    matched: int = 0
    blocked: int = 0
    allowed: int = 0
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


def _rule_selection(rules, allow_empty=False):
    rules = sorted(set(rules))
    if (not rules and not allow_empty) or any(not label or label == "0" for label in rules):
        raise ValueError("Select at least one non-empty, non-zero rule label")
    return rules


class StatisticsStore:
    """Aggregate counters and file checkpoints in the same SQLite transaction.

    Each rule has its own checkpoint per log file. New rules can backfill
    retained logs; deselected rules keep their historical totals and offsets.
    Log file names are daily and immutable; changed/truncated files fail closed
    instead of restarting at byte zero and double-counting old traffic.
    The trailing anchor detects common rewrites but not every possible in-place
    edit in older bytes. Rotation must retain daily files until collected.
    """

    def __init__(self, path, rules, pass_rules=(), retention=0):
        self.rules = frozenset(_rule_selection(rules, allow_empty=True))
        self.pass_rules = frozenset(_rule_selection(pass_rules, allow_empty=True))
        self.selections = frozenset((r, "block") for r in self.rules) | frozenset((r, "pass") for r in self.pass_rules)
        if not self.selections:
            raise ValueError("Select at least one rule")
        if not 0 <= retention <= 3650:
            raise ValueError("Invalid retention")
        self.retention = retention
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
                self._create_v3_tables(db)
            elif version in (1, 2):
                if version == 1:
                    self._migrate_v1(db)
                self._migrate_v2(db)
            elif version != _SCHEMA_VERSION:
                raise StorageError(f"Unsupported database schema version {version}")
            for key, value in (("rules", json.dumps(sorted(self.rules))),
                               ("pass_rules", json.dumps(sorted(self.pass_rules))),
                               ("retention_days", str(self.retention))):
                db.execute("INSERT INTO configuration VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                           (key, value))
            db.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
            db.commit()
        except BaseException:
            db.rollback()
            raise

    @staticmethod
    def _create_checkpoints(db, v2=False):
        action = "" if v2 else "action TEXT NOT NULL CHECK(action IN ('pass','block')),"
        pk = "name, rule" if v2 else "name, rule, action"
        db.execute(f"""
            CREATE TABLE checkpoints (
                name TEXT NOT NULL, rule TEXT NOT NULL, {action}
                device INTEGER NOT NULL, inode INTEGER NOT NULL,
                offset INTEGER NOT NULL, anchor TEXT NOT NULL,
                scanned INTEGER NOT NULL, ignored INTEGER NOT NULL,
                malformed INTEGER NOT NULL, matched INTEGER NOT NULL,
                PRIMARY KEY({pk})
            )
        """)

    @classmethod
    def _create_v3_tables(cls, db):
        db.execute("""
            CREATE TABLE country_totals (
                day TEXT NOT NULL, rule TEXT NOT NULL,
                action TEXT NOT NULL CHECK(action IN ('pass','block')),
                country TEXT NOT NULL, packets INTEGER NOT NULL CHECK(packets >= 0),
                PRIMARY KEY(day, rule, action, country)
            )
        """)
        db.execute("""
            CREATE TABLE hourly_totals (
                day TEXT NOT NULL, hour INTEGER NOT NULL CHECK(hour BETWEEN 0 AND 23),
                rule TEXT NOT NULL, action TEXT NOT NULL CHECK(action IN ('pass','block')),
                packets INTEGER NOT NULL CHECK(packets >= 0),
                PRIMARY KEY(day, hour, rule, action)
            )
        """)
        cls._create_checkpoints(db)

    def _migrate_v2(self, db):
        # Prior releases counted only blocks and kept daily totals. Preserve
        # their counters/offsets exactly; hourly history cannot be invented.
        db.execute("ALTER TABLE country_totals RENAME TO country_totals_v2")
        db.execute("ALTER TABLE checkpoints RENAME TO checkpoints_v2")
        self._create_v3_tables(db)
        db.execute("INSERT INTO country_totals SELECT day, rule, 'block', country, packets FROM country_totals_v2")
        db.execute("""
            INSERT INTO checkpoints SELECT name, rule, 'block', device, inode, offset,
                anchor, scanned, ignored, malformed, matched FROM checkpoints_v2
        """)
        db.execute("DROP TABLE country_totals_v2")
        db.execute("DROP TABLE checkpoints_v2")

    def _migrate_v1(self, db):
        saved = db.execute("SELECT value FROM configuration WHERE key='rules'").fetchone()
        if saved is None:
            raise StorageError("Missing version 1 rule selection")
        old_rules = _rule_selection(json.loads(saved[0]))
        db.execute("ALTER TABLE checkpoints RENAME TO checkpoints_v1")
        self._create_checkpoints(db, v2=True)
        for rule in old_rules:
            # The old scanner had a common file offset for all selected rules.
            # Its diagnostic counters were shared, not per-rule; preserve the
            # original offsets exactly and keep packet totals unchanged.
            db.execute("""
                INSERT INTO checkpoints
                SELECT name, ?, device, inode, offset, anchor, scanned, ignored,
                    malformed, matched FROM checkpoints_v1
            """, (rule,))
        db.execute("DROP TABLE checkpoints_v1")
        db.execute("PRAGMA user_version = 2")

    def _check_selection(self):
        current = dict(self.connection.execute("SELECT key, value FROM configuration WHERE key IN ('rules', 'pass_rules', 'retention_days')"))
        if (json.loads(current.get("rules", "[]")) != sorted(self.rules)
                or json.loads(current.get("pass_rules", "[]")) != sorted(self.pass_rules)
                or current.get("retention_days") != str(self.retention)):
            raise StorageError("Another collector changed the active rule selection")

    def retention_floor(self):
        row = self.connection.execute("SELECT value FROM configuration WHERE key='retention_floor'").fetchone()
        return row[0] if row else ""

    def prune(self, today=None):
        """Expire only aggregates/checkpoints, never the source filter logs."""
        today = today or date.today()
        db = self.connection
        db.execute("BEGIN IMMEDIATE")
        try:
            self._check_selection()
            floor = self.retention_floor()
            cutoff = (today - timedelta(days=self.retention - 1)).isoformat() if self.retention else ""
            cutoff = max(floor, cutoff)
            if cutoff > floor:
                for table in ("country_totals", "hourly_totals"):
                    db.execute(f"DELETE FROM {table} WHERE day < ?", (cutoff,))
                db.execute("DELETE FROM checkpoints WHERE name < ?", ("filter_" + cutoff.replace("-", "") + ".log",))
                db.execute("INSERT INTO configuration VALUES ('retention_floor', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (cutoff,))
            db.commit()
        except BaseException:
            db.rollback()
            raise
        return cutoff

    def mark_success(self):
        from datetime import datetime
        self.connection.execute("""
            INSERT INTO configuration VALUES ('last_success_at', ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
        """, (datetime.now().astimezone().isoformat(timespec="seconds"),))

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
            self._check_selection()
            floor = self.retention_floor()
            if floor and path.name < "filter_" + floor.replace("-", "") + ".log":
                db.commit()
                return Batch()
            # Rules with identical checkpoints share one read of the file.
            existing = {tuple(row[:2]): row[2:] for row in db.execute("""
                SELECT rule, action, device, inode, offset, anchor FROM checkpoints
                WHERE name=?
            """, (path.name,))}
            groups = {}
            for selection in sorted(self.selections):
                groups.setdefault(existing.get(selection), set()).add(selection)
            total = Batch()
            with path.open("rb") as source:
                device, inode = _log_identity(os.fstat(source.fileno()))
                limit = os.fstat(source.fileno()).st_size
                for previous, rules in groups.items():
                    offset = 0
                    if previous is not None:
                        old_device, old_inode, offset, anchor = previous
                        if (device, inode) != (old_device, old_inode):
                            raise StorageError(f"{path.name}: log file replaced; refusing to count it twice")
                        if offset > limit or _anchor(source, offset) != anchor:
                            raise StorageError(f"{path.name}: log truncated or modified at checkpoint")
                        if offset == limit:
                            continue
                    source.seek(offset)
                    remaining = limit - offset
                    batch = Batch()
                    counts = Counter()
                    hourly = Counter()
                    matched_by_rule = Counter()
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
                            packet = parse_packet(line.decode("utf-8"), rules)
                        except (FilterLogError, UnicodeError):
                            batch.malformed += 1
                            continue
                        if packet is None or (floor and packet.timestamp.date().isoformat() < floor):
                            batch.ignored += 1
                        else:
                            country = lookup.lookup(packet.source)
                            day = packet.timestamp.date().isoformat()
                            counts[(day, packet.rule, packet.action, country)] += 1
                            hourly[(day, packet.timestamp.hour, packet.rule, packet.action)] += 1
                            matched_by_rule[(packet.rule, packet.action)] += 1
                            batch.matched += 1
                            if packet.action == "pass":
                                batch.allowed += 1
                            else:
                                batch.blocked += 1

                    if previous is not None and _anchor(source, previous[2]) != previous[3]:
                        raise StorageError(f"{path.name}: checkpoint changed during collection")
                    if (os.fstat(source.fileno()).st_size < limit
                            or _log_identity(path.stat()) != (device, inode)):
                        raise StorageError(f"{path.name}: log changed during collection")
                    new_anchor = _anchor(source, offset)
                    db.executemany("""
                        INSERT INTO country_totals(day, rule, action, country, packets) VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(day, rule, action, country) DO UPDATE SET packets=packets+excluded.packets
                    """, ((*key, count) for key, count in counts.items()))
                    db.executemany("""
                        INSERT INTO hourly_totals VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(day, hour, rule, action) DO UPDATE SET packets=packets+excluded.packets
                    """, ((*key, count) for key, count in hourly.items()))
                    db.executemany("""
                        INSERT INTO checkpoints VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(name, rule, action) DO UPDATE SET offset=excluded.offset, anchor=excluded.anchor,
                            scanned=scanned+excluded.scanned, ignored=ignored+excluded.ignored,
                            malformed=malformed+excluded.malformed, matched=matched+excluded.matched
                    """, ((path.name, rule, action, device, inode, offset, new_anchor, batch.scanned,
                           batch.scanned - batch.malformed - matched_by_rule[(rule, action)],
                           batch.malformed, matched_by_rule[(rule, action)]) for rule, action in rules))
                    for field in total.__dataclass_fields__:
                        setattr(total, field, getattr(total, field) + getattr(batch, field))
            db.commit()
            return total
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
        rules = json.loads(db.execute("SELECT value FROM configuration WHERE key='rules'").fetchone()[0])
        placeholders = ",".join("?" for _ in rules)
        return db.execute(f"""
            SELECT country, SUM(packets) AS total FROM country_totals
            WHERE day=? AND action='block' AND rule IN ({placeholders}) GROUP BY country ORDER BY total DESC, country
        """, (day.isoformat(), *rules)).fetchall()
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


def collect_batch(store, lookup, log_dir, should_stop=lambda: False, verbose=True, quiet=False):
    """Collect all retained daily logs with one already-loaded GeoIP index."""
    totals = Batch()
    floor = store.prune()
    for path in daily_logs(log_dir):
        if floor and path.name < "filter_" + floor.replace("-", "") + ".log":
            continue
        if should_stop():
            break
        if verbose:
            print(f"Collecting {path.name}...", file=sys.stderr, flush=True)
        batch = store.collect_file(path, lookup)
        for field in totals.__dataclass_fields__:
            setattr(totals, field, getattr(totals, field) + getattr(batch, field))
        if not quiet and (verbose or batch.scanned or batch.incomplete_tail):
            print(f"  {path.name}: new records: {batch.scanned:,}; blocked: {batch.blocked:,}; allowed: {batch.allowed:,}", flush=True)
    if not quiet:
        print(f"New records: {totals.scanned:,}; blocked: {totals.blocked:,}; allowed: {totals.allowed:,}; "
              f"ignored: {totals.ignored:,}; malformed: {totals.malformed:,}; "
              f"incomplete tails (pending): {totals.incomplete_tail}", flush=True)
    if totals.malformed:
        print("Warning: malformed records were not counted.", file=sys.stderr, flush=True)
    if not should_stop():
        store.mark_success()
    return totals


def watch(store, lookup, log_dir, interval, should_stop, wait_for_next, quiet=False):
    """Keep the index alive and rediscover daily logs on every cycle.

    A failed GeoIP reload skips the cycle instead of classifying using stale
    data. Other storage/log failures propagate, so a failed service cannot
    silently appear healthy. Previously committed file batches remain valid.
    """
    while not should_stop():
        started = time.monotonic()
        try:
            if lookup.reload_if_changed():
                print("GeoIP index reloaded.", file=sys.stderr, flush=True)
        except GeoIPDataError as exc:
            print(f"GeoIP reload failed; collection skipped: {exc}",
                  file=sys.stderr, flush=True)
        else:
            collect_batch(store, lookup, log_dir, should_stop, verbose=False, quiet=quiet)
            if not quiet:
                print(f"Collection cycle: {time.monotonic() - started:.2f} s", flush=True)
        if not should_stop():
            wait_for_next(interval)


def positive_interval(value):
    interval = int(value)
    if interval < 1:
        raise argparse.ArgumentTypeError("Interval must be at least one second")
    return interval


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect", help="Collect new records from retained daily logs")
    collect.add_argument("--log-dir", type=Path, default=Path("/var/log/filter"))
    collect.add_argument("--geoip-dir", type=Path, default=DEFAULT_DIRECTORY)
    collect.add_argument("--rule", default=[], action="append")
    collect.add_argument("--pass-rule", default=[], action="append")
    collect.add_argument("--retention", default=0, type=int, help="Days to retain; 0 = unlimited")
    collect.add_argument("--interval", type=positive_interval,
                         help="Repeat in the foreground every N seconds; default: one-shot")
    collect.add_argument("--quiet", action="store_true", help="Suppress routine watch output")
    report = commands.add_parser("report", help="Report stored daily totals without reading logs")
    report.add_argument("--date", default="today", type=date_argument)
    args = parser.parse_args(argv)
    stop_requested = False

    def request_stop(_signum, _frame):
        nonlocal stop_requested
        stop_requested = True

    def should_stop():
        return stop_requested

    def wait_for_next(seconds):
        deadline = time.monotonic() + seconds
        while not should_stop():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(1, remaining))

    previous_handlers = {}
    try:
        if args.command == "report":
            print_day_report(args.database, args.date)
            return 0
        # New files created by this command are private to the invoking user.
        os.umask(0o077)
        rules = _rule_selection(args.rule, allow_empty=True)
        if args.interval is not None:
            for signum in (signal.SIGINT, signal.SIGTERM):
                previous_handlers[signum] = signal.signal(signum, request_stop)
        print("Loading GeoIP index...", file=sys.stderr, flush=True)
        started = time.monotonic()
        lookup = GeoIPLookup(args.geoip_dir)
        print(f"GeoIP index ready ({time.monotonic()-started:.1f} s)", file=sys.stderr, flush=True)
        with StatisticsStore(args.database, rules, args.pass_rule, args.retention) as store:
            if args.interval is None:
                totals = collect_batch(store, lookup, args.log_dir)
                return 1 if totals.malformed else 0
            print(f"Foreground collection every {args.interval} s; Ctrl+C to stop.",
                  file=sys.stderr, flush=True)
            watch(store, lookup, args.log_dir, args.interval, should_stop, wait_for_next, quiet=args.quiet)
            print("Collector stopped.", flush=True)
            return 0
    except KeyboardInterrupt:
        print("Collector interrupted.", file=sys.stderr, flush=True)
        return 130
    except (OSError, GeoIPDataError, ValueError, sqlite3.Error, StorageError) as exc:
        print(f"GeoIP statistics failed: {exc}", file=sys.stderr, flush=True)
        return 2
    finally:
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    sys.exit(main())
