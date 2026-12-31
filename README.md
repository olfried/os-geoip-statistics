# os-geoip-statistics

Native GeoIP traffic statistics for OPNsense.

**AI-assisted development:** This plugin was created in collaboration with OpenAI ChatGPT (including GPT-6.2). The project maintainer, `olfried`, provided the requirements and tested the plugin on an OPNsense firewall, while ChatGPT assisted with architecture, implementation, automated tests and documentation.

**Status: 0.4.1 preview. Reporting, offline world map and pass/block statistics verified on an OPNsense 26.7.11p3 test host. Version 0.4.0 adds a native dashboard widget and a Nagios-compatible collector health check. Version 0.4.1 binds widget rendering to the mounted dashboard container. These additions, retention, reboot and rotation still need target testing.**

See [0.3.0 upgrade instructions](docs/upgrade-0.3.md) and [previous release notes](docs/upgrade-0.2.md).

## First release

- Reporting → GeoIP Statistics
- Count both logged inbound GeoIP allow/block rules. Settings display the existing loaded rule pair or automatically detect a unique matching GeoIP pair; there is no manual selector. Save and apply to use the detected pair. If no pair can be resolved, enabling is refused. No changes are made to firewall policy. Existing aggregate data and per-rule checkpoints remain intact.
- Aggregate logged passed and blocked packets by source country, daily and hourly time period. Show an offline interactive country map, timeline and block share.
- Persist statistics across restarts using SQLite, with optional retention (unlimited by default).
- Native OPNsense MVC/API frontend and configd integration.
- Dashboard widget with today's totals and five source countries (rank by blocked, allowed or total logged packets).
- Nagios-compatible collector health checks for process, logged rule pair, database coverage and collection freshness.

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
Version 0.3.0 keeps the native rc service and adds pass rules, hourly counters and optional retention. Version-1 and version-2 databases migrate to version 3 transactionally; existing daily block totals and offsets are retained.
Per-rule checkpoints permit changing the selection without double-counting;
new rules backfill retained logs. Historical data from deselected rules is retained. Replaced or truncated files fail safely rather than being silently
recounted. Rotation assumes separate, retained daily files; old-file rewrites
outside the checkpoint fingerprint, gaps caused by missing logs, nonstandard
rotation still requires further handling. Retention expires only aggregate data; a persistent cutoff prevents old logs from resurrecting expired counts. Reports reflect
collected records and the GeoIP database at collection time, not necessarily
complete historical traffic. A subsequent report does not reclassify old counts.

## Native reporting UI prototype

The module provides a native MVC page intended for **Reporting → GeoIP Statistics**,
with today, yesterday, rolling seven and thirty calendar days, and year to date, an aggregated country
table, local map, timeline and explicit unknown-country and log-coverage information. It can refresh automatically every 30 seconds. The current unfinished hour or day is shaded and its actual counts are displayed separately; only completed intervals are connected in the trend. Block percentages compare selected logged pass and block records only, not all network traffic, connections or attackers. It uses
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
The report includes generation time and last successful collection time.
The 0.2.1 reporting, settings and service dashboard were verified on OPNsense; 0.3.0 UI and boot lifecycle still need a target test.
Do not install this preview on a production firewall.

## Building an offline local test package on OPNsense

Extract a source checkout or archive on a **test** OPNsense firewall, then run:

```sh
python3 -B tools/build_package.py --output /root/geoip-test
```

This invokes the target's native `pkg create` with an explicit staging root,
manifest and packing list. Only plugin sources and LICENSE are included; no
existing database, logs or appliance configuration files are packaged. The package removal hook stops only the plugin's own service. Before an upgrade, stop the collector explicitly (`service geoipstatistics onestop` if running) and back up the database while stopped. Start it again after installing and refreshing configd if enabled.
It lints plugin PHP files before creating the package. Building does not install
anything, and does not change firewall settings. The staging logic is tested
locally; the actual FreeBSD package build must be validated on the target.

After reviewing the resulting package, on the test firewall only, install it with
`pkg add /path/to/os-geoip-statistics-0.4.1.pkg` (use the actual output filename; for a local upgrade, follow the stop and backup instructions above).
To display existing aggregate data, place a stopped collector's SQLite snapshot
at the default database path, owned by root, with directory mode 0700 and file
mode 0600. Do not copy raw firewall logs. Do not overwrite an existing DB.
Refresh the configd action registration using `service configd restart` and
invalidate only the menu/ACL caches `/tmp/opnsense_menu_cache.xml` and
`/tmp/opnsense_acl_cache.json`. Check with `configctl geoipstatistics report`.
The collector is disabled until explicitly enabled in Reporting > GeoIP Statistics > Settings. When enabled it starts at boot. The registered
package may be removed with `pkg delete os-geoip-statistics`, followed by the
same configd and cache refresh. The separately created database remains intact.

## Dashboard and monitoring

After installing 0.4.0, reload Lobby > Dashboard. Enter edit mode, add
**GeoIP Statistics**, then save the dashboard layout. It refreshes every 30
seconds, requests only today's report and uses the existing reporting ACL.
It defaults to ranking the five countries with the most blocked packets;
the widget's own settings allow ranking by allowed or total instead.
Counts refer only to logged packets. Missing log coverage is not shown as
zero traffic.

To check collector health locally on OPNsense:

```sh
configctl geoipstatistics health
/usr/local/bin/python3 -B /usr/local/opnsense/scripts/OPNsense/GeoipStatistics/check_geoipstatistics.py
```

The check returns Nagios exit codes (0 OK, 1 WARNING, 2 CRITICAL, 3 UNKNOWN).
It checks the configured service and loaded logged rule pair, database rule
selection, retention, today's log coverage, and time since last successful
collection. Warning is at max(90 seconds, 3 collection intervals), critical
at max(180 seconds, 6 intervals). A disabled collector or missing daily log
coverage is a warning; missing process, database, rule pair or successful
collection is critical. A check failure is unknown. The output supplies
`collection_age` performance data when available.

For NRPE, first test the Python command under the actual NRPE account.
If it can access the local configd socket, configure a fixed command:

```ini
command[check_geoipstatistics]=/usr/local/bin/python3 -B /usr/local/opnsense/scripts/OPNsense/GeoipStatistics/check_geoipstatistics.py
```

No NRPE settings, permissions, firewall rules or sudoers are modified by
this plugin. Do not grant the monitoring account broad root access or direct
read access to the firewall configuration or database to bypass a failed
test. Check the target's existing NRPE/configd integration first.

## Map data

The offline map is derived from [Natural Earth 1:110m admin-0 countries](https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_110m_admin_0_countries.geojson), source blob `1e6ab74c7042f97013be69ceec798be8e1aff27d`. [Natural Earth data are public domain](https://www.naturalearthdata.com/about/terms-of-use/). The compact paths use an equirectangular projection and ISO_A2_EH identifiers; some small territories do not have a drawable polygon and stay in the table. No network map service is called. To regenerate from a downloaded source file, use `python3 tools/generate_world_map.py SOURCE_JSON src/opnsense/www/js/geoipstatistics/world.json`.

## Roadmap

Complete on-device validation of 0.4.0, including the dashboard widget and NRPE invocation, reboot and rotation checks, resource use, and eventual publication as an official plugin. The preview does not modify firewall rules or delete source logs.

Follow the [OPNsense plugin conventions](https://github.com/opnsense/plugins). See LICENSE for licensing terms.
