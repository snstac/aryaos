---
hide:
  - navigation
  - toc
---

# AryaOS

**The all-in-one operating system for building a Common Operating Picture.**

AryaOS turns an inexpensive single-board computer into a turn-key sensor
gateway. It sends live aircraft and drone tracks to any
[TAK](reference/glossary.md#tak) device. The gateway needs no cloud,
subscription, or command line. A touch-friendly web console controls it.

See aircraft, drones, and your own GPS position in TAK.

[Get started](get-started/quickstart.md){ .md-button .md-button--primary }
[What is AryaOS?](get-started/overview.md){ .md-button }

---

## Pick your mission

<div class="grid cards" markdown>

-   :material-airplane: **Aircraft**

    ---

    Display 1090 MHz ADS-B traffic in TAK. UAT 978 MHz is decoded locally only. The original AirTAK use case -
    proven in wildland fire and SAR.

    [:octicons-arrow-right-24: Aircraft (ADS-B)](deploy/air-adsb.md)

-   :material-quadcopter: **Counter-UAS**

    ---

    Detect and track drones by Remote ID - over Wi-Fi *and* over Bluetooth - plus
    DJI DroneID. Reports the aircraft and the operator's location.

    [:octicons-arrow-right-24: Counter-UAS](deploy/counter-uas.md)

-   :material-sitemap: **Multi-sensor COP**

    ---

    Combine aircraft and drone feeds or relay CoT to a TAK Server.

    [:octicons-arrow-right-24: Multi-sensor](deploy/multi-sensor.md)

</div>

## What it can hear

Select capabilities by signal: `adsb`, `uat`, `wifi-rid`, `ble-rid`, `rid`, or `dji`.

The image ships with every sensor **switched off**. On first boot, AryaOS finds
attached hardware and enables supported sensors. It reports supported sensors
that remain disabled. Mix them
freely - it will tell you when two capabilities want the same radio.

| Capability | Enable with | What appears on the map | Hardware needed |
|------------|-------------|-------------------------|-----------------|
| **ADS-B / UAT** | `adsb` / `uat` | 1090 MHz aircraft in TAK; 978 MHz decoded locally only | ADSBee or SDR for ADS-B. A separate RTL-SDR for UAT. |
| **Remote ID** - Wi-Fi | `wifi-rid` | ASTM F3411 Remote ID over 802.11, plus operator location | Monitor-mode Wi-Fi adapter (e.g. Atheros AR9271) |
| **Remote ID** - Bluetooth | `ble-rid` | ASTM F3411 Remote ID over Bluetooth LE | **None** - the board's own radio |
| **Remote ID** - receiver | `rid` | Remote ID via a dedicated receiver, over **MAVLink** | BlueMark DroneScout DS110 |
| **DJI DroneID** | `dji` | DJI aircraft and the pilot's position | AntSDR E200 |

GPS is separate from the optional sensor capabilities. Connect a compatible GPS receiver to share your position.

[:octicons-arrow-right-24: Choosing hardware](get-started/hardware.md) &nbsp;·&nbsp;
[:octicons-arrow-right-24: Capabilities and device roles](config/device-roles.md)

## Start here

<div class="grid cards" markdown>

-   :material-rocket-launch: **Quickstart**

    ---

    Flash a card, boot the box, connect a phone, see tracks.

    [:octicons-arrow-right-24: Quickstart](get-started/quickstart.md)

-   :material-content-save: **Flash the image**

    ---

    Write AryaOS to a microSD card with AryaOS Imager, which fetches the image
    for you - or Raspberry Pi Imager or Etcher.

    [:octicons-arrow-right-24: Flash the image](get-started/flash-the-image.md)

-   :material-application-cog: **Web admin**

    ---

    Common setup and administration are available from the browser. Advanced work can require a shell.

    [:octicons-arrow-right-24: Tour the web console](admin/index.md)

-   :material-server-network: **Connect to TAK Server**

    ---

    Import a data package or enrollment URL and forward your feeds upstream.

    [:octicons-arrow-right-24: Connect a TAK Server](deploy/connect-tak-server.md)

</div>

## Why AryaOS

- **Runs anywhere, offline.** Boots on a Raspberry Pi, broadcasts its own Wi-Fi,
  and needs no internet to put a picture on a phone in a backpack.
- **Never touch a terminal.** Network, radios, TAK certificates, VPN, updates,
  device role, and diagnostics all live in the web console.
- **Quiet by default.** A stock image ships with every sensor disabled and only starts
  what the attached hardware supports, so a box with no radios is a working TAK node -
  not a wall of errors.
- **Built on open standards.** Every gateway is powered by
  [PyTAK](reference/glossary.md#pytak) and speaks Cursor on Target to the whole
  TAK ecosystem. See the [software suite](reference/software-suite.md).
- **Hardened for the field.** Firewalled, brute-force protected, per-device TLS,
  first-login password expiry, and a published [security posture](security.md).

!!! info "Who builds AryaOS"
    AryaOS is developed by [Sensors &amp; Signals LLC](https://www.snstac.com/) and
    funded by the [Colorado Center of Excellence for Advanced Technology Aerial
    Firefighting](https://www.cofiretech.org/) and the
    [USDA Forest Service](https://www.fs.usda.gov/). It is in active use by
    wildland fire, security, safety, and response organizations worldwide.
