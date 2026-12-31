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

Run from the directory containing both backend modules. This one-off diagnostic
scans again from the beginning on each invocation. It has been tested with a
real OPNsense 26.7 filter log; no malformed records were observed in that test.
Exit status 1 indicates skipped malformed/incomplete records; status 2 indicates
a failed report.

## Persistent collector prototype

An explicit collect command processes retained daily filter logs, saving each
file's byte offset and country/day/rule counts together in a SQLite transaction.
Repeated runs resume at the last complete record. The `latest.log` symlink is
ignored to avoid re-reading the same daily file. Incomplete final lines are
retried; malformed complete records are counted as errors and skipped. Reports
read the database without loading the GeoIP index or reading firewall logs.

```sh
python3 -B storage.py --database statistics.sqlite collect --rule 00000000-0000-4000-8000-000000000001
python3 -B storage.py --database statistics.sqlite report --date today
python3 -B storage.py --database statistics.sqlite report --date yesterday
```

Real-device smoke testing on OPNsense 26.7 confirmed that a second collection
resumes at saved file offsets without re-counting closed daily logs.

For continuous foreground testing, use the same database and rule labels:

```sh
python3 -B storage.py --database statistics.sqlite collect --rule 00000000-0000-4000-8000-000000000001 --interval 60
```

The index is retained in memory across cycles. Before each cycle the collector
checks for alias updates and reloads if necessary. A failed reload skips the
cycle and retries later; storage errors stop the collector. Ctrl+C or SIGTERM
requests a safe stop between file batches. Reports can be read in another
process. The foreground mode has automated tests, a local SIGTERM smoke test, and has
been exercised on OPNsense 26.7.
This is not yet a registered OPNsense service. The rule
selection is fixed for a database to prevent misleading backfill gaps when rules
change. Replaced or truncated files fail safely rather than being silently
recounted. Rotation assumes separate, retained daily files; old-file rewrites
outside the checkpoint fingerprint, gaps caused by missing logs, nonstandard
rotation and retention policy still require further handling. Reports reflect
collected records and the GeoIP database at collection time, not necessarily
complete historical traffic. A subsequent report does not reclassify old counts.

## Native reporting UI prototype

The module provides a native MVC page intended for **Reporting → GeoIP Statistics**,
with today, yesterday and rolling seven calendar days, an aggregated country
table, and explicit unknown-country and log-coverage information. It uses
OPNsense's documented [controllers and views](https://docs.opnsense.org/development/frontend/controller.html),
[ACL](https://docs.opnsense.org/development/components/acl.html), and
[configd](https://docs.opnsense.org/development/backend/configd.html) mechanisms.
The read-only API invokes one fixed command and exposes country totals, not raw
addresses. The default database path is `/var/db/geoip-statistics/statistics.sqlite`.

To test the JSON reporting backend against an existing prototype database:

```sh
python3 -B report_api.py --database statistics.sqlite
```

The report is a consistent SQLite snapshot for the requested predefined periods.
Its timestamp is report generation time, not the last successful collection.
The native UI still needs a compatibility test with OPNsense's PHP/Volt runtime.
The files are not yet a registered plugin package or service; do not copy them
into a production firewall manually.

## Roadmap

1. Verify OPNsense 26.7 log format, rule identifiers and existing GeoIP data access.
2. Implement and test GeoIP lookup (done; smoke-tested on OPNsense).
3. Implement and test collector with anonymized fixtures (snapshot prototype tested on OPNsense).
4. Implement persistent storage and retention (incremental SQLite tested on OPNsense; foreground loop implemented; service integration and retention pending).
5. Implement native reporting frontend (prototype implemented; OPNsense UI verification pending).
6. Package and test on an isolated OPNsense installation.

Follow the [OPNsense plugin conventions](https://github.com/opnsense/plugins). See LICENSE for licensing terms.
