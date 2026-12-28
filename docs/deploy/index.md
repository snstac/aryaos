# Choose a deployment

The stock Air image supports aircraft, drone, and relay capabilities. Select a **device role** in the web console. Legacy role names can select capabilities excluded from this image.

## The mission-based model

The Air image is a situational-awareness gateway. It decodes supported sensors at the edge and delivers
a Common Operating Picture (COP) to ATAK, WinTAK, and iTAK over Cursor on Target (CoT).
The Air image includes the gateways described here. Other AryaOS image flavors can differ.

The core services always run: the COTBridge hub, LINCOT host beacon, and
`gpsd`. The selected **role** controls the sensor pipelines. You can switch roles in the field.

!!! info "Where the role lives"
    The role is stored as `ARYAOS_ROLE` in the site config (`/etc/aryaos/aryaos-config.txt`) and applied by the `aryaos-role` helper. You set it from the **Device role** card in **Cockpit > AryaOS Site**. See [Device roles](../config/device-roles.md) for the full reference.

## Pick your scenario

<div class="grid cards" markdown>

-   :material-airplane: **Aircraft (ADS-B / UAT)**

    Send 1090 MHz aircraft tracks to TAK. A separate 978 MHz UAT receiver decodes locally only.

    [Air - ADS-B & UAT](./air-adsb.md)

-   :material-quadcopter: **Drones (Counter-UAS)**

    Detect and track drones via Remote ID and DJI DroneID for C-UAS awareness.

    [Counter-UAS](./counter-uas.md)

-   :material-crosshairs-gps: **Own position**

    Report the AryaOS device's own GPS position to TAK.

    [Own position / GPS](./own-position-gps.md)

-   :material-layers-triple: **Everything at once**

    Combine aircraft and drone tracks on one device.

    [Multi-sensor](./multi-sensor.md)

-   :material-router-network: **CoT router only**

    Run a box purely as a COTBridge relay between networks and TAK Servers.

    [Relay / routing](./relay-routing.md)

-   :material-server-network: **Forward to a TAK Server**

    Push the picture upstream with a configured TAK Server lane.

    [Connect a TAK Server](./connect-tak-server.md)

-   :material-backpack: **Fully offline**

    Work without internet using the Wi-Fi hotspot.

    [Offline backpack](./offline-backpack.md)

</div>

## Role summary

Each role maps to a set of sensor units, which in turn dictate the hardware you attach.

| Role | Sensor pipelines enabled | Typical hardware |
|------|--------------------------|------------------|
| `air` | ADS-B, DJI DroneID, and receiver-based Remote ID | Aircraft receiver and supported drone receivers |
| `air-manned` | ADS-B preset | 1090 MHz receiver and antenna |
| `air-unmanned` | DJI DroneID and receiver-based Remote ID | Supported drone receivers |
| `relay` | none - CoT routing only | No sensors. Uses Wi-Fi or Ethernet. |

!!! note "The core always runs"
    Regardless of role, `cotbridge`, `lincot`, and `gpsd` stay running. So a `relay` box still beacons its own position and forwards CoT.

Select standalone UAT with `aryaos-role caps uat`. See [Device roles](../config/device-roles.md).

## How the picture flows

```mermaid
flowchart LR
    subgraph Sensors["Sensor pipelines (role-selected)"]
        A[adsbcot / 1090 MHz]
        D[dronecot]
    end
    C[LINCOT<br/>own position]
    A & D & C -->|udp+wo://127.0.0.1:28087| H[COTBridge hub]
    H --> O[site-output]
    O -->|"ATAK Mesh SA (1-way)<br/>udp+wo://239.2.3.1:6969"| E[ATAK / WinTAK / iTAK]
    O -.->|or: TLS| S[TAK Server]
```

Local feeders publish CoT to the COTBridge hub on `udp+wo://127.0.0.1:28087`. COTBridge owns egress. The default site output is [ATAK Mesh SA (1-way)](../reference/glossary.md#mesh-sa) (`udp+wo://239.2.3.1:6969`). You can change the output to a [TAK Server](./connect-tak-server.md). Advanced COTBridge lanes remain available for specialized routing.

## Next steps

- New to AryaOS? Start with the [Quickstart](../get-started/quickstart.md).
- Unsure what a term means? See the [Glossary](../reference/glossary.md).
- Ready to route upstream? [Connect a TAK Server](./connect-tak-server.md).
