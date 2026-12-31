from pathlib import Path
import shutil
import subprocess
import unittest


class TrendTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_completed_intervals_only_and_missing_data(self):
        path = Path(__file__).resolve().parents[1] / "src/opnsense/mvc/app/views/OPNsense/GeoipStatistics/index.volt"
        template = path.read_text()
        functions = template[template.index("    function completedTrend("):template.index("    function countryName(")]
        subprocess.run(["node", "-e", functions + """
            const assert = require('node:assert/strict');
            const data = [
                {label:'14:00', allowed:4000, blocked:2000, in_progress:false},
                {label:'15:00', allowed:4200, blocked:1900, in_progress:false},
                {label:'16:00', allowed:1750, blocked:700, in_progress:true},
                {label:'17:00', allowed:null, blocked:null, in_progress:false}
            ];
            assert.deepEqual(completedTrend(data),data.slice(0,2));
            assert.deepEqual(completedTrend(data.slice(0,2)),data.slice(0,2));
            assert.equal(data[2].blocked,700); // source totals unchanged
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
            assert.equal(graph.children.filter(n=>n.tag==='rect').length,0);
            assert.equal(values['#geoip-trend-period'],'completed-hours');
            const axis = () => graph.children.filter(n=>n.tag==='text' && n.attrs['text-anchor']==='middle').map(n=>n.text);
            assert.deepEqual(axis(),['14:00','15:00']);
            assert.equal(Math.max(...graph.children.filter(n=>n.tag==='circle').map(n=>n.attrs.cx)),878);
            assert.equal(visible['#geoip-trend'],true);

            // Missing historical data remains a break between real values,
            // not a zero or an interpolated line.
            const gap = [
                {label:'2026-01-01',allowed:10,blocked:5,in_progress:false},
                {label:'2026-01-02',allowed:null,blocked:null,in_progress:false},
                {label:'2026-01-03',allowed:0,blocked:7,in_progress:false},
                {label:'2026-01-04',allowed:50,blocked:30,in_progress:true}
            ];
            renderTrend({series:gap});
            assert.equal(values['#geoip-trend-period'],'completed-days');
            assert.deepEqual(axis(),['01-01','01-02','01-03']);
            assert.equal(graph.children.filter(n=>n.tag==='circle').length,4);
            assert(graph.children.filter(n=>n.tag==='path').every(n =>
                (n.attrs.d.match(/M/g)||[]).length===2 && !n.attrs.d.includes('L')));
            assert(graph.children.some(n=>n.tag==='circle'&&n.attrs.cy===216)); // actual zero

            // Neither midnight nor a full day with no logged history
            // produces a misleading zero line or an empty chart grid.
            renderTrend({series:[{label:'00:00',allowed:null,blocked:null,in_progress:true}]});
            assert.equal(values['#geoip-trend-period'],'no-completed-intervals');
            assert.equal(visible['#geoip-trend'],false);
            assert.equal(graph.children.length,0);
            renderTrend({series:[{label:'00:00',allowed:null,blocked:null,in_progress:false}],hourly_partial:true});
            assert.equal(values['#geoip-trend-period'],'no-trend-data');
            assert.equal(visible['#geoip-hourly-partial'],true);
            assert.equal(graph.children.length,0);

            // One completed interval is still a valid point.
            renderTrend({series:[{label:'00:00',allowed:1,blocked:0,in_progress:false}]});
            assert.deepEqual(axis(),['00:00']);
            assert.equal(graph.children.filter(n=>n.tag==='circle').length,2);
            assert(graph.children.filter(n=>n.tag==='circle').every(n=>Number.isFinite(n.attrs.cx)));
            assert.equal(visible['#geoip-trend'],true);
            assert.equal(visible['#geoip-hourly-partial'],false);
        """], check=True)

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_report_javascript_syntax(self):
        path = Path(__file__).resolve().parents[1] / "src/opnsense/mvc/app/views/OPNsense/GeoipStatistics/index.volt"
        script = path.read_text().split("<script>", 1)[1].split("</script>", 1)[0]
        subprocess.run(["node", "--check"], input=script, text=True, check=True)
