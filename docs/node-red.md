# Node-RED

AryaOS ships [Node-RED](https://nodered.org/) as an **optional** low-code
automation surface - it is **not required for any AryaOS functionality**. It
ships **disabled** with **empty flows** and is **not the admin surface**.

## Accessing it

Node-RED binds **loopback only** and is served behind the box's HTTPS reverse
proxy - the flow editor is at **`https://<host>/nr/`** (accept the self-signed
cert). It is **not** reachable on `:1880` over the LAN. The public firewall zone
no longer opens the Node-RED port, so the editor (which can run code on the
device) is not exposed as walk-up attack surface. For remote access, reach
`/nr/` over the [VPN](networking/vpn-tailscale.md).

On stock settings, one password protects the editor API, dashboard, dashboard
socket, and HTTP flow endpoints. `/nr/` displays the editor sign-in page.
The stock user name is `admin`.

1. Set a unique password in **Cockpit > AryaOS Site > Node-RED admin password**.
2. Enable and start Node-RED in **Cockpit > Services**.

Fresh images, including lab images, have no shared password. If provisioning
fails, stock Node-RED cannot start until you set its password. Upgrades do not
change boot enablement. If an upgrade reports custom settings, verify its
editor, dashboard and Socket.IO authentication before you expose Node-RED.

## Optional legacy flows

The previous AryaOS demo flows (dashboard, TFR/recorder helpers) are **no
longer loaded by default**. The Mesh SA map and the worldmap node are gone:
`node-red-contrib-web-worldmap` bundles a copy of `websocket-driver` with a
critical advisory that npm cannot patch. The bundle still ships at
`/home/node-red/.node-red/aryaos_flows.json` - import it by hand from the editor
(**Menu > Import**) if you want those flows.

## Node-RED is not the admin surface

Earlier AryaOS builds used Node-RED to edit configuration. That role has moved
entirely to the [web console](admin/index.md) - Node-RED is now for
visualization and custom automation only. Configure the system here instead:

| Need | Where |
|------|-------|
| Site TAK destination, TLS, role, updates | [AryaOS Site page](admin/aryaos-site.md) |
| Where CoT flows (Mesh SA / TAK Server) | [COTBridge lane editor](admin/cotbridge-lanes.md) |
| Per-sensor settings | [Gateway pages](admin/gateways.md) > `/etc/default/<svc>` |
| SDR serials & decoder | [Radios & SDRs](config/radios-sdr.md) |
| Wi-Fi / hotspot | [Wi-Fi & onboarding hotspot](networking/wifi-hotspot.md) |
| Services (start/stop/restart) | Cockpit > Services, or each gateway page |

## Security

- The **`node-red`** user is **not** in the `sudo` group and has no passwordless
  `sudo` rules (see `/etc/sudoers.d/aryaos`).
- Node-RED owns only its own configuration, not the AryaOS TLS material.
- Flows are provisioned at build time from
  [`shared_files/node-red/`](https://github.com/snstac/aryaos/tree/main/shared_files/node-red).
  Node-RED loads `flows.json` on restart: `sudo systemctl restart nodered`.

See the [security posture](security.md) for the full picture.
