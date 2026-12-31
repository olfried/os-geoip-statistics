from pathlib import Path
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ET


SRC = Path(__file__).resolve().parents[1] / "src"


class DashboardWidgetTests(unittest.TestCase):
    def test_metadata_endpoint_has_read_only_acl(self):
        metadata = ET.parse(SRC / "opnsense/www/js/widgets/Metadata/GeoipStatistics.xml").getroot()
        self.assertEqual(metadata.tag, "metadata")
        widget = metadata.find("geoipstatistics")
        self.assertEqual(widget.findtext("filename"), "GeoipStatistics.js")
        endpoint = widget.findtext("endpoints/endpoint")
        self.assertEqual(endpoint, "/api/geoipstatistics/report/widget")
        acl = ET.parse(SRC / "opnsense/mvc/app/models/OPNsense/GeoipStatistics/ACL/ACL.xml")
        read = acl.findall("./page-reporting-geoipstatistics/patterns/pattern")
        self.assertIn(endpoint.lstrip("/"), {node.text for node in read})
        self.assertEqual(widget.findtext("link"), "/ui/geoipstatistics")

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_ranking_and_javascript_syntax(self):
        path = SRC / "opnsense/www/js/widgets/GeoipStatistics.js"
        script = path.read_text().replace("export default class", "class", 1)
        subprocess.run(["node", "-e", "class BaseWidget {}\n" + script + """
            const assert = require('node:assert/strict');
            const rows = [
                {country:'DE',allowed:1000,blocked:0},
                {country:'CN',allowed:0,blocked:100},
                {country:'GB',allowed:12,blocked:200},
                {country:'PL',allowed:80,blocked:25},
                {country:'RU',allowed:0,blocked:250},
                {country:'US',allowed:2500,blocked:1},
                {country:'NO',allowed:0,blocked:0},
                {country:'ZZ',allowed:0,blocked:2}
            ];
            const top = rank => GeoipStatistics.topCountries(rows,rank).map(row=>row.country);
            assert.deepEqual(top('blocked'), ['RU','GB','CN','PL','ZZ']);
            assert.deepEqual(top('allowed'), ['US','DE','PL','GB']);
            assert.deepEqual(top('total'), ['US','DE','RU','GB','PL']);
            assert.deepEqual(rows.map(row=>row.country), ['DE','CN','GB','PL','RU','US','NO','ZZ']);
            assert.deepEqual(GeoipStatistics.topCountries([], 'blocked'), []);
        """], check=True)
