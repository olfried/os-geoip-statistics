"""Generate compact offline SVG path data from Natural Earth 1:110m GeoJSON.

Source: ne_110m_admin_0_countries.geojson (public domain).
No network access or third-party dependencies. Run with the source file path.
"""
import argparse
import json
import math
from pathlib import Path
import re


def point(coords):
    x, y = coords[:2]
    def compact(n):
        return f"{math.floor(n * 10 + 0.5) / 10:.1f}".removesuffix(".0")
    return compact((x + 180) * 1000 / 360) + "," + compact((90 - y) * 500 / 180)


def convert(features):
    result = []
    for feature in features:
        code = feature["properties"]["ISO_A2_EH"]
        geometry = feature["geometry"]
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        result.append({
            "code": code if re.fullmatch("[A-Z]{2}", code) else None,
            "path": "".join("M" + "L".join(map(point, ring)) + "Z" for polygon in polygons for ring in polygon),
        })
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(convert(json.loads(args.source.read_text())["features"]), separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
