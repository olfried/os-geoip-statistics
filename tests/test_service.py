from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from service import read_settings, discover_rules, Settings, main, apply


class ServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name) / "config.xml"
        self.uuid = "12345678-1234-1234-1234-123456789abc"
        self.hash_label = "a" * 32

    def write(self, enabled="1", rules=None, interval="10"):
        rules = self.uuid if rules is None else rules
        self.config.write_text(f"""<opnsense><OPNsense><geoipstatistics><general>
        <enabled>{enabled}</enabled><rules>{rules}</rules><interval>{interval}</interval>
        </general></geoipstatistics></OPNsense></opnsense>""")

    def test_unconfigured_defaults_disabled(self):
        self.config.write_text("<opnsense/>")
        self.assertEqual(read_settings(self.config), Settings(False, (), 10))

    def test_valid_config(self):
        self.write(rules=f"{self.uuid},{self.hash_label}", interval="30")
        self.assertEqual(read_settings(self.config), Settings(True, (self.uuid, self.hash_label), 30))

    def test_invalid_config(self):
        for kwargs in ({"enabled": "yes"}, {"interval": "0"}, {"interval": "301"},
                       {"rules": ""}, {"rules": "x; touch /tmp/x"}):
            self.write(**kwargs)
            with self.assertRaises(ValueError):
                read_settings(self.config)

    def test_disabled_with_no_rules(self):
        self.write(enabled="0", rules="")
        self.assertEqual(read_settings(self.config), Settings(False, (), 10))

    def test_rule_discovery_only_logged_inbound_pass_or_block(self):
        rule_text = f"""
block drop in log quick on bridge0 inet from any to any label "{self.uuid}"
block drop in log quick on bridge1 inet from any to any label "{self.uuid}"
pass in log quick on bridge0 inet all label "{self.hash_label}"
block drop out log quick on bridge0 inet all label "{self.hash_label}"
block drop in quick on bridge0 inet all label "{self.hash_label}"
block drop in log quick on bridge0 inet all label "invalid"
block drop in log quick on bridge0 inet all label "{self.hash_label}"
"""
        config = ET.fromstring(f'<opnsense><filter><rule uuid="{self.uuid}"><descr>GeoIP</descr></rule></filter></opnsense>')
        result = discover_rules(rule_text, config)
        self.assertEqual({r["id"] for r in result}, {self.hash_label, self.uuid})
        self.assertEqual(next(r for r in result if r["id"] == self.uuid)["description"], "GeoIP")
        self.assertEqual({(r["id"], r["action"]) for r in result}, {(self.hash_label, "block"), (self.hash_label, "pass"), (self.uuid, "block")})
        self.assertNotIn(self.uuid, next(r for r in result if r["id"] == self.uuid)["summary"])

    def test_new_firewall_description_and_system_names(self):
        cfg = ET.fromstring(f"""<opnsense><OPNsense><Firewall><Filter><rules>
            <rule uuid="{self.uuid}"><description>Block other countries</description></rule>
            </rules><snatrules><rule uuid="{self.uuid}"><description>Not a filter rule</description></rule></snatrules>
            </Filter></Firewall></OPNsense></opnsense>""")
        loaded = f'block drop in log quick on bridge0 inet from any to <TEST_ALIAS> label "{self.uuid}"\nblock drop in log inet all label "{self.hash_label}"'
        result = discover_rules(loaded, cfg)
        chosen = next(r for r in result if r["id"] == self.uuid)
        self.assertEqual(chosen["description"], "Block other countries")
        self.assertIn("<TEST_ALIAS>", chosen["summary"])
        self.assertEqual(next(r for r in result if r["id"] == self.hash_label)["kind"], "all-ipv4")

    def test_pass_only_and_retention_settings(self):
        self.write(rules="")
        original = self.config.read_text()
        self.config.write_text(original.replace("</general>", f"<pass_rules>{self.uuid}</pass_rules><retention>90</retention></general>"))
        self.assertEqual(read_settings(self.config), Settings(True, (), 10, (self.uuid,), 90))
        self.config.write_text(self.config.read_text().replace("<retention>90</retention>", "<retention>1</retention>"))
        with self.assertRaises(ValueError):
            read_settings(self.config)

    @patch("service.read_settings", return_value=Settings(False, (), 10))
    @patch("service.storage.main")
    def test_disabled_does_not_run_collector(self, collector, _):
        self.assertEqual(main(["run"]), 0)
        collector.assert_not_called()

    def test_apply_stops_disabled_collector(self):
        from types import SimpleNamespace
        with (patch("service.LOCK", self.config),
              patch("service.read_settings", return_value=Settings(False, (), 10)),
              patch("service.running", side_effect=[True, False]),
              patch("service.rc", return_value=SimpleNamespace(returncode=0)) as rc):
            self.assertEqual(apply()["running"], False)
            rc.assert_called_once_with("onestop")

    def test_apply_enabled_starts_service(self):
        from types import SimpleNamespace
        with (patch("service.LOCK", self.config),
              patch("service.read_settings", return_value=Settings(True, (self.uuid,), 10)),
              patch("service.running", side_effect=[False, True, True]),
              patch("service.time.sleep"),
              patch("service.rc", return_value=SimpleNamespace(returncode=0)) as rc):
            self.assertEqual(apply()["running"], True)
            rc.assert_called_once_with("onestart")


if __name__ == "__main__":
    unittest.main()
