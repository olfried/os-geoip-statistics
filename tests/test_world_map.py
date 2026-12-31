import json
from pathlib import Path
import re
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
