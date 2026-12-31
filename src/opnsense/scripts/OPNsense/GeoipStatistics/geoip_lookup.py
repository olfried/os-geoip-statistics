"""Read-only country lookup using OPNsense's existing GeoIP CIDR files."""

from array import array
from bisect import bisect_right
from itertools import groupby
from ipaddress import ip_address, ip_network
from pathlib import Path
import re

DEFAULT_DIRECTORY = Path("/usr/local/share/GeoIP/alias")
UNKNOWN = "ZZ"
_FILENAME = re.compile(r"([A-Z0-9]{2})-IPv([46])")


class GeoIPDataError(ValueError):
    """The GeoIP files are missing, malformed or changed during loading."""


class _IPv6Numbers:
    """Fixed-width 128-bit numbers with the sequence interface used by bisect."""

    def __init__(self):
        self.data = bytearray()

    def __len__(self):
        return len(self.data) // 16

    def append(self, value):
        self.data.extend(value.to_bytes(16, "big"))

    def __getitem__(self, index):
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        offset = index * 16
        return int.from_bytes(self.data[offset:offset + 16], "big")

    def __setitem__(self, index, value):
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        offset = index * 16
        self.data[offset:offset + 16] = value.to_bytes(16, "big")


class _IntervalIndex:
    """Disjoint, sorted ranges: two numeric arrays and two bytes per country."""

    def __init__(self, version):
        self.starts = array("I") if version == 4 else _IPv6Numbers()
        self.ends = array("I") if version == 4 else _IPv6Numbers()
        # I is unsigned int; ensure it fits a full IPv4 address.
        if version == 4 and self.starts.itemsize < 4:
            self.starts, self.ends = array("L"), array("L")
        self.countries = bytearray()

    def append(self, start, end, country):
        if start > end:
            return
        if (len(self.starts) and self.ends[-1] + 1 == start
                and self.countries[-2:] == country):
            self.ends[-1] = end
        else:
            self.starts.append(start)
            self.ends.append(end)
            self.countries.extend(country)

    def lookup(self, number):
        index = bisect_right(self.starts, number) - 1
        if index < 0 or number > self.ends[index]:
            return UNKNOWN
        return self.countries[2 * index:2 * index + 2].decode("ascii")


def _manifest(directory):
    """Fingerprint relevant files without reading their contents."""
    try:
        entries = []
        for path in directory.iterdir():
            match = _FILENAME.fullmatch(path.name)
            if match:
                stat = path.stat()
                entries.append((path.name, stat.st_dev, stat.st_ino,
                                stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
        if not entries:
            raise GeoIPDataError(f"No GeoIP alias files in {directory}")
        return tuple(sorted(entries))
    except OSError as exc:
        raise GeoIPDataError(f"Cannot access GeoIP alias directory: {exc}") from exc


def _load_family(directory, manifest, version):
    records = []
    for name, *_ in manifest:
        match = _FILENAME.fullmatch(name)
        if int(match[2]) != version:
            continue
        country = match[1].encode("ascii")
        path = directory / name
        try:
            with path.open(encoding="ascii") as source:
                for line_number, line in enumerate(source, 1):
                    cidr = line.strip()
                    if not cidr or cidr.startswith("#"):
                        continue
                    try:
                        network = ip_network(cidr, strict=True)
                        if network.version != version or "/" not in cidr:
                            raise ValueError("Expected CIDR of matching IP family")
                    except ValueError as exc:
                        raise GeoIPDataError(f"{name}:{line_number}: invalid CIDR") from exc
                    start = int(network.network_address)
                    end = start + network.num_addresses - 1
                    # At equal starts, process the enclosing CIDR first.
                    records.append((start, -end, country))
        except (OSError, UnicodeError) as exc:
            raise GeoIPDataError(f"Cannot read {name}: {exc}") from exc
    if not records:
        raise GeoIPDataError(f"No IPv{version} networks found")

    records.sort()
    result = _IntervalIndex(version)
    stack = []
    cursor = 0

    # Valid CIDRs are either disjoint or nested. Flatten them into non-overlapping
    # ranges with longest-prefix precedence; exact conflicts become unknown.
    for (start, negative_end), group in groupby(records, lambda row: row[:2]):
        end = -negative_end
        country = next(group)[2]
        if any(row[2] != country for row in group):
            country = b"ZZ"

        while stack and stack[-1][0] < start:
            previous_end, previous_country = stack.pop()
            result.append(cursor, previous_end, previous_country)
            cursor = max(cursor, previous_end + 1)
        if stack:
            result.append(cursor, start - 1, stack[-1][1])
        cursor = start
        stack.append((end, country))

    while stack:
        end, country = stack.pop()
        result.append(cursor, end, country)
        cursor = max(cursor, end + 1)
    return result


class GeoIPLookup:
    """In-memory IPv4/IPv6 lookup; no downloads or writes to the firewall.

    Both address families must contain networks. Missing addresses and exact
    prefix conflicts return ZZ (unknown). More-specific prefixes take priority.
    Invalid address syntax raises ValueError. IPv4-mapped IPv6 addresses use the
    IPv6 index; the logged address family is not silently rewritten.

    Call reload_if_changed() before processing a new batch of logs. On a load
    failure, GeoIPDataError is raised and the previous index remains usable.
    A metadata check detects changes during loading, but cannot guarantee a
    multi-file atomic snapshot if OPNsense pauses midway through an update.
    Use from one collector thread (reload calls must not run concurrently).
    """

    def __init__(self, directory=DEFAULT_DIRECTORY):
        self.directory = Path(directory)
        self._snapshot = None
        self.reload_if_changed()

    def reload_if_changed(self):
        """Return True if a new snapshot was loaded, False if unchanged."""
        manifest = _manifest(self.directory)
        if self._snapshot is not None and manifest == self._snapshot[0]:
            return False
        ipv4 = _load_family(self.directory, manifest, 4)
        ipv6 = _load_family(self.directory, manifest, 6)
        if _manifest(self.directory) != manifest:
            raise GeoIPDataError("GeoIP alias files changed during loading; retry")
        self._snapshot = (manifest, ipv4, ipv6)
        return True

    def lookup(self, address):
        ip = ip_address(address)
        return self._snapshot[1 if ip.version == 4 else 2].lookup(int(ip))

    @property
    def interval_counts(self):
        """Number of stored IPv4 and IPv6 ranges after flattening and merging."""
        return (len(self._snapshot[1].starts), len(self._snapshot[2].starts))
