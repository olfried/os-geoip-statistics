# os-geoip-statistics

See where your firewall traffic comes from. Native GeoIP reporting for OPNsense — without changing firewall rules or sending data to external services.

**Version 0.4.3 (preview)** · Tested on OPNsense 26.7.11p3 (amd64). For test environments only; not yet in the official plugin repository.

![GeoIP world map showing logged blocked packets by country](docs/screenshots/world-map.webp)

## Features

- Interactive offline world map of allowed and blocked traffic
- Traffic history and sortable country statistics
- Live dashboard widget with the top five countries
- Persistent statistics with configurable retention
- Nagios-compatible collector health check

![GeoIP Statistics dashboard widget with daily packet totals and top blocked countries](docs/screenshots/dashboard-widget.webp)

## Installation

Requires existing OPNsense GeoIP data and a matching pair of logged inbound GeoIP allow/block rules.

For a **fresh installation**, extract the [0.4.3 source archive](https://github.com/olfried/os-geoip-statistics/archive/1fef2acec10fd4651ef51565cd0c934324fcc1fb.tar.gz) on a test firewall. From the extracted directory, run as root:

```sh
python3 -B tools/build_package.py --output /root/geoip-test
pkg add /root/geoip-test/os-geoip-statistics-0.4.3.pkg
service configd restart
rm -f /var/lib/php/tmp/opnsense_menu_cache.xml /var/lib/php/tmp/opnsense_acl_cache.json
```

Reload the web interface, then open **Reporting → GeoIP Statistics → Settings**, enable the collector and save. Add **GeoIP Statistics** to the dashboard if desired.

Statistics count logged packets, not individual connections or all traffic. For upgrades, backups and removal, see the [installation guide](docs/installation.md).

[Changelog](CHANGELOG.md) · [Technical documentation and monitoring](docs/development.md)

## License & credits

[BSD 2-Clause](LICENSE). Map data: [Natural Earth](https://www.naturalearthdata.com/).

Created by [olfried](https://github.com/olfried) in collaboration with **OpenAI ChatGPT (including GPT-6.2)**. Requirements and on-device testing by the maintainer; architecture, implementation, automated tests and documentation assisted by ChatGPT.
