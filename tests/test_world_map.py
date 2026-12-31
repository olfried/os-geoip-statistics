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
            assert.deepEqual(bins.map(b => b.color), [
                '#dedede','#fff2b0','#ffd54f','#ffab40','#f57c00','#ef4444','#b91c1c','#7f1d1d'
            ]);
            const allowedBins = mapColorScale('allowed',6286);
            assert.deepEqual(allowedBins.map(b => b.color), [
                '#dedede','#e1efff','#b8d7f6','#86b7e7','#5895ce','#2b73b5','#1a518b','#102f58'
            ]);
            // Positive count bands must become progressively darker. Zero
            // is neutral gray in both metrics, rather than a safety signal.
            const luminance = hex => {
                const [r,g,b] = hex.slice(1).match(/../g).map(v => {
                    const x = parseInt(v,16)/255;
                    return x <= 0.04045 ? x/12.92 : ((x+0.055)/1.055)**2.4;
                });
                return 0.2126*r+0.7152*g+0.0722*b;
            };
            for (const scale of [bins,allowedBins]) {
                assert.equal(new Set(scale.map(b => b.color)).size,8);
                for (let i=2;i<scale.length;i++) {
                    assert(luminance(scale[i].color)<luminance(scale[i-1].color));
                }
            }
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
