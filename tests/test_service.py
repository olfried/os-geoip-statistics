from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from service import read_settings, discover_rules, suggest_geoip_pair, Settings, main, apply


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

    def test_suggest_geoip_pair_from_loaded_policy(self):
        cfg = ET.fromstring("""<opnsense><OPNsense><Firewall><Alias><aliases>
            <alias><name>REGIONS</name><type>geoip</type><enabled>1</enabled></alias>
            <alias><name>OTHER_NETS</name><type>network</type><enabled>1</enabled></alias>
            </aliases></Alias></Firewall></OPNsense></opnsense>""")
        allow = f'pass in log quick on bridge0 inet from <REGIONS> to <DST> flags S/SA keep state label "{self.uuid}"'
        block = f'block drop in log quick on bridge0 inet from any to <DST> label "{self.hash_label}"'
        system = 'block drop in log inet all label "' + 'b'*32 + '"'
        self.assertEqual(suggest_geoip_pair('\n'.join([system, allow, block]), cfg),
                         {"pass": self.uuid, "block": self.hash_label, "alias": "REGIONS"})
        self.assertIsNone(suggest_geoip_pair(block + '\n' + allow, cfg))
        self.assertIsNone(suggest_geoip_pair(allow.replace('REGIONS', 'OTHER_NETS') + '\n' + block, cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + block.replace('bridge0', 'bridge1'), cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + block.replace('<DST>', '<OTHER>'), cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + block.replace('inet ', 'inet6 '), cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + block.replace('from any', 'from ! <OTHER_NETS>'), cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + block.replace('in log quick', 'out log quick'), cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + block.replace('in log quick', 'in quick'), cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + block + '\n' + block.replace(self.hash_label, 'c'*32), cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + allow.replace('bridge0', 'bridge1') + '\n' + block, cfg))
        self.assertEqual(suggest_geoip_pair(allow + '\n' + block.replace('from any', 'from ! <REGIONS>'), cfg)["block"], self.hash_label)

    def test_suggest_pair_respects_protocol_and_port(self):
        cfg = ET.fromstring('<opnsense><OPNsense><Firewall><Alias><aliases><alias><name>REGIONS</name><type>geoip</type></alias></aliases></Alias></Firewall></OPNsense></opnsense>')
        allow = f'pass in log quick on bridge0 inet proto tcp from <REGIONS> to <DST> port = https flags S/SA keep state label "{self.uuid}"'
        block = f'block drop in log quick on bridge0 inet proto tcp from any to <DST> port = https label "{self.hash_label}"'
        self.assertIsNotNone(suggest_geoip_pair(allow + '\n' + block, cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + block.replace('https', 'ssh'), cfg))
        self.assertIsNone(suggest_geoip_pair(allow + '\n' + block.replace('proto tcp', 'proto udp'), cfg))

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
