"""Read-only prototype: count logged inbound blocks by source country.

This scans one finite log snapshot. Incremental storage and scheduling are
deliberately separate from this first reporting/format validation step.
"""

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
import ipaddress
import os
from pathlib import Path
import re
import sys

from geoip_lookup import DEFAULT_DIRECTORY, GeoIPDataError, GeoIPLookup, UNKNOWN


# RFC 5424 envelope: support NILVALUE and one or more structured-data elements.
# OPNsense writes its filterlog CSV after the envelope.
_HEADER = re.compile(
    r"^<\d{1,3}>1 (?P<timestamp>\S+) \S+ filterlog \S+ \S+ "
    r"(?:-|(?:\[(?:\\.|[^\\\]])*\])+) (?P<payload>.*)$"
)


class FilterLogError(ValueError):
    """Invalid or incomplete filterlog record."""


@dataclass(frozen=True)
class BlockedPacket:
    timestamp: datetime
    rule: str
    source: str
    action: str = "block"


def parse_packet(line, selections):
    """Return a selected inbound pass/block or None for an unrelated record.

    Malformed records raise FilterLogError. The source IP exists only in
    memory, so a caller can classify it without retaining raw addresses.
    Rule numbers are deliberately ignored: use the stable PF rule label.
    """
    header = _HEADER.fullmatch(line.rstrip("\r\n"))
    if header is None:
        raise FilterLogError("Unrecognized filterlog envelope")
    fields = header["payload"].split(",", 20)
    if len(fields) < 8:
        raise FilterLogError("Incomplete PF fields")
    if (fields[3], fields[6]) not in selections or fields[6] not in ("block", "pass") or fields[7] != "in":
        return None

    # OPNsense filterlog has different IPv4 and IPv6 field layouts.
    # Reference: opnsense/ports, opnsense/filterlog/files/description.txt.
    if len(fields) < 9:
        raise FilterLogError("Missing address family")
    version = fields[8]
    if version == "4":
        source_index, dest_index = 18, 19
    elif version == "6":
        source_index, dest_index = 15, 16
    else:
        raise FilterLogError("Unsupported address family")
    if len(fields) <= dest_index:
        raise FilterLogError("Incomplete IP header")
    try:
        timestamp = datetime.fromisoformat(header["timestamp"])
        if timestamp.utcoffset() is None:
            raise ValueError("Missing timezone")
        source = ipaddress.ip_address(fields[source_index])
        destination = ipaddress.ip_address(fields[dest_index])
        if source.version != int(version) or destination.version != int(version):
            raise ValueError("Mismatched family")
    except ValueError as exc:
        raise FilterLogError("Invalid timestamp or IP address") from exc
    return BlockedPacket(timestamp, fields[3], str(source), fields[6])


def parse_block(line, rules):
    return parse_packet(line, {(rule, "block") for rule in rules})


@dataclass
class Report:
    counts: Counter
    scanned: int = 0
    ignored: int = 0
    malformed: int = 0
    incomplete_tail: int = 0

    @property
    def matched(self):
        return sum(self.counts.values())


def scan_log(path, lookup, rules):
    """Scan only bytes present at open time; skip a partially written last line.

    Each complete matching log record counts once, including retransmissions.
    This is not a connection count. No raw address is saved or printed.
    """
    rules = frozenset(rules)
    if not rules or any(not rule or rule == "0" for rule in rules):
        raise ValueError("Select at least one non-empty, non-zero rule label")
    report = Report(Counter())
    with Path(path).open("rb") as source:
        remaining = os.fstat(source.fileno()).st_size
        while remaining:
            line = source.readline(remaining)
            if not line:
                raise OSError("Log truncated while scanning; retry")
            remaining -= len(line)
            if not line.endswith(b"\n"):
                report.incomplete_tail += 1
                break
            report.scanned += 1
            try:
                packet = parse_block(line.decode("utf-8"), rules)
            except (FilterLogError, UnicodeError):
                report.malformed += 1
                continue
            if packet is None:
                report.ignored += 1
            else:
                report.counts[lookup.lookup(packet.source)] += 1
    return report


def print_report(report, output):
    print("GeoIP blocked packet report (log snapshot)", file=output)
    print(f"{'Country':<10}{'Blocked':>12}{'Share':>10}", file=output)
    print("-" * 32, file=output)
    for country, count in sorted(report.counts.items(), key=lambda row: (-row[1], row[0])):
        share = count / report.matched * 100
        print(f"{country:<10}{count:>12,d}{share:>9.1f}%", file=output)
    print("-" * 32, file=output)
    print(f"Total blocked: {report.matched:,}", file=output)
    print(f"Unknown ({UNKNOWN}): {report.counts[UNKNOWN]:,}", file=output)
    print(f"Log records scanned: {report.scanned:,}", file=output)
    print(f"Unrelated records: {report.ignored:,}", file=output)
    print(f"Malformed records: {report.malformed:,}", file=output)
    print(f"Incomplete final records skipped: {report.incomplete_tail}", file=output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", required=True, type=Path,
                        help="One OPNsense filter log file (or latest.log)")
    parser.add_argument("--rule", required=True, action="append",
                        help="Stable PF block-rule label; may be repeated")
    parser.add_argument("--geoip-dir", type=Path, default=DEFAULT_DIRECTORY)
    args = parser.parse_args(argv)
    try:
        lookup = GeoIPLookup(args.geoip_dir)
        report = scan_log(args.log, lookup, args.rule)
    except (OSError, GeoIPDataError, ValueError) as exc:
        print(f"GeoIP report failed: {exc}", file=sys.stderr)
        return 2
    print_report(report, sys.stdout)
    if report.malformed or report.incomplete_tail:
        print("Warning: some log records could not be counted.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
