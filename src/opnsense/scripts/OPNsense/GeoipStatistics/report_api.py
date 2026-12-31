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
            if conn.execute("PRAGMA user_version").fetchone()[0] != _SCHEMA_VERSION:
                raise ValueError("Unsupported database schema")
            # A checkpoint means a log file was processed, not that coverage is
            # complete. It also exists for a log with no matching packets.
            checkpoints = {row["name"] for row in conn.execute("SELECT name FROM checkpoints")}
            malformed = conn.execute("SELECT COALESCE(SUM(malformed), 0) FROM checkpoints").fetchone()[0]
            periods = {}
            for key, start, end in (
                ("today", today, today),
                ("yesterday", today - timedelta(days=1), today - timedelta(days=1)),
                ("last7", today - timedelta(days=6), today),
            ):
                rows = conn.execute("""
                    SELECT country, SUM(packets) AS packets
                    FROM country_totals WHERE day BETWEEN ? AND ?
                    GROUP BY country ORDER BY packets DESC, country
                """, (start.isoformat(), end.isoformat())).fetchall()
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
        except (OSError, sqlite3.Error, ValueError):
            # Do not expose paths, SQL or other implementation details to UI.
            payload = {"status": "error"}
    # Semantic errors are JSON responses, not configd transport failures.
    print(json.dumps(payload, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
