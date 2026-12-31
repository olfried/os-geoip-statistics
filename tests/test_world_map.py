import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest


class WorldMapTests(unittest.TestCase):
    def test_local_geometry(self):
        path = Path(__file__).resolve().parents[1] / "src/opnsense/www/js/geoipstatistics/world.json"
        shapes = json.loads(path.read_text())
        codes = {shape["code"] for shape in shapes}
        self.assertTrue({"DE", "GB", "US", "PL", "CN", "RU", "BR", "AU"} <= codes)
        self.assertGreaterEqual(len(codes), 170)
        for shape in shapes:
            self.assertTrue(shape["code"] is None or re.fullmatch("[A-Z]{2}", shape["code"]))
            self.assertRegex(shape["path"], r"^M[0-9.,MLZ]+Z$")

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_map_count_colors(self):
        path = Path(__file__).resolve().parents[1] / "src/opnsense/mvc/app/views/OPNsense/GeoipStatistics/index.volt"
        template = path.read_text()
        functions = template[template.index("    function mapColorScale("):template.index("    function renderMap()")]
        subprocess.run(["node", "-e", functions + """
            const assert = require('node:assert/strict');
            const bins = mapColorScale('blocked', 6286);
            assert.deepEqual(bins.map(b => b.min), [0,1,10,100,500,1000,2500,5000]);
            assert.equal(new Set(bins.map(b => b.color)).size, 8);
            for(let i=0;i<bins.length;i++) {
                assert.equal(mapShade(bins,bins[i].min),bins[i].color);
                if(i+1<bins.length) {
                    assert.equal(bins[i].max+1,bins[i+1].min);
                    assert.equal(mapShade(bins,bins[i].max),bins[i].color);
                }
            }
            const larger=mapColorScale('blocked',62860);
            assert(larger[7].min>bins[7].min);
            assert.notEqual(mapShade(bins,900),mapShade(bins,1800));
            assert.notEqual(mapShade(bins,3400),mapShade(bins,6286));
            assert.notEqual(mapShade(bins,3400),mapShade(mapColorScale('allowed',6286),3400));
        """], check=True)
