"""Read-only JSON reporting endpoint for configd and the OPNsense UI."""

import argparse
from contextlib import closing
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sqlite3

from storage import _SCHEMA_VERSION

DEFAULT_DATABASE = Path("/var/db/geoip-statistics/statistics.sqlite")


def build_report(path, today=None):
    """Return all bounded reporting periods from one consistent DB snapshot."""
    today = today or date.today()
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version not in (1, _SCHEMA_VERSION):
                raise ValueError("Unsupported database schema")
            config = dict(conn.execute("SELECT key, value FROM configuration"))
            rules = json.loads(config["rules"])
            if not isinstance(rules, list) or not rules:
                raise ValueError("Missing rule selection")
            placeholders = ",".join("?" for _ in rules)
            # A checkpoint means a log file was processed, not that coverage is
            # complete. It also exists for a log with no matching packets.
            if version == 1:
                checkpoints = {row["name"] for row in conn.execute("SELECT name FROM checkpoints")}
                malformed = conn.execute("SELECT COALESCE(SUM(malformed), 0) FROM checkpoints").fetchone()[0]
            else:
                checkpoints = {row["name"] for row in conn.execute(f"""
                    SELECT name FROM checkpoints WHERE rule IN ({placeholders})
                    GROUP BY name HAVING COUNT(*)=?
                """, (*rules, len(rules)))}
                # Several rule scans can encounter the same malformed line.
                # This is a conservative diagnostic, not a unique packet count.
                malformed = conn.execute(f"""
                    SELECT COALESCE(SUM(n), 0) FROM (
                        SELECT MAX(malformed) AS n FROM checkpoints
                        WHERE rule IN ({placeholders}) GROUP BY name
                    )
                """, rules).fetchone()[0]
            periods = {}
            for key, start, end in (
                ("today", today, today),
                ("yesterday", today - timedelta(days=1), today - timedelta(days=1)),
                ("last7", today - timedelta(days=6), today),
                ("last30", today - timedelta(days=29), today),
                ("year", date(today.year, 1, 1), today),
            ):
                rows = conn.execute(f"""
                    SELECT country, SUM(packets) AS packets
                    FROM country_totals WHERE day BETWEEN ? AND ?
                    AND rule IN ({placeholders})
                    GROUP BY country ORDER BY packets DESC, country
                """, (start.isoformat(), end.isoformat(), *rules)).fetchall()
                countries = [dict(row) for row in rows]
                days = (end - start).days + 1
                observed = sum(
                    f"filter_{(start + timedelta(days=n)):%Y%m%d}.log" in checkpoints
                    for n in range(days)
                )
                periods[key] = {
                    "from": start.isoformat(),
                    "to": end.isoformat(),
                    "total": sum(row["packets"] for row in countries),
                    "unknown": sum(row["packets"] for row in countries if row["country"] == "ZZ"),
                    "checkpoint_days": observed,
                    "period_days": days,
                    "countries": countries,
                }
            return {
                "status": "ok",
                "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "malformed_records": malformed,
                "last_success_at": config.get("last_success_at"),
                "rules": rules,
                "periods": periods,
            }
        finally:
            conn.rollback()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args(argv)
    if not args.database.is_file():
        payload = {"status": "unavailable"}
    else:
        try:
            payload = build_report(args.database)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            # Do not expose paths, SQL or other implementation details to UI.
            payload = {"status": "error"}
    # Semantic errors are JSON responses, not configd transport failures.
    print(json.dumps(payload, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
