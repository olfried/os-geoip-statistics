"""Read-only JSON reporting endpoint for configd and the OPNsense UI."""

import argparse
from contextlib import closing
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sqlite3

from storage import _SCHEMA_VERSION

DEFAULT_DATABASE = Path("/var/db/geoip-statistics/statistics.sqlite")


def build_report(path, today=None, *, now=None, only_today=False):
    """Return all bounded reporting periods from one consistent DB snapshot."""
    now = now or datetime.now().astimezone()
    today = today or now.date()
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version not in (1, 2, _SCHEMA_VERSION):
                raise ValueError("Unsupported database schema")
            config = dict(conn.execute("SELECT key, value FROM configuration"))
            rules = json.loads(config["rules"])
            pass_rules = json.loads(config.get("pass_rules", "[]")) if version == 3 else []
            if not isinstance(rules, list) or not isinstance(pass_rules, list) or not (rules or pass_rules):
                raise ValueError("Missing rule selection")
            selections = [(r, "block") for r in rules] + [(r, "pass") for r in pass_rules]
            if version == 3:
                predicate = "(rule, action) IN (" + ",".join("(?,?)" for _ in selections) + ")"
                params = [part for pair in selections for part in pair]
                action = "action"
            else:
                predicate = "rule IN (" + ",".join("?" for _ in rules) + ")"
                params = rules
                action = "'block'"
            # Coverage means processed log files, not necessarily every packet.
            if version == 1:
                checkpoints = {row["name"] for row in conn.execute("SELECT name FROM checkpoints")}
                malformed = conn.execute("SELECT COALESCE(SUM(malformed), 0) FROM checkpoints").fetchone()[0]
            else:
                checkpoints = {row["name"] for row in conn.execute(f"""
                    SELECT name FROM checkpoints WHERE {predicate}
                    GROUP BY name HAVING COUNT(*)=?
                """, (*params, len(selections)))}
                malformed = conn.execute(f"""
                    SELECT COALESCE(SUM(n), 0) FROM (
                        SELECT MAX(malformed) AS n FROM checkpoints
                        WHERE {predicate} GROUP BY name
                    )
                """, params).fetchone()[0]
            periods = {}
            for key, start, end in (
                ("today", today, today),
                ("yesterday", today - timedelta(days=1), today - timedelta(days=1)),
                ("last7", today - timedelta(days=6), today),
                ("last30", today - timedelta(days=29), today),
                ("year", date(today.year, 1, 1), today),
            ):
                if only_today and key != "today":
                    continue
                bindings = (start.isoformat(), end.isoformat(), *params)
                rows = conn.execute(f"""
                    SELECT country, {action} AS action, SUM(packets) AS packets
                    FROM country_totals WHERE day BETWEEN ? AND ? AND {predicate}
                    GROUP BY country, {action}
                """, bindings).fetchall()
                by_country = {}
                for row in rows:
                    item = by_country.setdefault(row["country"], {"country": row["country"], "blocked": 0, "allowed": 0})
                    item["blocked" if row["action"] == "block" else "allowed"] += row["packets"]
                countries = sorted(by_country.values(), key=lambda row: (-(row["blocked"] + row["allowed"]), row["country"]))
                for row in countries:
                    row["packets"] = row["blocked"]  # compatibility with the earlier block report
                blocked = sum(row["blocked"] for row in countries)
                allowed = sum(row["allowed"] for row in countries)
                days = (end - start).days + 1
                observed = sum(f"filter_{(start + timedelta(days=n)):%Y%m%d}.log" in checkpoints for n in range(days))
                daily = {(row["day"], row["action"]): row["packets"] for row in conn.execute(f"""
                    SELECT day, {action} AS action, SUM(packets) AS packets
                    FROM country_totals WHERE day BETWEEN ? AND ? AND {predicate}
                    GROUP BY day, {action}
                """, bindings)}
                # Daily history remains exact after migration. Hours from
                # legacy data are not reconstructed from daily aggregates.
                hourly = (key in ("today", "yesterday"))
                hours = {}
                if hourly and version == 3:
                    hours = {(row["hour"], row["action"]): row["packets"] for row in conn.execute(f"""
                        SELECT hour, action, SUM(packets) AS packets FROM hourly_totals
                        WHERE day BETWEEN ? AND ? AND {predicate} GROUP BY hour, action
                    """, bindings)}
                missing_hours = {action for action, total in (("block", blocked), ("pass", allowed))
                                 if sum(count for (_, a), count in hours.items() if a == action) != total}
                hourly_partial = hourly and bool(missing_hours)
                series = []
                if hourly:
                    for hour in range(24):
                        current_day = start == today == now.date()
                        future = current_day and hour > now.hour
                        available = bool(observed) and not future
                        series.append({"label": f"{hour:02d}:00",
                                       "in_progress": current_day and hour == now.hour,
                                       "blocked": hours.get((hour, "block"), None if "block" in missing_hours else 0) if available and rules else None,
                                       "allowed": hours.get((hour, "pass"), None if "pass" in missing_hours else 0) if available and pass_rules else None})
                else:
                    for n in range(days):
                        day = start + timedelta(days=n)
                        day_string = day.isoformat()
                        available = f"filter_{day:%Y%m%d}.log" in checkpoints
                        series.append({"label": day_string,
                                       "in_progress": day == today == now.date(),
                                       "blocked": daily.get((day_string, "block"), 0) if rules and (available or (day_string, "block") in daily) else None,
                                       "allowed": daily.get((day_string, "pass"), 0) if pass_rules and (available or (day_string, "pass") in daily) else None})
                periods[key] = {
                    "from": start.isoformat(), "to": end.isoformat(),
                    "total": blocked, "blocked": blocked, "allowed": allowed,
                    "unknown": sum(row["blocked"] + row["allowed"] for row in countries if row["country"] == "ZZ"),
                    "checkpoint_days": observed, "period_days": days,
                    "countries": countries, "series": series,
                    "hourly_partial": hourly_partial,
                }
            return {
                "status": "ok",
                "generated_at": now.isoformat(timespec="seconds"),
                "malformed_records": malformed,
                "last_success_at": config.get("last_success_at"),
                "rules": rules, "pass_rules": pass_rules,
                "retention_days": int(config.get("retention_days", "0")),
                "retention_floor": config.get("retention_floor"),
                "periods": periods,
            }
        finally:
            conn.rollback()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--today", action="store_true", help="Return only today's report for the dashboard")
    args = parser.parse_args(argv)
    if not args.database.is_file():
        payload = {"status": "unavailable"}
    else:
        try:
            payload = build_report(args.database, only_today=args.today)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            # Do not expose paths, SQL or other implementation details to UI.
            payload = {"status": "error"}
    # Semantic errors are JSON responses, not configd transport failures.
    print(json.dumps(payload, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
