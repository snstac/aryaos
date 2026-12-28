# Aircraft via ADS-B & UAT

Turn AryaOS into a standalone airspace picture. Attach an SDR and antenna, select the **`air`** role. Crewed aircraft appear on ATAK/WinTAK/iTAK as native Cursor on Target (CoT) tracks.

Aircraft broadcast their position on two frequencies:

- **1090 MHz - ADS-B (Mode S Extended Squitter).** The global standard for airliners and most turbine aircraft.
- **978 MHz - UAT (Universal Access Transceiver).** A US-only band used by many general-aviation aircraft below 18,000 ft.

The standard ADS-B setup uses `adsbcot` for the aircraft feed.
On the stock image, a separate 978 MHz RTL-SDR provides local UAT decoding only.
Its decoded tracks do not reach TAK, even when a 1090 MHz RTL-SDR also runs.
For local UAT tracks, open `/skyaware978/` on the device.
The **UAT** status indicates decoder service state, not receipt in TAK.

## Hardware

| Part | Notes |
|------|-------|
| RTL-SDR (RTL2832U) dongle | Use one per band: `readsb` for 1090 MHz and `dump978-fa` for 978 MHz. |
| 1090 MHz antenna | A tuned 1090 MHz ADS-B antenna beats a stock whip by a wide margin. |
| 978 MHz antenna | Only if you decode UAT. Use a separate SDR + antenna for the second band. |
| Low-loss coax + optional LNA/filter | A 1090 MHz SAW filter/LNA reduces out-of-band overload near cities. |

!!! tip "Range in the field"
    Range is line-of-sight and antenna-limited. In a backpack CONOP with a modest antenna, **55 miles** was achieved on a clear day in San Diego (see [Introduction](../get-started/overview.md)). Height and a clear horizon matter more than gain.

## Turn on the air role

=== "Web console"

    1. Open **Cockpit > AryaOS Site** (browse to `https://<host>/admin/` or `https://aryaos.local`).
    2. In the **Device role** card, choose **Air** for a combined air picture or **Manned** for the ADS-B preset.
    3. Click **Apply role**.

    **Air** adds DJI DroneID and DroneScout Remote ID to the **Manned** preset.
    See [Device roles](../config/device-roles.md) for the capability sets.

=== "Command line"

    ```bash
    sudo aryaos-role set air
    ```

    ```bash
    aryaos-role list   # JSON: operating class, exact preset match, and preset units
    ```

## Run more than one feed

One AryaOS node can run more than one sensor feed at the same time.
`aryaos-role caps` takes the complete set of capabilities that you want.
It starts the services for each capability in the set and stops the services for the others.

```bash
sudo aryaos-role caps adsb dji
```

This example runs the 1090/978 MHz aircraft feed (`adsb`) and DJI DroneID (`dji`) together.
It is the `air` preset without Remote ID.
Each capability needs its own receiver.
The aircraft decoders use the 1090 MHz and 978 MHz SDRs or an ADSBee.
DJI DroneID uses its own receiver, such as an AntSDR, not one of those SDRs.

A capability can be configured, working, or delivered. These are three separate checks:

- **Configured:** `aryaos-role caps` accepted the names and selected the services. This does not show that a receiver is attached.
- **Working:** the matching receiver is attached and its decoder reads it, for example the SDR with serial `stx:1090:0`.
- **Delivered:** tracks from that feed appear in your TAK client. Check this in the client, as in [Verify tracks](#verify-tracks).

!!! warning "One receiver per decoder"
    Two decoders cannot share one physical SDR or serial port.
    Give each capability its own receiver, and keep each SDR serial unique.

## 1090 MHz decoder

Stock Air uses `readsb` for 1090 MHz with an RTL-SDR or ADSBee receiver.
`adsbcot` reads the `readsb` aircraft JSON from `/run/adsb/aircraft.json`.
The image holds `readsb` to keep the SDR-enabled package installed.

## SDR serials (dual-SDR setups)

AryaOS selects dongles by their **EEPROM serial** so the right SDR handles the right band, even when several are plugged in:

| Band | Serial | Used by |
|------|--------|---------|
| ADS-B 1090 MHz | `stx:1090:0` | `readsb` |
| UAT 978 MHz | `stx:978:0` | `dump978-fa` (via `ARYAOS_UAT_978_DEVICE`) |

The 978 MHz serial is configurable from the **UAT (978 MHz) RTL-SDR serial** field on the **TAK destination** card, or via `ARYAOS_UAT_978_DEVICE` in the site config (default `stx:978:0`, which matches the Nooelec NESDR Nano 3 "978" EEPROM preset).

!!! danger "Never share a serial between bands"
    The 978 MHz SDR must not use the same serial as the 1090 MHz path. Duplicate serials make both
    decoders claim the same dongle. Assign unique serials with the **Radios** card or
    `aryaos-sdr set-serial IDX SERIAL`. Writing a serial briefly stops SDR services. **Replug the
    dongle or reboot** before you check the new serial.

For SDR discovery, EEPROM re-serialing, and antenna wiring, see the [Radios](../config/radios-sdr.md) page.

## Single vs. dual SDR

```mermaid
flowchart LR
    subgraph 1090["1090 MHz path"]
      A1[Antenna 1090] --> S1[SDR stx:1090:0] --> R[readsb]
    end
    subgraph 978["978 MHz path (optional)"]
      A2[Antenna 978] --> S2[SDR stx:978:0] --> U[dump978-fa]
    end
    R -->|aircraft.json| ADSB[adsbcot]
    U -->|Local UAT tracks| M[SkyAware 978]
    ADSB -->|CoT| H[COTBridge hub]
```

- **One RTL-SDR (1090 only):** The 1090 MHz decoder supplies the TAK feed. On an RTL-SDR setup, the `adsb` capability also starts `dump978-fa`. Without a 978 MHz receiver, `dump978-fa` can fail and retry.
- **Two RTL-SDRs (1090 + 978):** Add a 978 MHz antenna and a separate dongle with serial `stx:978:0` for local UAT decoding. The stock setup sends only the 1090 MHz tracks to TAK.
- **ADSBee:** This receiver sends both bands to `readsb` over one Beast link. It does not use the separate `dump978-fa` decoder.

## Verify tracks

1. Connect your EUD to the AryaOS Wi-Fi hotspot (`AryaOS-xxxx`) or the same network.
2. Open ATAK/WinTAK/iTAK - with Mesh SA enabled, aircraft appear automatically.
3. On the box, confirm the pipeline:

    ```bash
    systemctl status readsb adsbcot
    ls -l /run/adsb/aircraft.json          # ARYAOS_ADSB_JSON_DIR
    ```

    A recent `aircraft.json` timestamp shows that the 1090 MHz decoder writes the file. Check the aircraft list for tracks. `adsbcot` reads the file and sends CoT to the COTBridge hub at `udp+wo://127.0.0.1:28087`. Confirm receipt in your TAK client.

!!! tip "No aircraft yet?"
    Check the antenna connection first, then confirm the SDR serial matches the band. If nothing decodes even with good signal, verify the correct decoder is enabled for `ARYAOS_ADSB_DECODER` and re-apply the role.

## Related

- [Multi-sensor](./multi-sensor.md) - run aircraft and drone feeds together.
- [Connect a TAK Server](./connect-tak-server.md) - forward the air picture upstream.
- [Device roles](../config/device-roles.md) · [Glossary](../reference/glossary.md)

!!! note "Air with one source class"
    Use `air-manned` for the ADS-B preset.
    Use `aryaos-role caps uat` for local 978 MHz decoding only. That selection does not start `adsbcot`.
    Use `air-unmanned` for the DJI DroneID and serial Remote ID preset.
    The `air` label means at least one source of each class is configured.
