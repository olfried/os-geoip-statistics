"""Fixed-path administrative backend for the GeoIP statistics service."""
import argparse
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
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
from report_api import DEFAULT_DATABASE, build_report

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
    pass_rules: tuple = ()
    retention: int = 0


def read_settings(path=CONFIG):
    root = ET.parse(path).getroot()
    general = root.find("./OPNsense/geoipstatistics/general")
    if general is None:
        return Settings(False, (), 10)
    enabled = general.findtext("enabled", "0")
    interval = int(general.findtext("interval", "10"))
    if enabled not in ("0", "1") or not 10 <= interval <= 300:
        raise ValueError("Invalid service settings")
    def rule_list(field):
        raw = general.findtext(field, "")
        values = tuple(sorted(set(raw.split(",")))) if raw else ()
        if any(not LABEL_RE.fullmatch(rule) for rule in values):
            raise ValueError("Invalid rule labels")
        return values
    rules = rule_list("rules")
    pass_rules = rule_list("pass_rules")
    retention = int(general.findtext("retention", "0"))
    if retention not in (0, 7, 30, 90, 180, 365, 730):
        raise ValueError("Invalid retention")
    if len(rules) + len(pass_rules) > 16 or (enabled == "1" and not (rules or pass_rules)):
        raise ValueError("Select 1–16 logged rules when enabled")
    return Settings(enabled == "1", rules, interval, pass_rules, retention)


def database_rules(path=DEFAULT_DATABASE, key="rules"):
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        row = db.execute("SELECT value FROM configuration WHERE key=?", (key,)).fetchone()
        if not row:
            return []
        return [r for r in json.loads(row[0]) if isinstance(r, str) and LABEL_RE.fullmatch(r)]


def discover_rules(pf_text, config_root=None):
    """Offer loaded logged pass/block rules; the collector counts inbound only."""
    descriptions = {}
    if config_root is not None:
        # OPNsense's legacy rules and MVC Filter model use different names
        # for the description field. Do not mix in NAT or other rule models.
        legacy = config_root.findall("./filter/rule")
        mvc = config_root.findall("./OPNsense/Firewall/Filter/rules/rule")
        for rule in legacy + mvc:
            uid = rule.attrib.get("uuid", "") or rule.findtext("uuid", "")
            desc = (rule.findtext("description", "").strip() or rule.findtext("descr", "").strip())
            if LABEL_RE.fullmatch(uid) and desc:
                descriptions[uid] = desc
    rules = {}
    for line in pf_text.splitlines():
        # Examine only the unquoted rule preamble, not labels or descriptions.
        expression = line.split(' label "', 1)[0].strip()
        prefix = expression.split()
        if not prefix or prefix[0] not in ("block", "pass") or "log" not in prefix or "out" in prefix[:6]:
            continue
        match = RULE_LABEL.search(line)
        if match:
            rule = match.group(1)
            rules.setdefault((rule, prefix[0]), {"id": rule, "action": prefix[0], "description": descriptions.get(rule, ""),
                                    "expression": line[:500], "summary": expression[:500],
                                    "kind": block_rule_kind(expression) if prefix[0] == "block" else "unnamed"})
    return sorted(rules.values(), key=lambda r: (r["description"] or r["expression"], r["id"]))


def block_rule_kind(expression):
    """Describe a few common automatic PF rules without guessing their intent."""
    # Exact expressions: any more complex rule keeps its own description or
    # an explicitly unnamed label and its actual PF conditions.
    known = {
        "block drop in log inet all": "all-ipv4",
        "block drop in log inet6 all": "all-ipv6",
        "block drop in log quick from <virusprot> to any": "virusprot",
        "block drop in log quick inet proto tcp from any port = 0 to any": "tcp-source-zero",
        "block drop in log quick inet proto tcp from any to any port = 0": "tcp-destination-zero",
        "block drop in log quick proto tcp from <sshlockout> to (self) port = https": "https-lockout",
        "block drop in log quick proto tcp from <sshlockout> to (self) port = ssh": "ssh-lockout",
    }
    return known.get(expression, "unnamed")


def suggest_geoip_pair(pf_text, config_root):
    """Suggest only an unambiguous loaded GeoIP allow/catch-all block pair.

    Recognize the actual GeoIP alias type, matching interface, address family,
    protocol, destination and optional destination port, and quick rule order.
    Unrecognized PF syntax or multiple plausible pairs do not yield a suggestion.
    This is a reporting suggestion only, not a firewall policy analysis.
    """
    aliases = config_root.findall("./OPNsense/Firewall/Alias/aliases/alias")
    geoip = {alias.findtext("name", "") for alias in aliases
             if alias.findtext("type", "") == "geoip" and alias.findtext("enabled", "1") == "1"}
    if not geoip:
        return None
    scope = r"on (?P<interface>[\w.:-]+) (?P<family>inet6?)(?: proto (?P<proto>[\w-]+))? from "
    destination = r" to (?P<destination>\S+)(?P<port> port (?:= )?\S+)?"
    pass_pattern = re.compile(r"pass in log quick " + scope + r"<(?P<alias>[^<>\s]+)>" + destination + r"(?: flags \S+)?(?: keep state)?")
    block_pattern = re.compile(r"block (?:drop|return|return-rst) in log quick " + scope + r"(?P<source>any|!\s*<[^<>\s]+>)" + destination)
    scope_keys = ("interface", "family", "proto", "destination", "port")
    occurrences = Counter()
    passes, blocks = [], []
    for position, line in enumerate(pf_text.splitlines()):
        match = RULE_LABEL.search(line)
        if not match:
            continue
        rule_id = match.group(1)
        expression = line.split(' label "', 1)[0].strip()
        action = expression.split()[0] if expression else ""
        occurrences[(rule_id, action)] += 1
        allow = pass_pattern.fullmatch(expression)
        deny = block_pattern.fullmatch(expression)
        if allow and allow["alias"] in geoip:
            passes.append((position, rule_id, allow))
        if deny:
            blocks.append((position, rule_id, deny))
    pairs = []
    for pass_pos, pass_id, allow in passes:
        for block_pos, block_id, deny in blocks:
            if pass_pos >= block_pos or occurrences[(pass_id, "pass")] != 1 or occurrences[(block_id, "block")] != 1:
                continue
            if any(allow[key] != deny[key] for key in scope_keys):
                continue
            if deny["source"] != "any" and re.sub(r"\s+", "", deny["source"]) != "!<" + allow["alias"] + ">":
                continue
            pairs.append({"block": block_id, "pass": pass_id, "alias": allow["alias"]})
    return pairs[0] if len(pairs) == 1 else None


def rc(action):
    return subprocess.run([RC, action], capture_output=True, text=True, timeout=90)


def running():
    return rc("onestatus").returncode == 0


def state():
    settings = read_settings()
    return {"status": "ok", "enabled": settings.enabled, "running": running(),
            "interval": settings.interval, "rules": list(settings.rules),
            "pass_rules": list(settings.pass_rules), "retention": settings.retention}


def health(now=None):
    """Report collector health through configd without disclosing raw logs."""
    now = now or datetime.now().astimezone()
    settings = read_settings()
    warning = max(90, 3 * settings.interval)
    critical = max(180, 6 * settings.interval)

    def result(level, message, age=None):
        return {"status": "ok", "level": level, "message": message,
                "age_seconds": age, "warning_seconds": warning, "critical_seconds": critical}

    if not settings.enabled:
        return result(1, "Collector disabled")
    if not running():
        return result(2, "Collector not running")
    if len(settings.rules) != 1 or len(settings.pass_rules) != 1 or settings.rules == settings.pass_rules:
        return result(2, "Expected one configured allow rule and one block rule")

    # A running collector with stale or removed logged rules is not healthy.
    pf = subprocess.run(["/sbin/pfctl", "-sr"], capture_output=True, text=True, check=True, timeout=10)
    loaded = {(rule["id"], rule["action"]) for rule in discover_rules(pf.stdout)}
    if (settings.rules[0], "block") not in loaded or (settings.pass_rules[0], "pass") not in loaded:
        return result(2, "Configured logged firewall rule pair is not loaded")

    if not DEFAULT_DATABASE.is_file():
        return result(2, "Statistics database not available")
    report = build_report(DEFAULT_DATABASE, now=now, only_today=True)
    if sorted(report["rules"]) != list(settings.rules) or sorted(report["pass_rules"]) != list(settings.pass_rules):
        return result(2, "Collector database rule selection differs from configuration")
    if report["retention_days"] != settings.retention:
        return result(2, "Collector retention differs from configuration")
    raw = report.get("last_success_at")
    if not raw:
        return result(2, "No successful collection cycle")
    try:
        last = datetime.fromisoformat(raw)
        if last.utcoffset() is None:
            raise ValueError("Missing timezone")
        age = int((now - last).total_seconds())
    except (ValueError, TypeError):
        return result(3, "Invalid last collection timestamp")
    if age < -60:
        return result(3, "Last collection timestamp is in the future")
    age = max(0, age)
    if age >= critical:
        return result(2, f"Last successful collection {age}s ago", age)
    if age >= warning:
        return result(1, f"Last successful collection {age}s ago", age)
    if not report["periods"]["today"]["checkpoint_days"]:
        return result(1, "Today's filter log has not been collected yet", age)
    return result(0, f"Collector running, last successful collection {age}s ago", age)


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
            str(settings.interval), "--quiet", "--retention", str(settings.retention)]
    for rule in settings.rules:
        args.extend(("--rule", rule))
    for rule in settings.pass_rules:
        args.extend(("--pass-rule", rule))
    return storage.main(args)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("enabled", "run", "rules", "status", "health", "apply"))
    action = parser.parse_args(argv).action
    try:
        if action == "enabled":
            return 0 if read_settings().enabled else 1
        if action == "run":
            return run()
        if action == "rules":
            result = subprocess.run(["/sbin/pfctl", "-sr"], capture_output=True,
                                    text=True, check=True, timeout=10)
            config_root = ET.parse(CONFIG).getroot()
            payload = {"status": "ok", "candidates": discover_rules(result.stdout, config_root),
                       "suggested_pair": suggest_geoip_pair(result.stdout, config_root),
                       "database_rules": database_rules(), "database_pass_rules": database_rules(key="pass_rules")}
        elif action == "status":
            payload = state()
        elif action == "health":
            payload = health()
        else:
            payload = apply()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, sqlite3.Error, ET.ParseError,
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
