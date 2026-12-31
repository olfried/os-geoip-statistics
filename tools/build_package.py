"""Build the local OPNsense preview package on a FreeBSD/OPNsense host.

No installation, network requests, service restarts or system config changes.
Only explicitly listed files are staged. Run from an extracted source checkout.
"""

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

NAME = "os-geoip-statistics"
VERSION = "0.4.1"
PREFIX = "/usr/local"

SCRIPTS = "opnsense/scripts/OPNsense/GeoipStatistics/"
MVC = "opnsense/mvc/app/"
FILES = (
    SCRIPTS + "geoip_lookup.py",
    SCRIPTS + "collector.py",
    SCRIPTS + "storage.py",
    SCRIPTS + "report_api.py",
    SCRIPTS + "service.py",
    SCRIPTS + "check_geoipstatistics.py",
    MVC + "controllers/OPNsense/GeoipStatistics/IndexController.php",
    MVC + "controllers/OPNsense/GeoipStatistics/Api/ReportController.php",
    MVC + "controllers/OPNsense/GeoipStatistics/SettingsController.php",
    MVC + "controllers/OPNsense/GeoipStatistics/Api/SettingsController.php",
    MVC + "controllers/OPNsense/GeoipStatistics/Api/ServiceController.php",
    MVC + "models/OPNsense/GeoipStatistics/GeoipStatistics.php",
    MVC + "models/OPNsense/GeoipStatistics/GeoipStatistics.xml",
    MVC + "models/OPNsense/GeoipStatistics/Menu/Menu.xml",
    MVC + "models/OPNsense/GeoipStatistics/ACL/ACL.xml",
    MVC + "views/OPNsense/GeoipStatistics/index.volt",
    MVC + "views/OPNsense/GeoipStatistics/settings.volt",
    "opnsense/service/conf/actions.d/actions_geoipstatistics.conf",
    "etc/inc/plugins.inc.d/geoipstatistics.inc",
    "opnsense/www/js/geoipstatistics/world.json",
    "opnsense/www/js/widgets/GeoipStatistics.js",
    "opnsense/www/js/widgets/Metadata/GeoipStatistics.xml",
    "etc/rc.d/geoipstatistics",
    "etc/rc.syshook.d/start/50-geoipstatistics",
    "etc/rc.syshook.d/stop/50-geoipstatistics",
)
EXECUTABLES = frozenset(name for name in FILES if name.startswith("etc/rc."))
STOP_SCRIPT = """#!/bin/sh
if /usr/local/etc/rc.d/geoipstatistics onestatus >/dev/null 2>&1; then
    /usr/local/etc/rc.d/geoipstatistics onestop || exit 1
fi
"""

LICENSE_PATH = "share/doc/os-geoip-statistics/LICENSE"


def stage_package(root, work, abi, altabi):
    """Prepare a staged root, +MANIFEST, and explicit pkg-plist."""
    root = Path(root)
    work = Path(work)
    stage = work / "stage"
    metadata = work / "metadata"
    stage.mkdir()
    metadata.mkdir()
    base = stage / PREFIX.lstrip("/")
    base.mkdir(parents=True)
    file_pairs = [(root / "src" / name, name) for name in FILES]
    file_pairs.append((root / "LICENSE", LICENSE_PATH))
    total_size = 0
    for source, name in file_pairs:
        if not source.is_file() or source.is_symlink():
            raise ValueError(f"Missing regular package source: {source}")
        dest = base / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        dest.chmod(0o755 if name in EXECUTABLES else 0o644)
        total_size += dest.stat().st_size
    for directory, _, _ in os.walk(stage):
        Path(directory).chmod(0o755)
    manifest = {
        "name": NAME,
        "version": VERSION,
        "origin": "net/geoip-statistics",
        "comment": "GeoIP traffic statistics for OPNsense (preview)",
        "desc": "GeoIP logged pass/block reporting, offline map, dashboard widget, time series, retention and collector health for OPNsense.",
        "maintainer": "local@localhost",
        "www": "https://github.com/olfried/os-geoip-statistics",
        "prefix": PREFIX,
        "abi": abi,
        "arch": altabi,
        "flatsize": total_size,
        "categories": ["net"],
        "licenses": ["BSD2CLAUSE"],
        "licenselogic": "single",
        # Stop only our daemon before package removal. Stop it explicitly
        # before upgrades: pkg create does not accept a pre-upgrade hook.
        "scripts": {"pre-deinstall": STOP_SCRIPT},
    }
    (metadata / "+MANIFEST").write_text(json.dumps(manifest, indent=2) + "\n")
    plist = work / "pkg-plist"
    plist.write_text("@cwd /usr/local\n" + "\n".join(name for _, name in file_pairs) + "\n")
    return stage, metadata, plist


def php_lint(stage):
    """Lint only our package's PHP files using the target's PHP runtime."""
    php = shutil.which("php")
    if php is None:
        raise RuntimeError("PHP CLI not available; build on OPNsense")
    for path in stage.rglob("*"):
        if path.is_file() and path.suffix in (".php", ".inc"):
            subprocess.run([php, "-l", str(path)], check=True)


def build(root, output):
    if platform.system() != "FreeBSD":
        raise RuntimeError("Run actual pkg create on a FreeBSD/OPNsense host")
    pkg = shutil.which("pkg")
    if pkg is None:
        raise RuntimeError("FreeBSD pkg not available")
    abi = subprocess.check_output([pkg, "config", "ABI"], text=True).strip()
    altabi = subprocess.check_output([pkg, "config", "ALTABI"], text=True).strip()
    if not abi or not altabi:
        raise RuntimeError("Unable to determine target package ABI")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="geoip-pkg-") as directory:
        work = Path(directory)
        stage, metadata, plist = stage_package(root, work, abi, altabi)
        php_lint(stage)
        built = work / "built"
        built.mkdir()
        # This is native pkg-create metadata/plist mode, not a tarball renamed
        # to .pkg. The package manager calculates the file checksums.
        subprocess.run([pkg, "create", "-m", str(metadata), "-p", str(plist),
                        "-r", str(stage), "-o", str(built)], check=True)
        packages = [p for p in built.iterdir() if p.is_file() and p.suffix in (".pkg", ".txz")]
        if len(packages) != 1:
            raise RuntimeError(f"Expected one built package; found {len(packages)}")
        package = packages[0]
        dest = output / package.name
        # Do not silently overwrite an earlier local build.
        with package.open("rb") as source, dest.open("xb") as target:
            shutil.copyfileobj(source, target)
        print(f"Package created: {dest}", flush=True)
        subprocess.run([pkg, "info", "-F", str(dest)], check=True)
        return dest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    try:
        build(Path(__file__).resolve().parents[1], args.output)
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Package build failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
