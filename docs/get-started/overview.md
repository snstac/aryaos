# What is AryaOS?

AryaOS is a Linux operating system that turns a small, inexpensive computer into a
**situational-awareness gateway** for [TAK](../reference/glossary.md#tak). It ingests data from
radios and sensors and converts it to [Cursor on Target (CoT)](../reference/glossary.md#cot).
CoT is the native language of ATAK, WinTAK, iTAK, and TAK Server. AryaOS then delivers it to local
or remote operators.

Everything is pre-installed and pre-wired. You flash a card, power it on, and
manage the whole system from a browser.

## What it does

Any phone or computer running ATAK, WinTAK, or iTAK, paired to an AryaOS gateway,
sees live tracks in native TAK formats:

- **Aircraft** from [ADS-B](../reference/glossary.md#ads-b) (1090 MHz) and UAT
  (978 MHz).
- **Drones** from [Remote ID](../reference/glossary.md#remote-id) and DJI DroneID.
- **Own position** from an onboard GPS, shared to the whole team.

A single AryaOS box can run one mission or all of them at once. It can relay the combined picture
to a TAK Server.

!!! example "Proven in the field"
    The original **AirTAK** configuration puts an AryaOS box and ADS-B antenna in a backpack.
    A USB battery powers the box, and a phone connects over Wi-Fi without internet access.
    Operators have tracked aircraft at ranges past 50 miles. Teams use AryaOS for wildland fire,
    security, and search and rescue.

## How it works

Sensors feed local **CoT gateways**, which all publish to a single on-box hub
called [COTBridge](../reference/glossary.md#cotbridge). COTBridge is the
switchboard: it fans the combined picture out to the local Wi-Fi mesh
([Mesh SA](../reference/glossary.md#mesh-sa)) and, optionally, upstream to a TAK
Server. This hub-and-spoke design means you point your feeds at one place and
change *where the data goes* in one place.

```mermaid
flowchart LR
    subgraph Sensors
        SDR[SDR radios<br/>1090 / 978]
        RID[Remote ID<br/>drone receivers]
        GPS[GPS / GNSS]
    end
    subgraph AryaOS box
        ADSB[adsbcot]
        DRONE[dronecot]
        LIN[GutCheck]
        HUB{{COTBridge hub<br/>127.0.0.1:28087}}
        ADSB --> HUB
        DRONE --> HUB
        LIN --> HUB
    end
    SDR --> ADSB
    RID --> DRONE
    GPS --> LIN
    HUB -->|Mesh SA<br/>239.2.3.1:6969| EUD[ATAK / WinTAK / iTAK]
    HUB -->|TLS / enrollment| TAK[TAK Server]
```

Each gateway is a small [PyTAK](../reference/glossary.md#pytak) program. Because
They all share one framework, they behave consistently: the same TLS settings,
The same URL schemes, the same site-wide configuration file. See the full
[software suite](../reference/software-suite.md).

## Managed from the browser

Open `https://aryaos-xxxx.local/admin/` to use [Cockpit](https://cockpit-project.org/).
Before you log in, follow the [certificate instructions](first-boot.md#connect-to-the-device).
Cockpit provides:

- **The AryaOS Site page** - TAK destination, TLS certificates, TAK Server
  enrollment, device role, radios, updates, VPN, hotspot password, support
  bundles, and Node-RED admin password. See [AryaOS Site](../admin/aryaos-site.md).
- **The COTBridge lane editor** - a structured editor for where CoT flows.
- **Per-gateway pages** for local feeders, including ADSBCOT and DroneCOT.

SSH is still available for advanced work, but it is never required for normal
operation.

## Device roles

Pick a [device role](../config/device-roles.md) in the web console. AryaOS enables its sensors and disables the others. The CoT routing core always runs.

## What's in the box

| Layer | What AryaOS provides |
|-------|----------------------|
| **OS** | Debian-based, hardened, arm64 image for Raspberry Pi 3/4/5 |
| **Sensors** | ADS-B, UAT, Remote ID, DJI DroneID, and GNSS |
| **Gateways** | ADSBCOT, DroneCOT, GutCheck, and COTBridge |
| **Docker** | Installed but off by default. To start it now and at boot, run `sudo systemctl enable --now docker.service`. |
| **Admin** | Cockpit and the AryaOS Site page |
| **Networking** | Ethernet, Wi-Fi, Tailscale, and firewalld |
| **Ops** | One-click updates, redacted support bundles, and SBOMs |

## Next steps

<div class="grid cards" markdown>

-   :material-rocket-launch: **[Quickstart](quickstart.md)** - from flash to first track.
-   :material-chip: **[Hardware & requirements](hardware.md)** - what to buy.
-   :material-map-marker-path: **[Choose a deployment](../deploy/index.md)** - mission-by-mission guides.
-   :material-book-open-variant: **[Glossary](../reference/glossary.md)** - TAK, CoT, ADS-B, and friends.

</div>
