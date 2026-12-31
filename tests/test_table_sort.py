from pathlib import Path
import shutil
import subprocess
import unittest


class TableSortTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_numeric_localized_and_missing_value_sort(self):
        path = Path(__file__).resolve().parents[1] / "src/opnsense/mvc/app/views/OPNsense/GeoipStatistics/index.volt"
        template = path.read_text()
        function = template[template.index("    function sortCountries("):template.index("    function renderTable()")]
        subprocess.run(["node", "-e", function + """
            const assert = require('node:assert/strict');
            const rows = [
                {country:'DE',allowed:1000,blocked:10},
                {country:'GB',allowed:0,blocked:120},
                {country:'PL',allowed:80,blocked:20},
                {country:'NO',allowed:0,blocked:0},
                {country:'US',allowed:10000,blocked:1}
            ];
            const name = code => ({DE:'Deutschland',GB:'Vereinigtes Königreich',PL:'Polen',NO:'Norwegen',US:'Vereinigte Staaten'})[code];
            const compare = new Intl.Collator('de').compare;
            const order = (key, asc, available=()=>true) => sortCountries(rows,key,asc,name,available,compare).map(row=>row.country);
            assert.deepEqual(order('total',false),['US','DE','GB','PL','NO']);
            assert.deepEqual(order('blocked',false),['GB','PL','DE','US','NO']);
            assert.deepEqual(order('allowed',true),['NO','GB','PL','DE','US']);
            assert.deepEqual(order('country',true),['DE','NO','PL','US','GB']);
            assert.deepEqual(order('country',false),['GB','US','PL','NO','DE']);
            assert.deepEqual(order('rate',false),['GB','PL','DE','US','NO']);
            assert.deepEqual(order('rate',true),['US','DE','PL','GB','NO']);
            assert.deepEqual(order('rate',false, key => key === 'blocked'),order('country',true));
            assert.deepEqual(rows.map(row=>row.country),['DE','GB','PL','NO','US']);
        """], check=True)
