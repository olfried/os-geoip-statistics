# os-geoip-statistics

Native GeoIP traffic statistics for OPNsense.

**Status: initial backend implementation; not yet installable.**

## First release

- Reporting → GeoIP Statistics
- Select logged GeoIP block rules by stable rule identifier.
- Aggregate logged blocked packets by source country and time period.
- Persist statistics across restarts using SQLite.
- Native OPNsense MVC/API frontend and configd integration.

## Architecture

PF filter logs → collector → GeoIP country lookup → SQLite aggregates → reporting API → native UI.

The collector must not modify firewall rules. Counts represent logged packets, not necessarily all blocked packets or distinct connections. Handle rotation, duplicate records, missing data and unknown countries explicitly. Avoid storing raw IP addresses unless required.

## GeoIP lookup

The first backend component reads the existing OPNsense country CIDR files from
`/usr/local/share/GeoIP/alias/`. It uses only Python's standard library and does
not download GeoIP data or change firewall settings. IPv4 and IPv6 use separate
compact interval indexes and binary search. More-specific CIDRs take priority;
conflicting identical prefixes and unmatched addresses return `ZZ` (unknown).

The collector should call `reload_if_changed()` before processing each batch.
A failed reload leaves the last valid in-memory snapshot intact and raises an
error. File metadata checks detect changes during loading; they do not prove
that all country files belong to a single atomic OPNsense database update.
The caller must handle load failures and avoid silently reporting stale data.

Run the automated tests from the repository root:

```sh
python3 -m unittest discover -s tests -v
```

The tests use synthetic networks, not production firewall data. A real-device
compatibility and performance check is still required.

## Roadmap

1. Verify OPNsense 26.7 log format, rule identifiers and existing GeoIP data access.
2. Implement and test GeoIP lookup (initial implementation done); verify on OPNsense.
3. Implement and test collector with anonymized fixtures.
4. Implement persistent storage and retention.
5. Implement native reporting frontend.
6. Package and test on an isolated OPNsense installation.

Follow the [OPNsense plugin conventions](https://github.com/opnsense/plugins). See LICENSE for licensing terms.
