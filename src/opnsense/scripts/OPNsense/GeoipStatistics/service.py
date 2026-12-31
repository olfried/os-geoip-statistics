"""Fixed-path administrative backend for the GeoIP statistics service."""
import argparse
from contextlib import closing
from dataclasses import dataclass
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import storage
from report_api import DEFAULT_DATABASE

CONFIG = Path("/conf/config.xml")
RC = "/usr/local/etc/rc.d/geoipstatistics"
LOCK = Path("/var/run/geoipstatistics.apply.lock")
LABEL = r"(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})"
LABEL_RE = re.compile(LABEL)
RULE_LABEL = re.compile(r'\blabel "(' + LABEL + r')"')


@dataclass(frozen=True)
class Settings:
    enabled: bool
    rules: tuple
    interval: int


def read_settings(path=CONFIG):
    root = ET.parse(path).getroot()
    general = root.find("./OPNsense/geoipstatistics/general")
    if general is None:
        return Settings(False, (), 10)
    enabled = general.findtext("enabled", "0")
    interval = int(general.findtext("interval", "10"))
    if enabled not in ("0", "1") or not 10 <= interval <= 300:
        raise ValueError("Invalid service settings")
    raw = general.findtext("rules", "")
    rules = tuple(sorted(set(raw.split(",")))) if raw else ()
    if len(rules) > 16 or any(not LABEL_RE.fullmatch(rule) for rule in rules):
        raise ValueError("Invalid rule labels (maximum 16)")
    if enabled == "1" and not rules:
        raise ValueError("Select at least one logged block rule")
    return Settings(enabled == "1", rules, interval)


def database_rules(path=DEFAULT_DATABASE):
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        row = db.execute("SELECT value FROM configuration WHERE key='rules'").fetchone()
        if not row:
            return []
        return [r for r in json.loads(row[0]) if isinstance(r, str) and LABEL_RE.fullmatch(r)]


def discover_rules(pf_text, config_root=None):
    """Offer loaded logged block rules; the collector counts inbound only."""
    descriptions = {}
    if config_root is not None:
        for rule in config_root.iter("rule"):
            uid = rule.attrib.get("uuid", "") or rule.findtext("uuid", "")
            desc = rule.findtext("descr", "")
            if LABEL_RE.fullmatch(uid) and desc:
                descriptions[uid] = desc
    rules = {}
    for line in pf_text.splitlines():
        # Examine only the unquoted rule preamble, not labels or descriptions.
        prefix = line.split(' label "', 1)[0].split()
        if not prefix or prefix[0] != "block" or "log" not in prefix or "out" in prefix[:6]:
            continue
        match = RULE_LABEL.search(line)
        if match:
            rule = match.group(1)
            rules.setdefault(rule, {"id": rule, "description": descriptions.get(rule, ""),
                                    "expression": line[:500]})
    return sorted(rules.values(), key=lambda r: (r["description"] or r["expression"], r["id"]))


def rc(action):
    return subprocess.run([RC, action], capture_output=True, text=True, timeout=90)


def running():
    return rc("onestatus").returncode == 0


def state():
    settings = read_settings()
    return {"status": "ok", "enabled": settings.enabled, "running": running(),
            "interval": settings.interval, "rules": list(settings.rules)}


def apply():
    # Serialize overlapping UI requests. The config has already been saved by
    # the standard OPNsense model controller; no firewall rules are changed.
    os.umask(0o077)
    with LOCK.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        settings = read_settings()
        if running() and rc("onestop").returncode != 0:
            raise RuntimeError("Unable to stop collector")
        if settings.enabled:
            if rc("onestart").returncode != 0:
                raise RuntimeError("Unable to start collector")
            time.sleep(0.5)
            if not running():
                raise RuntimeError("Collector exited during startup")
        return state()


def run():
    settings = read_settings()
    if not settings.enabled:
        return 0
    os.umask(0o077)
    DEFAULT_DATABASE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    args = ["--database", str(DEFAULT_DATABASE), "collect", "--interval",
            str(settings.interval), "--quiet"]
    for rule in settings.rules:
        args.extend(("--rule", rule))
    return storage.main(args)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("enabled", "run", "rules", "status", "apply"))
    action = parser.parse_args(argv).action
    try:
        if action == "enabled":
            return 0 if read_settings().enabled else 1
        if action == "run":
            return run()
        if action == "rules":
            result = subprocess.run(["/sbin/pfctl", "-sr"], capture_output=True,
                                    text=True, check=True, timeout=10)
            payload = {"status": "ok", "candidates": discover_rules(result.stdout, ET.parse(CONFIG).getroot()),
                       "database_rules": database_rules()}
        elif action == "status":
            payload = state()
        else:
            payload = apply()
    except (OSError, RuntimeError, ValueError, sqlite3.Error, ET.ParseError,
            subprocess.SubprocessError) as exc:
        # Keep detailed error output in the service logs, not the Web UI.
        print(f"GeoIP statistics service: {exc}", file=sys.stderr, flush=True)
        if action in ("enabled", "run"):
            return 2
        payload = {"status": "error"}
    print(json.dumps(payload, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
