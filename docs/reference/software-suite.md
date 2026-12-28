# Software suite

The stock AryaOS Air image ships ADSBCOT, DroneCOT, LINCOT, and COTBridge. Other Sensors & Signals projects do not necessarily ship in this image. The installed gateways feed COTBridge through PyTAK.

!!! info "How the pieces fit together"
    Local feeders (adsbcot, dronecot, lincot) send CoT to COTBridge at `udp+wo://127.0.0.1:28087`. COTBridge listens on `udp+ro://127.0.0.1:28087` and forwards through `site-output`. This targets the Mesh SA multicast `udp+wo://239.2.3.1:6969` by default or a TAK Server selected in the AryaOS Site page. See [Ports & protocols](ports.md) and [Relay & routing](../deploy/relay-routing.md).

## Foundation

| Project | What it does |
|---|---|
| [PyTAK](https://github.com/snstac/pytak) {#pytak} | Python framework for building TAK and Cursor on Target (CoT) integrations. Every gateway below is built on it. ([docs](https://pytak.readthedocs.io/)) |
| [COTBridge](https://github.com/snstac/cotbridge) {#cotbridge} | The CoT "ferryman" - bridges and routes CoT between the local hub, Mesh SA multicast, and TAK Servers. On AryaOS it is the single egress point every feeder writes to. |

## Air - aircraft

<div class="grid cards" markdown>

- :material-airplane: **[ADSBCOT](https://github.com/snstac/adsbcot)** - Displays live aircraft from ADS-B receivers in ATAK, WinTAK, and iTAK. ([docs](https://adsbcot.readthedocs.io/)) · Deploy: [Aircraft (ADS-B)](../deploy/air-adsb.md)
- :material-shape: **[AIRCOT](https://github.com/snstac/aircot)** - Optional companion that classifies aircraft from ADS-B and Mode S data. It is not a stock Air gateway. ([docs](https://aircot.readthedocs.io/))

</div>

## Drone - counter-UAS

<div class="grid cards" markdown>

- :material-quadcopter: **[DroneCOT](https://github.com/snstac/dronecot)** - Detects and tracks drones (Remote ID / Open Drone ID) in TAK for counter-UAS awareness.

</div>

Deploy: [Counter-UAS (drones)](../deploy/counter-uas.md).

## Position - own location

<div class="grid cards" markdown>

- :material-map-marker: **[LINCOT](https://github.com/snstac/lincot)** - Sends a Linux device's own position (GPS) to TAK.

</div>

Deploy: [Own position (GPS)](../deploy/own-position-gps.md).

## Routing - bridge & relay

<div class="grid cards" markdown>

- :material-transit-connection-variant: **[COTBridge](https://github.com/snstac/cotbridge)** - The AryaOS egress hub. It relays CoT between networks and TAK Servers. [Relay & routing](../deploy/relay-routing.md)

</div>

## Onboarding

<div class="grid cards" markdown>

- :material-qrcode: **[QRTAK](https://github.com/snstac/qrtak)** - An optional companion for onboarding end-user devices. It is not installed as a stock Air gateway. See [Connect to a TAK Server](../deploy/connect-tak-server.md).

</div>

## Web admin - Cockpit plugins

Manage installed gateways through [Cockpit](https://cockpit-project.org/) at HTTPS `/admin/` on port 443. Cockpit listens on loopback port 9090. Remote clients cannot connect directly. Each gateway plugin edits its service's `/etc/default/<svc>`. The **AryaOS Site** plugin edits the site config and TAK TLS.

| Plugin | Manages |
|---|---|
| [cockpit-aryaos](https://github.com/snstac/cockpit-aryaos) | AryaOS Site |
| [cockpit-adsbcot](https://github.com/snstac/cockpit-adsbcot) | ADSBCOT (aircraft) |
| [cockpit-dronecot](https://github.com/snstac/cockpit-dronecot) | DJI, DroneScout, Wi-Fi, and Bluetooth DroneCOT services |
| [cockpit-lincot](https://github.com/snstac/cockpit-lincot) | LINCOT (host position) |
| [cockpit-gps](https://github.com/snstac/cockpit-gps) | GPS / `gpsd` |
| [cockpit-cotbridge](https://github.com/snstac/cockpit-cotbridge) | COTBridge lane editor (routing) |

All plugins share the [@snstac/cockpit-shared](https://github.com/snstac/cockpit-shared) component library for a consistent, glove-friendly UI.

## See also

<div class="grid cards" markdown>

- :material-book-open: **Glossary** - Definitions of every term above. [Glossary](glossary.md)
- :material-console: **CLI helpers** - The `aryaos-*` commands behind the web cards. [CLI helpers](cli-helpers.md)
- :material-view-dashboard: **AryaOS Site page** - The single admin surface. [AryaOS Site page](../admin/aryaos-site.md)

</div>
