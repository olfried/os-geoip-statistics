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

The tests use synthetic networks, not production firewall data. The lookup was
also smoke-tested on OPNsense 26.7 with its actual GeoIP aliases: 644,786 merged
intervals, approximately 16 seconds to initialize, and 0.483 seconds for 100,000
repeated IPv4 lookups. The unchanged-data reload check returned false. Repeated
address lookups are not representative of a random-address benchmark.

## Read-only log report prototype

The collector prototype scans a single filter log snapshot, selects inbound
blocks by explicit stable rule labels, and totals their source countries. It
supports the IPv4 and IPv6 layouts documented by [OPNsense filterlog](https://github.com/opnsense/ports/blob/master/opnsense/filterlog/files/description.txt).
Unrelated records, malformed records, incomplete final lines and unknown countries
are reported separately. It never writes raw IPs or modifies firewall settings.
The current report uses the GeoIP data available at scan time, not historical
GeoIP snapshots. Repeated packets are counted individually.

Example (replace the placeholder UUID with an actual logged GeoIP block rule):

```sh
python3 -B collector.py --log /var/log/filter/latest.log --rule 00000000-0000-4000-8000-000000000001
```

Run from the directory containing both backend modules. The prototype is a
one-off diagnostic, not yet a persistent collector. Multiple invocations scan
again from the beginning. Log rotation, offsets, storage, and the web UI are
still pending. Exit status 1 indicates skipped malformed/incomplete records;
status 2 indicates a failed report.

## Roadmap

1. Verify OPNsense 26.7 log format, rule identifiers and existing GeoIP data access.
2. Implement and test GeoIP lookup (done; smoke-tested on OPNsense).
3. Implement and test collector with anonymized fixtures (read-only snapshot prototype done; real-log validation pending).
4. Implement persistent storage and retention.
5. Implement native reporting frontend.
6. Package and test on an isolated OPNsense installation.

Follow the [OPNsense plugin conventions](https://github.com/opnsense/plugins). See LICENSE for licensing terms.
