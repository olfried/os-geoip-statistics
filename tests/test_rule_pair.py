from pathlib import Path
import shutil
import subprocess
import unittest


class RulePairTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "src/opnsense/mvc/app/views/OPNsense/GeoipStatistics/settings.volt"
        self.template = path.read_text()

    def test_no_manual_selector(self):
        for removed in ("geoip-advanced-rules", "geoip-pass-rules", "geoip-block-rules", "geoip-recommend", "geoip-rule-list"):
            self.assertNotIn(removed, self.template)

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_rule_pair_resolution(self):
        function = self.template[self.template.index("    function resolveRulePair("):self.template.index("    function drawPair()")]
        subprocess.run(["node", "-e", function + """
            const assert = require('node:assert/strict');
            const candidates = [
                {id:'block',action:'block'}, {id:'pass',action:'pass'},
                {id:'other-block',action:'block'}, {id:'other-pass',action:'pass'},
                {id:'both',action:'pass'}, {id:'both',action:'block'}
            ];
            const suggestion = {block:'block',pass:'pass'};
            const resolve = (blocks, passes, proposed=suggestion) =>
                resolveRulePair(candidates,proposed,blocks,passes);
            assert.deepEqual(resolve([],[]), {...suggestion,source:'detected-pair'});
            assert.deepEqual(resolve(['block'],['pass']), {...suggestion,source:'configured-pair'});
            assert.deepEqual(resolve(['block'],['pass'],null), {...suggestion,source:'configured-pair'});
            assert.deepEqual(resolve(['other-block'],['other-pass']), {block:'other-block',pass:'other-pass',source:'configured-pair'});
            assert.deepEqual(resolve(['block'],[]), {...suggestion,source:'replacement-pair'});
            assert.deepEqual(resolve(['block','other-block'],['pass']), {...suggestion,source:'replacement-pair'});
            assert.deepEqual(resolve(['obsolete'],['pass']), {...suggestion,source:'replacement-pair'});
            assert.equal(resolve([],[],null),null);
            assert.equal(resolve(['block'],[],null),null);
            assert.equal(resolve(['obsolete'],['pass'],null),null);
            assert.equal(resolve([],[],{block:'pass',pass:'block'}),null);
            assert.equal(resolve([],[],{block:'both',pass:'both'}),null);
            assert.equal(resolve(['both'],['both'],null),null);
        """], check=True)

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_settings_javascript_syntax(self):
        script = self.template.split("<script>", 1)[1].split("</script>", 1)[0]
        subprocess.run(["node", "--check"], input=script, text=True, check=True)
