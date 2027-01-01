# Installation and upgrades

Version 0.4.3 is a preview intended for test firewalls. Reporting and the
dashboard widget have been exercised on OPNsense 26.7.11p3 (amd64). The
0.4.3 map palette and simplified chart were verified on the test firewall.
Reboot, rotation, retention and monitoring under the NRPE account still
require target validation. Do not install on a production firewall yet.

## Prerequisites

- OPNsense with its existing GeoIP country CIDR files and Python 3 (with SQLite).
- A uniquely identifiable pair of logged inbound GeoIP allow and block rules,
  or an existing valid configured pair. The plugin does not create rules
  or enable firewall logging for you.
- Root shell access on the test firewall to build and install the package.

## Fresh installation

Extract the source archive on the target firewall, then run from the source
directory:

```sh
python3 -B tools/build_package.py --output /root/geoip-test
```

The builder lints the PHP source and invokes the native FreeBSD `pkg create`.
It stages only plugin sources and LICENSE; no firewall configuration, logs
or database is included. Review the package before installation:

```sh
pkg info -F /root/geoip-test/os-geoip-statistics-0.4.3.pkg
pkg add /root/geoip-test/os-geoip-statistics-0.4.3.pkg
service configd restart
rm -f /var/lib/php/tmp/opnsense_menu_cache.xml /var/lib/php/tmp/opnsense_acl_cache.json
```

The menu and ACL caches are under `/var/lib/php/tmp` on OPNsense 26.7.11p3.
Clearing both after installation is necessary if existing caches do not
include the new plugin. Reload the web interface (log out and back in if
needed). If the menu is still missing, confirm the configured temporary
directory with `grep tempDir /usr/local/opnsense/mvc/app/config/config.php`.

Use the actual output filename if building another version. The locally
installed preview may be shown as misconfigured/unknown-repository in the
firmware plugin list because it is not an official repository package.

Open **Reporting → GeoIP Statistics → Settings**, verify the displayed rule
pair, enable the collector and save/apply. If no pair can be resolved,
enabling is refused. Allow the initial GeoIP index load and log import to
finish. A fresh installation has no statistics database yet, and the collector
is not shown in the Services dashboard widget until enabled. An enabled
collector is registered for startup at boot.

## Upgrading an existing installation

1. Build the new package and keep the old package for rollback.
2. Stop the collector with `service geoipstatistics onestop` if running.
   Verify it is stopped.
3. Back up `/var/db/geoip-statistics/statistics.sqlite` to a new file while
   the collector is stopped; do not overwrite a previous backup.
4. Install the new local package with `pkg add -f /path/to/new-package.pkg`.
5. Restart configd and invalidate the menu/ACL caches as above.
6. Reapply settings or, if already enabled, start with
   `service geoipstatistics onestart`.
7. Verify the reporting page and service health:
   `service geoipstatistics onestatus` and `configctl geoipstatistics health`.

For older database versions and rollback, see [0.2 upgrade notes](upgrade-0.2.md)
and [0.3 upgrade notes](upgrade-0.3.md). These are historical instructions;
the current settings page no longer has a manual rule selector.

## Database migration and backup

The default database is `/var/db/geoip-statistics/statistics.sqlite`.
To import an existing snapshot into a fresh installation, stop the collector
and copy the snapshot to the default location, owned by root, directory mode
0700 and file mode 0600. Do not overwrite an existing DB or copy raw firewall logs.

Retention is unlimited by default. Shortening retention permanently deletes
expired aggregate data, not firewall logs. Back up before changing it.

## Dashboard

Reload Lobby > Dashboard. Enter edit mode, add
**GeoIP Statistics**, then save the dashboard layout. It refreshes every 30
seconds, requests only today's report and uses the existing reporting ACL.
It defaults to ranking the five countries with the most blocked packets;
the widget's own settings allow ranking by allowed or total instead.
Counts refer only to logged packets. Missing log coverage is not shown as
zero traffic.

## Removal

Disable the collector in Settings, then remove the package with
`pkg delete os-geoip-statistics` and refresh configd and the menu/ACL caches
as above. The package hook stops the plugin's own service. The separately
created database remains intact. No firewall rules are changed.
