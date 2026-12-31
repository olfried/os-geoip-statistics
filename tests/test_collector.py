from io import StringIO
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                      / "src/opnsense/scripts/OPNsense/GeoipStatistics"))

from collector import FilterLogError, parse_block, print_report, scan_log
from geoip_lookup import GeoIPLookup

RULE = "00000000-0000-4000-8000-000000000001"
OTHER = "00000000-0000-4000-8000-000000000002"


def record(*, rule=RULE, number=64, action="block", direction="in",
           version=4, source=None, structured='[meta sequenceId="1"]',
           timestamp="2026-01-15T12:19:44+01:00"):
    prefix = f"<134>1 {timestamp} example.invalid filterlog 123 - {structured} "
    fields = f"{number},,,{rule},bridge0,match,{action},{direction},{version},"
    if version == 4:
        ip = f"0x0,,50,123,0,none,6,tcp,60,{source or '192.0.2.1'},198.51.100.1"
    else:
        ip = f"0x00,0x00000,64,tcp,6,60,{source or '2001:db8:1::1'},2001:db8:2::1"
    return prefix + fields + ip + ",44002,587,0,S,123,,29200,,mss\n"


class FilterLogTests(unittest.TestCase):
    def test_selected_ipv4(self):
        result = parse_block(record(), {RULE})
        self.assertEqual(result.source, "192.0.2.1")
        self.assertEqual(result.rule, RULE)
        self.assertEqual(result.timestamp.isoformat(), "2026-01-15T12:19:44+01:00")

    def test_ipv6_source(self):
        self.assertEqual(parse_block(record(version=6), {RULE}).source, "2001:db8:1::1")

    def test_stable_label_not_number(self):
        self.assertIsNotNone(parse_block(record(number=999), {RULE}))
        self.assertIsNone(parse_block(record(rule=OTHER, number=64), {RULE}))

    def test_only_selected_inbound_blocks(self):
        for line in (record(action="pass"), record(direction="out"), record(rule=OTHER)):
            self.assertIsNone(parse_block(line, {RULE}))

    def test_rfc5424_structured_data(self):
        for structured in ("-", '[meta sequenceId="1"][extra x="a\\]b"]'):
            self.assertIsNotNone(parse_block(record(structured=structured), {RULE}))

    def test_invalid_records(self):
        for line in ("junk", record(source="invalid"), record(source="2001:db8::1"),
                     record(timestamp="2026-01-15T12:00:00"), record().split(",192.0.2")[0]):
            with self.subTest(line=line):
                with self.assertRaises(FilterLogError):
                    parse_block(line, {RULE})


class CollectorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        aliases = self.root / "alias"
        aliases.mkdir()
        (aliases / "DE-IPv4").write_text("192.0.2.0/24\n")
        (aliases / "US-IPv6").write_text("2001:db8:1::/48\n")
        self.lookup = GeoIPLookup(aliases)
        self.path = self.root / "filter.log"

    def test_snapshot_counts_and_no_raw_ips(self):
        self.path.write_text(
            record() + record() + record(version=6)
            + record(source="203.0.113.1") + record(rule=OTHER)
            + record(direction="out") + record(action="pass")
            + "broken\n" + record().rstrip("\n")
        )
        report = scan_log(self.path, self.lookup, [RULE])
        self.assertEqual(report.counts, {"DE": 2, "US": 1, "ZZ": 1})
        self.assertEqual(report.scanned, 8)
        self.assertEqual(report.matched, 4)
        self.assertEqual(report.ignored, 3)
        self.assertEqual(report.malformed, 1)
        self.assertEqual(report.incomplete_tail, 1)
        output = StringIO()
        print_report(report, output)
        self.assertIn("Total blocked: 4", output.getvalue())
        self.assertNotIn("192.0.2.1", output.getvalue())

    def test_empty_log(self):
        self.path.touch()
        report = scan_log(self.path, self.lookup, [RULE])
        self.assertEqual(report.matched, 0)
        self.assertEqual(report.scanned, 0)
        print_report(report, StringIO())

    def test_selection_required(self):
        self.path.touch()
        for labels in ([], [""], ["0"]):
            with self.assertRaises(ValueError):
                scan_log(self.path, self.lookup, labels)

    def test_multiple_rules(self):
        self.path.write_text(record() + record(rule=OTHER))
        self.assertEqual(scan_log(self.path, self.lookup, [RULE, OTHER]).matched, 2)


if __name__ == "__main__":
    unittest.main()
