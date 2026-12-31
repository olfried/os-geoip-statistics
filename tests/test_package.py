import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from build_package import EXECUTABLES, FILES, LICENSE_PATH, NAME, VERSION, stage_package


class PackageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source"
        self.source.mkdir()
        for name in FILES:
            path = self.source / "src" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("test data")
        (self.source / "LICENSE").write_text("test license")
        self.work = self.root / "work"
        self.work.mkdir()

    def test_exact_package_allowlist(self):
        unwanted = self.source / "src" / "opnsense" / "statistics.sqlite"
        unwanted.write_text("private data")
        stage, meta, plist = stage_package(self.source, self.work, "FreeBSD:14:amd64", "freebsd:14:x86:64")
        base = stage / "usr/local"
        actual = {str(p.relative_to(base)) for p in base.rglob("*") if p.is_file()}
        self.assertEqual(actual, set(FILES) | {LICENSE_PATH})
        self.assertEqual(set(plist.read_text().splitlines()[1:]), actual)
        manifest = json.loads((meta / "+MANIFEST").read_text())
        self.assertEqual(manifest["name"], NAME)
        self.assertEqual(manifest["version"], VERSION)
        self.assertEqual(manifest["prefix"], "/usr/local")
        self.assertEqual(set(manifest["scripts"]), {"pre-deinstall"})
        self.assertEqual(manifest["flatsize"], sum(p.stat().st_size for p in base.rglob("*") if p.is_file()))
        for path in base.rglob("*"):
            expected = 0o755 if path.is_dir() or str(path.relative_to(base)) in EXECUTABLES else 0o644
            self.assertEqual(path.stat().st_mode & 0o777, expected)

    def test_missing_source_fails(self):
        (self.source / "src" / FILES[0]).unlink()
        with self.assertRaises(ValueError):
            stage_package(self.source, self.work, "FreeBSD:14:amd64", "freebsd:14:x86:64")

    def test_dashboard_uses_rc_pidfile(self):
        source = Path(__file__).resolve().parents[1] / "src"
        hook = (source / "etc/inc/plugins.inc.d/geoipstatistics.inc").read_text()
        rc = (source / "etc/rc.d/geoipstatistics").read_text()
        self.assertIn("'pidfile' => '/var/run/geoipstatistics.pid'", hook)
        self.assertNotIn("'pid' =>", hook)
        self.assertIn('pidfile="/var/run/geoipstatistics.pid"', rc)
        self.assertIn('-P ${pidfile}', rc)

    def test_symlink_rejected(self):
        path = self.source / "src" / FILES[0]
        path.unlink()
        path.symlink_to(self.source / "LICENSE")
        with self.assertRaises(ValueError):
            stage_package(self.source, self.work, "FreeBSD:14:amd64", "freebsd:14:x86:64")


if __name__ == "__main__":
    unittest.main()
