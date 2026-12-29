# Display the air picture in ForeFlight (custom images only)

!!! warning "Not included in the stock Air image"
    The `gdlcot` package and GDL90 service are excluded from `v2.4.4-rc.1` Air images.
    The procedure below applies only to a custom image with that package installed.
    A legacy `air` or `multi` role does not add the excluded package.

On a custom image, send the TAK air picture to an Electronic Flight Bag (EFB). **GDLCOT** sends
Cursor on Target (CoT) tracks as **GDL90** over UDP. **ForeFlight**, **FlyQ EFB**, and
**Garmin Pilot** can display the same traffic that TAK shows.

GDLCOT is the reverse of `adsbcot`: **CoT in, GDL90 out**. It subscribes to the CoT air picture and
keeps a track table. Each second, it sends GDL90 Heartbeat, Ownship, and Traffic Report datagrams.
A Stratux or GDL 90 receiver sends the same datagrams. Traffic from your TAK network then appears
in the cockpit.

!!! info "Legacy role names are insufficient"
    The `air` and `multi` role names are still recognized, but the stock Air image excludes `gdlcot`. Verify your custom image has installed and enabled it before using these steps.

## ForeFlight setup

=== "ForeFlight"

    1. Put the iPad/iPhone on the **same Wi-Fi network** as the AryaOS box - join the `AryaOS-xxxx` hotspot.
    2. ForeFlight auto-detects GDL90 traffic on **UDP port 4000** and lists the source under **More > Devices**.

=== "FlyQ EFB / Garmin Pilot"

    Same behavior: join the same Wi-Fi, and the app auto-detects GDL90 traffic on UDP 4000. No manual IP entry needed.

!!! warning "Same Wi-Fi is required"
    GDLCOT broadcasts GDL90 to `255.255.255.255:4000` by default. Broadcast does not cross subnets. Thus, the EFB device must be on the **same Wi-Fi network / L2 segment** as the box (e.g. Both on the AryaOS hotspot). It is not carried over a routed uplink.

## How it flows

```mermaid
flowchart LR
    ADSB[adsbcot / dronecot / TAK Server]
    ADSB -->|Mesh SA<br/>udp+ro://239.2.3.1:6969| G[gdlcot]
    G -->|GDL90<br/>udp+broadcast://255.255.255.255:4000| F[ForeFlight / FlyQ / Garmin Pilot]
```

## Configuration

GDLCOT is PyTAK-style, configured via `/etc/default/gdlcot` (systemd `EnvironmentFile`), inheriting site defaults first:

| Key | Default | Description |
|-----|---------|-------------|
| `COT_URL` | `udp+ro://239.2.3.1:6969` | CoT source. Default is the Mesh SA multicast group. |
| `GDL90_URL` | `udp+broadcast://255.255.255.255:4000` | GDL90 egress. Broadcast is the stratux/ForeFlight convention. unicast `udp://host:port` also works. |
| `STALE_SECS` | `60` | Drop tracks not updated within this many seconds. |
| `UPDATE_HZ` | `1` | GDL90 update rate (heartbeat convention is 1 Hz). |
| `OWNSHIP_UID` | - | CoT UID whose track becomes the Ownship Report (e.g. This device's GPSCOT/LINCOT UID). |
| `OWNSHIP_LAT` / `OWNSHIP_LON` / `OWNSHIP_ALT_FT` | - | Static ownship position fallback. |
| `CALLSIGN` | `GDLCOT` | Ownship callsign shown in the EFB. |

### Ownship

Give the EFB a blue "you are here" ownship in one of two ways:

- **Live:** set `OWNSHIP_UID` to this box's GPSCOT/LINCOT CoT UID so the device's own GPS becomes ownship. See [Own position / GPS](./own-position-gps.md).
- **Static:** set `OWNSHIP_LAT` / `OWNSHIP_LON` / `OWNSHIP_ALT_FT` for a fixed location.

If no ownship is configured, GDLCOT sends heartbeat + traffic only.

!!! note "Advisory traffic, not certified ADS-B In"
    CoT carries geometric (HAE) altitude, which GDLCOT uses for the Traffic Report altitude and the Ownship Geometric Altitude message. EFBs treat this as **advisory traffic**, not certified ADS-B In. Tracks with `ICAO-A1B2C3`-style UIDs keep their real 24-bit ICAO address. other tracks get a stable self-assigned address hashed from the UID.

## Verify

```bash
systemctl status gdlcot
```

Then open ForeFlight and confirm traffic appears under **More > Devices** and on the map. If nothing shows, confirm the EFB device is on the AryaOS hotspot (same subnet) and that traffic exists on the TAK side.

## Related

- [Air - ADS-B & UAT](./air-adsb.md) - feed the aircraft that GDLCOT rebroadcasts.
- [Own position / GPS](./own-position-gps.md) - supply GDLCOT's ownship.
- [Multi-sensor](./multi-sensor.md) · [Device roles](../config/device-roles.md) · [Glossary](../reference/glossary.md)
