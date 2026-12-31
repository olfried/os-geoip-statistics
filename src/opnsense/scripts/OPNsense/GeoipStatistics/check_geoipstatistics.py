"""Nagios-compatible local check. The privileged read-only query runs in configd."""
import json
import subprocess
import sys

CONFIGCTL = "/usr/local/sbin/configctl"
STATES = ("OK", "WARNING", "CRITICAL", "UNKNOWN")


def format_check(payload):
    if not isinstance(payload, dict) or payload.get("status") != "ok":
        return 3, "GEOIP UNKNOWN - Collector health unavailable"
    level = payload.get("level")
    message = payload.get("message")
    if type(level) is not int or level not in range(4) or not isinstance(message, str):
        return 3, "GEOIP UNKNOWN - Invalid collector health response"
    message = " ".join(message.replace("|", "/").split())
    line = f"GEOIP {STATES[level]} - {message}"
    age, warning, critical = (payload.get(key) for key in ("age_seconds", "warning_seconds", "critical_seconds"))
    if all(type(value) is int and value >= 0 for value in (age, warning, critical)) and 0 < warning < critical:
        line += f" | collection_age={age}s;{warning};{critical};0;"
    return level, line


def main():
    try:
        result = subprocess.run([CONFIGCTL, "geoipstatistics", "health"],
                                capture_output=True, text=True, check=True, timeout=25)
        payload = json.loads(result.stdout)
        code, line = format_check(payload)
    except (OSError, subprocess.SubprocessError, ValueError):
        code, line = 3, "GEOIP UNKNOWN - Cannot query configd collector health"
    print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
