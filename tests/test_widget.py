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

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_widget_renders_into_mounted_copy(self):
        path = SRC / "opnsense/www/js/widgets/GeoipStatistics.js"
        script = path.read_text().replace("export default class", "class", 1)
        subprocess.run(["node", "-e", script + """
            const assert = require('node:assert/strict');
            function BaseWidget() {}
            // The dashboard creates markup, serializes it, then mounts a
            // different node. These lightweight doubles model that lifecycle.
            class Element {
                constructor(tag, attrs={}) {
                    this.tag = tag;
                    this.attrs = attrs;
                    this.content = '';
                    this.children = [];
                }
                css(styles) { this.styles = {...this.styles, ...styles}; return this }
                attr(key, value) { this.attrs[key] = value; return this }
                text(value) { this.content = String(value); return this }
                append(...items) { this.children.push(...items); return this }
                empty() { this.content = ''; this.children = []; return this }
                get descendants() { return [this, ...this.children.flatMap(child=>child.descendants)]; }
                get allText() {
                    return [this.content, ...this.children.map(child=>child.allText)].join(' ');
                }
            }
            const $ = (tag, attrs) => typeof tag === 'string' ? new Element(tag, attrs) : tag;
            const mounted = new Map();
            const document = {getElementById: id => mounted.get(id) || null};
            (async () => {
                const widget = new GeoipStatistics({});
                widget.id = 'test-instance';
                widget.translations = new Proxy({}, {get: (_,key)=>key});
                widget.numbers = new Intl.NumberFormat('en-US');
                widget.percentages = new Intl.NumberFormat('en-US', {style:'percent'});
                widget.names = {of: code => code === 'DE' ? 'Deutschland' : code};
                widget.getWidgetConfig = async () => ({ranking:'blocked'});
                const detached = widget.getMarkup();
                assert.equal(detached.attrs.id, 'geoip-statistics-content-test-instance');
                const visible = new Element(detached.tag, detached.attrs);
                mounted.set(detached.attrs.id, visible);
                await widget.onMarkupRendered();
                assert.notEqual(widget.content, detached);
                assert.equal(widget.content, visible);
                widget.ajaxCall = async () => ({
                    status:'ok', rules:['block'], pass_rules:['pass'],
                    generated_at:'2026-12-31T12:30:10+01:00',
                    last_success_at:'2026-12-31T12:30:00+01:00',
                    periods:{today:{from:'2026-12-31', checkpoint_days:1, allowed:1200,
                        blocked:300, countries:[{country:'DE',allowed:1200,blocked:300}]}}
                });
                await widget.onWidgetTick();
                assert.match(visible.allText,/1,200/);
                assert.match(visible.allText,/300/);
                assert.match(visible.allText,/20%/);
                assert.match(visible.allText,/Deutschland/);
                const nodes = visible.descendants;
                const country = nodes.find(n=>n.attrs.title==='Deutschland (DE)');
                assert.equal(country.styles.whiteSpace,'nowrap');
                assert.equal(country.styles.textOverflow,'ellipsis');
                assert(nodes.some(n=>n.content==='1,200' && n.attrs.style.includes('#2066a6')));
                assert(nodes.some(n=>n.content==='300' && n.attrs.style.includes('#b91c1c')));
                assert(widget.getGridOptions().minH>=360);
                assert.equal(detached.allText.trim(),'loading');
                widget.ajaxCall = async () => ({status:'unavailable'});
                await widget.onWidgetTick();
                assert.equal(visible.allText.trim(),'unavailable');
                widget.ajaxCall = async () => { throw Error('network') };
                await widget.onWidgetTick();
                assert.equal(visible.allText.trim(),'error');
                const missing = new GeoipStatistics({});
                missing.id = 'missing';
                missing.translations = widget.translations;
                missing.getMarkup();
                await assert.rejects(missing.onMarkupRendered(), /container is missing/);
            })().catch(error => { console.error(error); process.exitCode = 1; });
        """], check=True)
