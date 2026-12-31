from pathlib import Path
import shutil
import subprocess
import unittest


class TrendTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_live_bucket_not_plotted(self):
        path = Path(__file__).resolve().parents[1] / "src/opnsense/mvc/app/views/OPNsense/GeoipStatistics/index.volt"
        template = path.read_text()
        functions = template[template.index("    function splitTrend("):template.index("    function countryName(")]
        subprocess.run(["node", "-e", functions + """
            const assert = require('node:assert/strict');
            const data = [
                {label:'14:00', allowed:4000, blocked:2000, in_progress:false},
                {label:'15:00', allowed:4200, blocked:1900, in_progress:false},
                {label:'16:00', allowed:1750, blocked:700, in_progress:true},
                {label:'17:00', allowed:null, blocked:null, in_progress:false}
            ];
            const {current,completed} = splitTrend(data);
            assert.equal(current.allowed,1750);
            assert.equal(current.blocked,700);
            assert.equal(completed[2].allowed,null);
            assert.equal(completed[2].blocked,null);
            assert.equal(data[2].blocked,700);
            assert.equal(splitTrend(data.slice(0,2)).current,null);
            const graph = {children:[],replaceChildren(){this.children=[]},append(n){this.children.push(n)}};
            const document = {getElementById:()=>graph};
            const values={}, visible={};
            const $ = id => ({text:value => {values[id]=value}});
            const show = (id,state) => {visible[id]=state};
            const label = n=>n;
            const available = ()=>true;
            const numbers = new Intl.NumberFormat('en-US');
            const valueFor = (action,n)=>numbers.format(n);
            const svg = (tag,attrs,text)=>({tag,attrs,text,children:[],append(n){this.children.push(n)}});
            renderTrend({series:data});
            const paths = graph.children.filter(n=>n.tag==='path');
            assert.equal(paths.length,2);
            assert.deepEqual(paths.map(p=>p.attrs.stroke),[
                'var(--geoip-allowed-color)','var(--geoip-blocked-color)'
            ]);
            // One line segment per traffic type: the two completed hours only.
            assert(paths.every(n=>(n.attrs.d.match(/L/g)||[]).length===1));
            assert.equal(graph.children.filter(n=>n.tag==='circle').length,4);
            assert.equal(graph.children.filter(n=>n.tag==='rect').length,1);
            assert.equal(values['#geoip-current-allowed'],'1,750');
            assert.equal(values['#geoip-current-blocked'],'700');
            assert.equal(visible['#geoip-current-bucket'],true);
            renderTrend({series:data.slice(0,2)});
            assert.equal(visible['#geoip-current-bucket'],false);
            assert.equal(graph.children.filter(n=>n.tag==='rect').length,0);
            // The very first unfinished hour is not represented as a zero
            // or as a completed data point.
            renderTrend({series:[{label:'00:00',allowed:null,blocked:null,in_progress:true}]});
            assert.equal(values['#geoip-current-allowed'],'–');
            assert.equal(graph.children.filter(n=>n.tag==='circle').length,0);
        """], check=True)

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_report_javascript_syntax(self):
        path = Path(__file__).resolve().parents[1] / "src/opnsense/mvc/app/views/OPNsense/GeoipStatistics/index.volt"
        script = path.read_text().split("<script>", 1)[1].split("</script>", 1)[0]
        subprocess.run(["node", "--check"], input=script, text=True, check=True)
