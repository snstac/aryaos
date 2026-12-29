# Gateway pages

Each AryaOS gateway appears in Cockpit's left menu. A dedicated page edits one service and shows its logs.

Some optional gateways use a smaller management page. That page provides service controls, health, configuration paths, and logs.

Open any gateway page from Cockpit's left menu.

## Which plugin manages which service

| Cockpit plugin | Service | Config file | Feeds |
|----------------|---------|-------------|-------|
| adsbcot | `adsbcot` | `/etc/default/adsbcot` | ADS-B aircraft > CoT |
| DroneCOT DJI / AntSDR | `dronecot-dji` | `/etc/default/dronecot-dji` | DJI DroneID > CoT |
| DroneCOT DroneScout | `dronecot-dronescout` | `/etc/default/dronecot-dronescout` | Open Drone ID > CoT |
| DroneCOT Wi-Fi Remote ID | `dronecot-wifi` | `/etc/default/dronecot-wifi` | Wi-Fi Remote ID > CoT |
| DroneCOT Bluetooth Remote ID | `dronecot-ble` | `/etc/default/dronecot-ble` | Bluetooth Remote ID > CoT |
| lincot | `lincot` | `/etc/default/lincot` | This host's position/beacon > CoT |
| gps | *(gpsd)* | - | On-board GNSS receiver |

The radio decoders send aircraft data to ADSBCOT. ADSBCOT sends it to COTBridge.

## The common layout


Gateway plugins show service controls, credentials, and application settings.

### Service card

At the top, a **service management** card shows the service's current state and gives you **start / stop / restart / enable** controls. Enabling a service makes it start at boot. The [device role](../config/device-roles.md) also manages enable/disable across the whole sensor set.

### TLS card

The TLS upload card installs PEM client credentials for this service.

!!! tip "Prefer site-wide TLS"
    In most deployments you install **one** set of certs once, on the [AryaOS Site page](./aryaos-site.md#site-wide-tak-tls-certificates). Every gateway inherits it. Use the per-gateway TLS card only when a single service needs a *different* client identity from the rest.

### Configuration card

The **Configuration** card is a form generated from the gateway's environment-variable definitions. Each row shows the variable name, description, default, and an input for its type. Required fields are marked. Values are validated as you type. For example, `COT_URL` must use a supported scheme. Ports and enumerated values must also be valid. Invalid fields block the save.

Tick **Restart *service* after save** and press **Validate & Save** to write `/etc/default/<svc>` and (optionally) restart the service.

The table shows plugin/package defaults. The effective stock AryaOS `COT_URL` comes from the site configuration, unless a per-service file overrides it.

Common gateway settings:

| Variable | Type | Default | Purpose |
|----------|------|---------|---------|
| `COT_URL` | url | `udp+wo://239.2.3.1:6969` (package) | Stock AryaOS uses `udp+wo://127.0.0.1:28087` through the site config. |
| `LOG_LEVEL` | enum | `INFO` | `DEBUG` / `INFO` / `WARN` / `ERROR` |
| `IGNORE_ATON` | boolean | `false` | Drop Aids-to-Navigation |
| `COT_STALE` | number | `3600` | CoT stale timeout (seconds) |


### Debug / logs card

A **Debug Logs** card shows live `systemctl status` output and gives you **Show Logs**, **Follow Logs**, and **Stop Following** buttons that stream the service's journal (`journalctl -u <svc>`).

The gateway page itself is the scroll container. Expanding Debug Logs or
Advanced Details therefore remains scrollable inside Cockpit even when the
card extends below the initial viewport. This behavior is covered by package
and browser regressions across all seven gateway plugins listed above.

If one gateway suddenly appears unstyled while the others retain the AryaOS
palette, first hard-refresh the page to discard cached HTML and CSS. Current
packages also verify that every gateway HTML file explicitly loads both its
bundled `index.css` and Cockpit's shared AryaOS branding stylesheet.

### Advanced card

An **Advanced Details** card shows the raw contents of the service's `/etc/default/<svc>` file for reference.

## Inheritance: site config, then per-service override

This is the key to how AryaOS gateways are configured:

1. Every gateway's systemd unit reads `/etc/aryaos/aryaos-config.txt` (the site config) via `EnvironmentFile=` **first**.
2. Then it reads its own `/etc/default/<svc>` file.

Because the per-service file is read second, **anything you set on a gateway page overrides the site default** for that one service. Anything you leave unset falls through to the site value.

!!! example "How the default CoT route works"
    Keep the gateway destination pointed at COTBridge unless you must bypass it.

This is why the CoT routing invariant holds without per-service configuration. **feeders > cotbridge > Mesh SA / TAK Server**. Leave each feeder's `COT_URL` unset (inheriting the hub) and control the upstream in the [COTBridge lane editor](./cotbridge-lanes.md).

!!! warning "Setting COT_URL per gateway bypasses COTBridge"
    Overriding `COT_URL` on a gateway page routes *that* feeder around the hub. That is occasionally useful for debugging. But it means the feeder no longer benefits from COTBridge's fan-out to Mesh SA and TAK Servers. Prefer configuring destinations as COTBridge lanes.

## See also

- [Configuration model](../config/index.md) - the full inheritance picture
- [Site configuration](../config/site-config.md) - the keys every gateway inherits
- [COTBridge lane editor](./cotbridge-lanes.md) - where upstream destinations live
- [Software suite](../reference/software-suite.md) - every gateway and what it does
