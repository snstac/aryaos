# Device roles

A **device role** selects which sensor pipelines run on an AryaOS unit. Aircraft, vessels, drones, all of them, or none. Roles are runtime-selectable and persisted. Thus, you can repurpose a box in the field without re-flashing. Set the role from the [Device role](../admin/aryaos-site.md#device-role) card or with the `aryaos-role` CLI helper.

## The CoT core is always on

Whatever role you choose, the **CoT core never stops**:

- `cotbridge` - the CoT hub / router
- `lincot` - this host's own beacon
- `gpscot` - network GPS to TAK clients
- `gpsd` - the GNSS receiver

Roles only toggle the **sensor** units on top of that core. This means a unit always beacons its position and routes CoT, even in the sensor-free `relay` role.

## Air classes and presets

| Class | Configured capabilities |
|-------|-------------------------|
| `air` | At least one manned source and one unmanned source |
| `air-manned` | ADS-B (`adsb`), UAT (`uat`), or both |
| `air-unmanned` | Any of `rid`, `wifi-rid`, `ble-rid`, or `dji` |

The label describes the sources. It does not prove reception or change what runs.
For example, `uat ble-rid` is `air` and `rid` alone is `air-unmanned`.
The legacy `multi` preset has class `air`. The legacy `cuas` preset has class `air-unmanned`.
Other capabilities and their order do not change the Air class.

| Preset | Capability selection |
|--------|----------------------|
| `air` | `adsb dji rid` |
| `air-manned` | `adsb` |
| `air-unmanned` | `dji rid` |
| `relay` | None; route CoT only |

The `manned` and `unmanned` inputs remain aliases. The legacy `multi`,
`maritime`, and `cuas` presets are unchanged where supported.
Use `aryaos-role list` to inspect their units. Units missing from an image are skipped.

For a dedicated 978 MHz receiver, select `sudo aryaos-role caps uat`.
This starts `dump978-fa` without starting a 1090 MHz decoder.
Set [`ARYAOS_UAT_978_DEVICE`](./site-config.md#ads-b-radios) for the attached receiver.
The legacy `adsb` selection retains its existing decoder mapping.
With ADSBee as the 1090 MHz source, add `uat` explicitly to enable the separate 978 MHz decoder.
The **UAT** status chip shows the decoder service state, not TAK delivery.
With both capabilities selected, the **ADS-B / UAT** chip summarizes both services.
Its tooltip lists their individual states.
Select standalone `uat` explicitly. A generic SDR does not identify a 978 MHz receiver.

## How switching works

Applying a role does three things, in order:

1. **Enable and start** the role's sensor units (`systemctl enable --now`).
2. **Disable and stop** every other managed sensor unit (`systemctl disable --now`), so they do not come back at boot.
3. **Persist** the capabilities and the exact legacy preset alias, if any, in `/etc/aryaos/aryaos-config.txt`.

Because the units are *disabled*, the role sticks across reboots.

=== "Web console"
    On the [AryaOS Site page](../admin/aryaos-site.md#device-role), choose a role from the **Role** drop-down. The card previews the exact units that will be enabled ("Sensor services for this role. ..."). Press **Apply role** and confirm. Services outside the role are stopped and disabled.

=== "CLI"
    ```bash
    # See available roles, their units, and the current role (JSON)
    sudo aryaos-role list

    # Switch role
    sudo aryaos-role set air
    ```
    The helper prints each `enable`/`disable` action it takes. See [CLI helpers](../reference/cli-helpers.md).

!!! warning "Applying a role disables other sensors"
    Applying `air` replaces the current capability set with the preset. It stops sensors outside that preset.

    Switching to `relay` stops all sensor units. The CoT core keeps running.

## Capability discovery

A box can work out what it is. `aryaos-capability-scan` probes the attached
hardware and maps it to capabilities:

```sh
sudo aryaos-role discover           # report what's present, change nothing
sudo aryaos-role discover --apply   # enable what the hardware supports
```

Example on a single-SDR node:

```
Detected hardware capabilities: adsb
  adsb      yes        1 SDR(s): LimeSDR Mini [USB 3.0] 1DBB4189078E3F
  ais       yes*       1 SDR(s) could run AIS
                       * shares a radio with 'adsb'; enable manually with
                         `aryaos-role caps ais` (or add a second receiver)
  wifi-rid  no         no external Wi-Fi adapter
```

**This runs automatically once, at first boot.** The image ships every sensor
disabled, so a bare unit stays quiet while a kitted one comes up configured. The
marker `/etc/aryaos/.capabilities-autodetected` makes it a one-shot: a later
deliberate `aryaos-role caps ...` is never overwritten.

### What it will not guess

Auto-apply is deliberately conservative, because enabling the wrong thing is
worse than enabling nothing:

- **Contended radios.** One SDR cannot serve ADS-B *and* AIS at once, so only
  The higher-priority capability (`adsb`) is auto-enabled. The other is reported
  as available with the reason it was held back.
- **DroneScout USB.** A valid MAVLink Open Drone ID receiver heartbeat qualifies a native USB candidate for Remote ID.
  Drone traffic is not required. A generic heartbeat or USB ID alone is not enough.
  A generic USB-to-UART bridge still requires a valid `ADSB_VEHICLE` or `OPEN_DRONE_ID_MESSAGE_PACK` frame.
  A silent, busy, or unidentified port does not enable Remote ID automatically.
- **Bluetooth Remote ID.** The built-in radio is not a reason to enable this capability.
  Select `ble-rid` explicitly if you want to use it.
- **Silent dAISy receivers.** A quiet AIS channel produces no NMEA evidence.
  AryaOS accepts one narrow hardware layout by elimination: one CH340 serial
  adapter beside a separately verified GPS, with no AntSDR present. This
  matches the AryaSea kit while avoiding the identical CH340 used for an
  AntSDR maintenance console. Any less specific layout remains unassigned.
- **Generic Raspberry Pi Picos.** ADSBee uses the stock Pico USB identity
  (`2e8a:000a`), so that identity alone is not sufficient. The scanner sends a
  read-only ADSBee bias-tee query and requires the device-specific response.
  `discover --apply` then selects readsb's `modesbeast` serial input and does not
  start the independent 978 MHz decoder.

### Beacons advertise availability

Each capability in the AryaOS beacon carries `active` (running now),
`enabled` (in the capability set) and `available` (hardware detected). A fleet
view can therefore spot a node with a Wi-Fi Remote ID adapter that is switched
off, or a service running that nobody declared.

## Persistence and precedence

- Boot and package upgrade reapply stored `ARYAOS_CAPABILITIES`, not a preset or role label.
- `aryaos-role list` reports the class and the exact preset match separately. Reading it changes nothing.
- A device with `adsb rid` stays on those capabilities until you apply another set. Its Air class does not add `dji`.
- To change what runs, apply a preset or use `aryaos-role caps` with the complete desired set.

## See also

- [Multi-sensor COP](../deploy/multi-sensor.md) - running all pipelines at once
- [Relay & routing](../deploy/relay-routing.md) - the `relay` role in practice
- [Site configuration](./site-config.md) - `ARYAOS_ROLE` and the decoder key
- [Radios & SDRs](./radios-sdr.md) - decoder selection
