# Site configuration

`/etc/aryaos/aryaos-config.txt` contains the site-wide defaults for every PyTAK sensor gateway.
This page is the complete key reference. Edit the file through the
[AryaOS Site page](../admin/aryaos-site.md). Use its **Raw site config** editor for keys that the
form does not show. Both editors preserve comments and unknown keys.

!!! info "How it is applied"
    Each gateway's systemd unit loads this file via `EnvironmentFile=` **before** its own `/etc/default/<svc>`. Thus, these are *defaults*. A per-service value overrides the site value. See the [configuration model](./index.md).

## The CoT routing invariant

The single most important thing this file sets is where local feeders send CoT - and the AryaOS default keeps them all flowing through one hub:

```mermaid
flowchart LR
  feeders[Feeders<br/>adsbcot, dronecot, lincot] -->|COT_URL<br/>udp+wo://127.0.0.1:28087| cotbridge[(COTBridge hub)]
  cotbridge -->|lane| mesh[Mesh SA<br/>239.2.3.1:6969]
  cotbridge -.->|lane| tak[TAK Server]
```

**Feeders > COTBridge > Mesh SA (and/or TAK Server).** Keep `COT_URL` pointed at the COTBridge hub and configure upstream destinations as [COTBridge lanes](../admin/cotbridge-lanes.md). Only change `COT_URL` when you are deliberately bypassing the hub.

## TAK / CoT

| Key | Default | Meaning |
|-----|---------|---------|
| `COT_URL` | `udp+wo://127.0.0.1:28087` | Where local `*cot` feeders send CoT. Default is the COTBridge hub ingress on localhost. Upstream mesh / TAK Server forwarding is configured in `/etc/cotbridge.ini`. |
| `COT_HOST_ID` | *(set on first boot)* | Functional source id stamped into CoT flow-tags and remarks by the PyTAK tools. Set on first boot to `aryaos-<suffix>`. Override for a custom name. |
| `SENSOR_BEACON` | `0` | Disable separate gateway receiver markers. LINCOT sends the device position. |

TLS material for TAK Server connections is written to this file by the [Site-wide TAK TLS certificates](../admin/aryaos-site.md#site-wide-tak-tls-certificates) card as `PYTAK_TLS_CLIENT_CERT`, `PYTAK_TLS_CLIENT_KEY`. `PYTAK_TLS_CLIENT_CAFILE` (paths under `/etc/aryaos/tls/`), plus `PYTAK_TLS_DONT_VERIFY` (lab only). Prefer the [TAK connection](../admin/aryaos-site.md#tak-connection) card, which sets these for you.

## ADS-B / radios

| Key | Default | Meaning |
|-----|---------|---------|
| `ARYAOS_ADSB_DECODER` | `readsb` | 1090 MHz decoder: `readsb` or `dump1090_fa` (only one can run). Must match the image build. Changing this alone does not reconfigure systemd - re-apply the [device role](./device-roles.md). |
| `ARYAOS_ADSB_JSON_DIR` | `/run/adsb` | Directory where the decoder writes `aircraft.json`. `adsbcot` reads `aircraft.json` from here. |
| `ARYAOS_UAT_978_DEVICE` | `auto` | `auto` keeps the decoder's seeded serial (`stx:978:0`). Set an explicit RTL-SDR serial to override it. Restart `dump978-fa` after changing. |

See [Radios & SDRs](./radios-sdr.md) for the serial conventions and decoder-switch procedure.

## Network

| Key | Default | Meaning |
|-----|---------|---------|
| `PYTAK_MULTICAST_LOCAL_ADDRS` | `auto` | Mesh SA source addresses. `auto` selects active local links. An explicit list restricts output. |
| `PYTAK_MULTICAST_LOCAL_ADDR` | `10.41.0.1` | Legacy single-interface setting, used only when the plural setting is absent. `0.0.0.0` lets Linux select one route. It does not mean all interfaces. |
| `ARYAOS_IPV4LL_FALLBACK` | `1` | Enable Ethernet without DHCP on profiles that use automatic addressing. Manage with the AryaOS Site card or `aryaos-ipv4ll`. |
| `WIFI_AP_IP` | `10.41.0.1` | **Deprecated** legacy setting. |
| `AOS_SERVICES` | `"cotbridge lincot adsbcot dronecot-dji dronecot-dronescout dronecot-wifi dronecot-ble"` | Gateway services eligible for restart after network or site changes. |

!!! note "AOS_SERVICES and the Site page"
    The **Save & restart sensors** button uses `AOS_SERVICES`. The Sensor services card uses the complete health inventory.

    The restart list excludes local decoders and `gpsd`.

See [Ethernet without DHCP](../networking/manet-ipv4ll.md)
for local addressing, map output, and checks.

## Time synchronization

At boot, AryaOS restores the last-known-good clock floor. Chrony can use configured NTP servers and GNSS/PPS. CoT timestamps are never written directly to the system clock.

Time-sensitive services wait up to 60 seconds by default. If the device cannot get trusted time, these services start in a degraded state. Check `/run/aryaos/time-status.json` or **System time** in Cockpit.

| Key | Default | Meaning |
|-----|---------|---------|
| `ARYAOS_TIME_BOOT_TIMEOUT` | `60` | Maximum boot-time clock wait in seconds (10-300). |


## Role

| Key | Default | Meaning |
|-----|---------|---------|
| `ARYAOS_ROLE` | `relay` (initial label) | First boot scans hardware and stores detected capabilities. The role label reflects those capabilities; `aryaos-role set` persists a preset. |

Set this from the [Device role](../admin/aryaos-site.md#device-role) card. The full role-to-units mapping is in [Device roles](./device-roles.md).

## Device identity

!!! danger "Do not modify identity keys"
    These are set on first boot by `aryaos-firstboot.sh`. The comment in the file reads *"do not modify. NO STEP."*

| Key | Default | Meaning |
|-----|---------|---------|
| `DEVICE_SUFFIX` | *(set on first boot)* | Last 4 hex of the machine-id (or MAC). Drives the hostname `aryaos-xxxx` and Wi-Fi SSID `AryaOS-xxxx`. |

## Changing the CoT destination

For the normal case, leave `COT_URL` alone and edit lanes:

=== "Recommended (via COTBridge)"
    Point upstream destinations at the [COTBridge lane editor](../admin/cotbridge-lanes.md). Feeders keep `COT_URL=udp+wo://127.0.0.1:28087`. COTBridge forwards to Mesh SA and/or a TAK Server. For TAK Servers, the [TAK connection](../admin/aryaos-site.md#tak-connection) card wires the lane and certs automatically.

=== "Bypass COTBridge (advanced)"
    Set `COT_URL` directly on the Site page (or per-gateway) to route feeders around the hub. For example `tls://takserver.example.com:8089` or `udp+wo://239.2.3.1:6969`. This forgoes COTBridge's fan-out and is normally used only for debugging.

## Editing over SSH

If you edit the file directly instead of using the web console, restart the affected units afterward:

```bash
sudo systemctl restart cotbridge adsbcot lincot
```

Prefer the [AryaOS Site page](../admin/aryaos-site.md), which restarts the right services for you.
