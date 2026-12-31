# 0.3.0 preview: pass/block statistics, local map and history

Only install on a dedicated test OPNsense host until the on-target checks are complete.

## Upgrade from 0.2.1

1. Build on the target: `python3 -B tools/build_package.py --output /root/geoip-test`.
   Inspect the package. Keep the existing 0.2.1 package for rollback.
2. **Stop the collector** with `service geoipstatistics onestop`; verify it has
   stopped before copying `/var/db/geoip-statistics/statistics.sqlite` to a
   separate backup file. Do not overwrite an earlier backup.
3. Install the new local package, then restart configd to register its actions.
   Reapply existing settings or start the enabled collector with
   `service geoipstatistics onestart`.
4. The collector migrates version-1/2 SQLite data transactionally to version 3.
   Existing daily block counters and offsets are preserved; historic hourly
   breakdowns cannot be reconstructed and are explicitly marked incomplete.
5. In **Reporting > GeoIP Statistics > Settings**, verify the displayed allow
   and block rule pair. Since 0.3.4 there is no manual rule selection: an existing
   loaded pair is retained, or a unique matching GeoIP pair is detected.
   With no resolvable pair, enabling is refused. Save and apply to use both rules.
   Do not enable additional firewall logging or change any firewall rules just
   for the upgrade without evaluating log volume. Newly collected rules backfill
   retained logs; counts and checkpoints are separate by action.
6. Verify report counts, map (local asset, no external traffic), time series
   and automatic refresh. Verify collector status on dashboard and after reboot.

## Retention and coverage

Default retention is unlimited. Choosing a shorter retention deletes only
aggregate statistics and checkpoint metadata older than the selected number of
calendar days, including today. It never deletes or changes firewall logs.
A persistent cutoff prevents expired data from being reimported, even if the
retention setting is increased later. Back up before shortening retention.
Daily log files that have already rotated out cannot be recovered from statistics.

Block rates compare logged allow and block records in the selected rules only.
They are **not** the share of all network traffic, connection attempts or
attacks. With no pass rule selected, allowed totals and block rates are shown
as unavailable rather than incorrectly reporting 100% blocked. OPNsense may
log different packet subsets for different rules.

## Rollback

Stop the new collector, keep a separate copy of the newer database, reinstall
the old package, restore a copy of the version-2 backup and refresh configd.
Version 0.2.1 cannot read version 3. Reapply settings and check service status.
No firewall configuration changes are required.
