import ipaddress
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                      / "src/opnsense/scripts/OPNsense/GeoipStatistics"))

from geoip_lookup import GeoIPDataError, GeoIPLookup


class GeoIPLookupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.write("DE-IPv4", "192.0.2.0/24\n")
        self.write("US-IPv4", "198.51.100.0/24\n")
        self.write("DE-IPv6", "2001:db8:1::/48\n")
        self.write("US-IPv6", "2001:db8:2::/48\n")

    def write(self, name, contents):
        (self.directory / name).write_text(contents, encoding="ascii")

    def lookup(self):
        return GeoIPLookup(self.directory)

    def test_ipv4_boundaries_and_gaps(self):
        lookup = self.lookup()
        for address, expected in {
            "192.0.1.255": "ZZ", "192.0.2.0": "DE",
            "192.0.2.255": "DE", "192.0.3.0": "ZZ",
            "198.51.100.13": "US", "203.0.113.1": "ZZ",
            "0.0.0.0": "ZZ", "255.255.255.255": "ZZ",
        }.items():
            self.assertEqual(lookup.lookup(address), expected, address)

    def test_ipv6_boundaries_and_gaps(self):
        lookup = self.lookup()
        for address, expected in {
            "2001:db8:1::": "DE", "2001:db8:1:ffff:ffff:ffff:ffff:ffff": "DE",
            "2001:db8:2::": "US", "2001:db8:3::": "ZZ",
            "::": "ZZ", "ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff": "ZZ",
            "::ffff:192.0.2.1": "ZZ",
        }.items():
            self.assertEqual(lookup.lookup(address), expected, address)

    def test_nested_prefixes_and_conflicts(self):
        self.write("FR-IPv4", "192.0.2.0/25\n192.0.2.128/26\n")
        self.write("GB-IPv4", "192.0.2.128/26\n192.0.2.255/32\n")
        self.write("PL-IPv4", "192.0.2.144/28\n")
        lookup = self.lookup()
        for address, expected in {
            "192.0.2.0": "FR", "192.0.2.127": "FR",
            "192.0.2.128": "ZZ", "192.0.2.143": "ZZ",
            "192.0.2.144": "PL", "192.0.2.159": "PL",
            "192.0.2.160": "ZZ", "192.0.2.191": "ZZ",
            "192.0.2.192": "DE", "192.0.2.254": "DE",
            "192.0.2.255": "GB",
        }.items():
            self.assertEqual(lookup.lookup(address), expected, address)

    def test_ipv6_nested_and_full_range(self):
        self.write("GB-IPv6", "::/0\n")
        self.write("FR-IPv6", "2001:db8:1::/64\n")
        lookup = self.lookup()
        self.assertEqual(lookup.lookup("::"), "GB")
        self.assertEqual(lookup.lookup("2001:db8:1::1"), "FR")
        self.assertEqual(lookup.lookup("2001:db8:1:1::1"), "DE")
        self.assertEqual(lookup.lookup("ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff"), "GB")

    def test_duplicate_and_adjacent_ranges_merge(self):
        self.write("DE-IPv4", "# comment\n\n192.0.2.0/25\n192.0.2.0/25\n192.0.2.128/25\n")
        self.write("DE-IPv6", "2001:db8:1::/49\n2001:db8:1:8000::/49\n")
        lookup = self.lookup()
        self.assertEqual(lookup.interval_counts, (2, 2))
        self.assertEqual(lookup.lookup("192.0.2.255"), "DE")

    def test_reserved_alias_and_unrelated_files(self):
        self.write("A1-IPv4", "203.0.113.0/24\n")
        self.write("alias.stats", "not a CIDR")
        self.assertEqual(self.lookup().lookup("203.0.113.9"), "A1")

    def test_reload_detects_replaced_files_and_removal(self):
        lookup = self.lookup()
        self.assertFalse(lookup.reload_if_changed())
        self.write("DE-IPv4", "203.0.113.0/24\n")
        self.assertTrue(lookup.reload_if_changed())
        self.assertEqual(lookup.lookup("192.0.2.1"), "ZZ")
        self.assertEqual(lookup.lookup("203.0.113.1"), "DE")
        (self.directory / "DE-IPv4").unlink()
        self.assertTrue(lookup.reload_if_changed())
        self.assertEqual(lookup.lookup("203.0.113.1"), "ZZ")

    def test_failed_reload_preserves_snapshot(self):
        lookup = self.lookup()
        self.write("DE-IPv4", "invalid\n")
        with self.assertRaises(GeoIPDataError):
            lookup.reload_if_changed()
        self.assertEqual(lookup.lookup("192.0.2.1"), "DE")
        self.write("DE-IPv4", "203.0.113.0/24\n")
        self.assertTrue(lookup.reload_if_changed())

    def test_update_during_load_is_rejected(self):
        lookup = self.lookup()
        self.write("DE-IPv4", "203.0.113.0/24\n")
        original = __import__("geoip_lookup")._load_family

        def load_then_change(directory, manifest, version):
            result = original(directory, manifest, version)
            if version == 6:
                self.write("DE-IPv4", "192.0.2.128/25\n")
            return result

        with patch("geoip_lookup._load_family", side_effect=load_then_change):
            with self.assertRaises(GeoIPDataError):
                lookup.reload_if_changed()
        self.assertEqual(lookup.lookup("192.0.2.1"), "DE")

    def test_invalid_inputs(self):
        lookup = self.lookup()
        with self.assertRaises(ValueError):
            lookup.lookup("not-an-ip")
        for value in ("192.0.2.1", "192.0.2.1/24", "2001:db8::/32"):
            self.write("DE-IPv4", value + "\n")
            with self.assertRaises(GeoIPDataError):
                self.lookup()

    def test_missing_family(self):
        (self.directory / "DE-IPv6").unlink()
        (self.directory / "US-IPv6").unlink()
        with self.assertRaises(GeoIPDataError):
            self.lookup()

    def test_randomized_longest_prefix_oracle(self):
        rng = random.Random(37)
        for version, base in ((4, "192.0.2.0/24"), (6, "2001:db8::/120")):
            prefix = ipaddress.ip_network(base)
            records = []
            for country in ("DE", "US", "FR"):
                networks = []
                for _ in range(50):
                    address = prefix.network_address + rng.randrange(256)
                    length = rng.randrange(prefix.prefixlen, prefix.max_prefixlen + 1)
                    network = ipaddress.ip_network(f"{address}/{length}", strict=False)
                    networks.append(network)
                    records.append((network, country))
                self.write(f"{country}-IPv{version}",
                           "\n".join(map(str, networks)) + "\n")
            lookup = self.lookup()
            for address in prefix:
                matches = [(net.prefixlen, country)
                           for net, country in records if address in net]
                if matches:
                    best = max(length for length, _ in matches)
                    codes = {code for length, code in matches if length == best}
                    expected = next(iter(codes)) if len(codes) == 1 else "ZZ"
                else:
                    expected = "ZZ"
                self.assertEqual(lookup.lookup(address), expected, str(address))


if __name__ == "__main__":
    unittest.main()
