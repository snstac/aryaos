# Radios & SDRs

AryaOS uses software-defined radios to receive aircraft signals.
A unit can have multiple dongles. AryaOS identifies each dongle by its stable **EEPROM serial**, not
its USB port. This page covers serials, reassignment, and selection of the 1090 MHz decoder.

## The serial convention

AryaOS selects dongles by a serial string written to each dongle's EEPROM:

| Serial | Band | Consumer |
|--------|------|----------|
| `stx:1090:0` | ADS-B 1090 MHz | `readsb` |
| `stx:978:0` | UAT 978 MHz | `dump978-fa` |

The UAT serial is the value of [`ARYAOS_UAT_978_DEVICE`](./site-config.md#ads-b-radios) in the site config (default `stx:978:0`).

!!! warning "The 1090 and UAT serials must differ"
    A 1090 MHz dongle and a 978 MHz dongle cannot share a serial. Pre-assembled AryaOS units ship with this factory pairing already written. Nooelec NESDR Nano 3 "978" sticks come pre-programmed as `stx:978:0`. If you build your own device or replace a dongle, write distinct serials before both bands will work.

## Enumerate and re-serialize dongles

You can list dongles and write new serials from the web console or the CLI.

=== "Radios card (recommended)"
    On the [AryaOS Site page](../admin/aryaos-site.md#radios-rtl-sdr), the **Radios (RTL-SDR)** card
    lists each dongle's index, device string, and current serial. Enter a new serial in the
    **New serial** field and press **Write**. Confirm the prompt. Use the refresh icon to rescan.

    Serials must be **1-32 characters** from `A-Z a-z 0-9 : . _ -`.

=== "CLI"
    ```bash
    # List detected dongles (JSON: index, vendor, product, serial)
    sudo aryaos-sdr list

    # Write a new serial to a dongle by index
    sudo aryaos-sdr set-serial 0 stx:1090:0
    ```
    Under the hood the helper enumerates with `rtl_test` and writes with `rtl_eeprom`. See [CLI helpers](../reference/cli-helpers.md).

!!! danger "Replug the dongle after writing a serial"
    Writing a serial **stops the SDR services** that were using the device (`readsb`, `dump978-fa`), writes the EEPROM, then restarts the ones that were running. **The new serial is not visible until you physically replug the dongle (or reboot)**, then rescan. This is a hardware limitation of RTL-SDR EEPROM writes.

## Choosing the 1090 MHz decoder

Stock Air uses `readsb` for 1090 MHz. Choose an RTL-SDR or an [ADSBee](adsbee.md) as the source.
For a separate 978 MHz receiver, use an RTL-SDR with `dump978-fa`.
Airspy, HackRF, LimeSDR, and bladeRF are not stock Air receiver options.

## Multi-SDR setups

A common AryaOS build carries one ADS-B dongle and one UAT dongle.
Serial assignment lets each decoder claim the correct hardware regardless of USB order.
When you add or replace a dongle:

1. `aryaos-sdr list` (or the Radios card) to find its current serial and index.
2. Write the band-appropriate serial (`stx:1090:0` or `stx:978:0`), keeping the two bands distinct.
3. Replug or reboot, then rescan.

The landing portal's **Radios / RF** panel lists Wi-Fi, Bluetooth, USB SDR hardware, and decoder
service state. Use it to confirm that AryaOS detects a dongle.

## Gain, PPM, and other tuning

Fine-tuning such as gain and frequency correction (PPM) is **not** exposed in the Radios card today. That card manages serials only. These live in the decoder's own config file:

- **readsb** - `/etc/default/readsb` (`RECEIVER_OPTIONS`, `DECODER_OPTIONS`)
- **dump978-fa** - `/etc/default/dump978-fa`

Edit them with Cockpit's file editor or over SSH. Then run `sudo systemctl restart <decoder>`.
The image holds `readsb`, so updates do not silently replace a tuned decoder.

!!! note "On current images"
    Serial management is in the Radios card. Configure gain, PPM, and SDR backends in the decoder's
    `/etc/default/<decoder>` file. See the [ADS-B deployment guide](../deploy/air-adsb.md).

## See also

- [Site configuration](./site-config.md) - `ARYAOS_ADSB_DECODER`, `ARYAOS_UAT_978_DEVICE`, `ARYAOS_ADSB_JSON_DIR`

## GPS receivers

AryaOS assigns a verified GPS receiver by its stable USB serial path. Check the receiver with `gpspipe`.

A generic PL2303 adapter can front either a GPS or a DroneScout DS110. Once
valid GPS output assigns that adapter to gpsd, Remote ID discovery excludes it
from DS110 probing. Thus, discovery cannot change the GPS baud or report a
false Remote ID candidate.

## Re-tasking an SDR

Reassign a supported radio without reserializing or unplugging it:

```bash
aryaos-sdr list                     # find the SDR index (shows driver + serial)
sudo aryaos-sdr task 1 adsb         # back to ADS-B 1090
sudo aryaos-sdr task 1 uat          # UAT 978
sudo aryaos-sdr task 1 off          # idle the SDR
```

!!! info "SoapySDR receivers"
    `aryaos-sdr list` shows the driver and serial of each detected RTL-SDR.
    When you assign `uat`, `dump978-fa` uses the RTL-SDR SoapySDR module.
- The job is **persisted** (`/etc/aryaos/sdr-tasks`) and re-applied at boot,
  mapping the dongle by serial so it survives enumeration changes.
- A **role apply** (`aryaos-role set ...`) is authoritative and **clears** per-dongle
  re-tasks.

To hand the dongle to a remote operator instead of decoding locally, see
[Network SDR sharing](network-sdr.md).

## See also

- [Device roles](./device-roles.md) - how a role apply controls decoder services
- [Aircraft (ADS-B)](../deploy/air-adsb.md) - deploying the aircraft pipeline
- [Network SDR sharing](network-sdr.md) - serve a dongle over the net
- [CLI helpers](../reference/cli-helpers.md) - `aryaos-sdr`
