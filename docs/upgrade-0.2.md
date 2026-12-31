# 0.2.0 preview: persistent service and rule selection

Test on a non-production OPNsense host first. Version 0.1.0 was verified on
OPNsense 26.7.11p3; the new service, model, UI and package hooks need on-target
validation. The Python suite and XML, JavaScript and shell syntax checks run
without access to a firewall.

## Upgrade from 0.1.0

1. Stop any foreground collectors using the installed statistics database.
2. Keep the 0.1.0 package and a backup of
   `/var/db/geoip-statistics/statistics.sqlite` before updating. With the
   collector stopped, a regular file copy is sufficient for the old database.
3. Build the new package on the target using
   `python3 -B tools/build_package.py --output /root/geoip-test`.
   Inspect the package before installing; use `pkg add` with the local package.
4. Restart configd to register the new actions. Clear the menu and ACL caches
   if needed and reload the web UI. No reboot or firewall-rule reload is required.
5. Open **Reporting > GeoIP Statistics > Settings**. Select the logged inbound
   block rules to count, enable the collector, and save/apply. Existing DB
   rules are suggested, but nothing starts automatically until enabled.
6. Verify service status and the reporting page. The first cycle loads the
   GeoIP index and migrates a version-1 database transactionally. Subsequent
   cycles read only new log records; boot hooks restart an enabled collector.
   Check the system log for collector errors (syslog tag geoipstatistics).

The selection applies to displayed totals. Previously selected rules keep their
counters and checkpoint positions; selecting a new rule backfills available
daily log files. Historical logs already deleted by the firewall cannot be
reconstructed. Coverage represents collected log files, not a guarantee of
complete traffic data. Reports count **logged inbound blocked packets**, not
unique connections or attackers. No raw IP addresses are stored.

## Rollback

Stop the collector and disable it through the settings page before removing or
downgrading. Keep a copy of the newer database. Version 0.1.0 cannot read a
version-2 database; restore the pre-upgrade copy for rollback. Package removal
does not delete statistics or configuration. Only the GeoIP statistics daemon
is stopped by the package hooks. The native package is not yet in an official
repository, so firmware may label it misconfigured/unknown-repository.

## Still pending

Retention and world map, additional coverage diagnostics, runtime verification
on FreeBSD/OPNsense including dashboard status and reboot, and publication as
an official plugin. The preview intentionally does not delete historical data.
