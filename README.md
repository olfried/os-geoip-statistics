# os-geoip-statistics

Native GeoIP traffic statistics for OPNsense.

**Status: design phase; not yet installable.**

## First release

- Reporting → GeoIP Statistics
- Select logged GeoIP block rules by stable rule identifier.
- Aggregate logged blocked packets by source country and time period.
- Persist statistics across restarts using SQLite.
- Native OPNsense MVC/API frontend and configd integration.

## Architecture

PF filter logs → collector → GeoIP country lookup → SQLite aggregates → reporting API → native UI.

The collector must not modify firewall rules. Counts represent logged packets, not necessarily all blocked packets or distinct connections. Handle rotation, duplicate records, missing data and unknown countries explicitly. Avoid storing raw IP addresses unless required.

## Roadmap

1. Verify OPNsense 26.7 log format, rule identifiers and existing GeoIP data access.
2. Implement and test collector with anonymized fixtures.
3. Implement persistent storage and retention.
4. Implement native reporting frontend.
5. Package and test on an isolated OPNsense installation.

Follow the [OPNsense plugin conventions](https://github.com/opnsense/plugins). See LICENSE for licensing terms.
