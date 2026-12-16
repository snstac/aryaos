# Own position & GPS

AryaOS reports its own position to TAK in every device role. `gpsd` reads the connected GNSS receiver. LINCOT sends the AryaOS position as a CoT marker. The stock image does not supply a GPS fix to the TAK client's own position input.

!!! note "Always on"
    `cotbridge`, `lincot`, and `gpsd` run in every [device role](../config/device-roles.md), including `relay`.

## Hardware

| Part | Notes |
|------|-------|
| USB or UART GNSS receiver | Any `gpsd`-supported GPS/GNSS puck. Give it a clear view of the sky. |
| (Optional) none | If you have no receiver, use a static fallback position (below). |

## How position flows

```mermaid
flowchart LR
    G[GNSS receiver] --> D[gpsd]
    D --> L[LINCOT<br/>host beacon]
    L -->|CoT| H[COTBridge hub]
    H -->|Mesh SA 239.2.3.1:6969| E[ATAK / WinTAK]
```

## Share the box's position with TAK

Connect a GNSS receiver. Connect your TAK client device to the AryaOS hotspot. The AryaOS marker appears through Mesh SA.

To confirm the pipeline:

```bash
systemctl status gpsd lincot
gpspipe -w -n 5        # raw gpsd JSON - check for TPV with lat/lon
```

!!! tip "Identity on the map"
    The marker uses `COT_HOST_ID` as its source identity. First boot sets it to `aryaos-<suffix>`. Set `COT_HOST_ID` in the site config to give the AryaOS device a different callsign.

## Static position fallback

Set a static position when the box has no GNSS receiver or serves as a fixed site.
LINCOT supports fixed latitude and longitude values. Configure them in the LINCOT Cockpit plugin,
which edits `/etc/default/lincot`.

!!! info "Wildland fire & SAR"
    A self-locating gateway shows each sensor node in the incident COP. This works when the connected EUD is offline.

## Related

- [Offline backpack](./offline-backpack.md) - position sharing over a disconnected hotspot.
- [Device roles](../config/device-roles.md) · [Glossary](../reference/glossary.md)
