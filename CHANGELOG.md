# Changelog

## 0.4.1
- Fixed dashboard widget rendering in the mounted dashboard container.

## 0.4.0
- Added dashboard widget with daily totals and top five countries.
- Added Nagios-compatible collector health check.

## 0.3.6
- Fixed clipped world map metric selector.

## 0.3.5
- Separated incomplete live intervals from historical trends.

## 0.3.4
- Removed manual rule selection; use a resolved GeoIP allow/block pair.

## 0.3.3
- Simplified rule settings and suggested matching GeoIP rule pairs.

## 0.3.2
- Added sortable country table and persistent sort on refresh.

## 0.3.1
- Added contrasting discrete map colors and an exact legend.

## 0.3.0
- Added allowed traffic, offline interactive map, hourly and daily timeline,
  and configurable retention.
- Migrated existing statistics to schema version 3.

## 0.2.1
- Fixed service dashboard PID registration and package manifest.

## 0.2.0
- Added native collector service, settings and rule selection.

## 0.1.0
- Initial local preview: IPv4/IPv6 lookup, blocked-packet report, incremental
  SQLite storage and reporting page.

Historical upgrade instructions: [0.2](docs/upgrade-0.2.md) and
[0.3](docs/upgrade-0.3.md).
