# VPN (Tailscale)

AryaOS ships with [Tailscale](https://tailscale.com/) so you can reach a fielded
unit from anywhere - no port forwarding, no public IP, no firewall holes. Join
The box to your tailnet from the browser and it becomes reachable by its
tailnet name from any other device you own.

## Why Tailscale

Field units live behind whatever network they can get: a base-camp router, a vehicle hotspot, a
cellular modem doing carrier-grade NAT. None of those let you open an inbound port to the box.
Tailscale builds an encrypted WireGuard mesh between your devices. Thus, the AryaOS unit dials *out*
to the coordination service. You connect to it by name. The same whether it is on the next bench or
A ridge 200 miles away.

!!! info "Tailscale is already in the image"
    The `tailscale` client is installed on current images. You do not install
    anything. You only need a Tailscale account (a "tailnet") and to authorize
    The node once.

!!! warning "Tailscale is remote access, not a replacement for hardening"
    A tailnet reaches Cockpit, SSH, and the sensor dashboards on the box. Keep
    The rest of the [security posture](../security.md) in place. Rotate the
    [Node-RED admin password](../admin/aryaos-site.md). Let the
    [default password expire](../security.md). Invite only trusted devices.

## Connect from Cockpit

Everything happens in the **VPN (Tailscale)** card on
**Cockpit > AryaOS Site**. The card reads `tailscale status --json` and shows
one of a few states, then offers the matching action.

```mermaid
stateDiagram-v2
    direction LR
    NoDaemon --> Stopped: Start Tailscale service
    Stopped --> NeedsLogin: Connect (get login link)
    NeedsLogin --> Running: authorize the link
    Running --> Stopped: Disconnect
    Running --> NeedsLogin: Log out of tailnet
```

| Card state | What it means | Button offered |
| --- | --- | --- |
| Daemon not running | `tailscaled` is not started yet | **Start Tailscale service** (`systemctl enable --now tailscaled`) |
| Not logged in | Daemon up, no tailnet | **Connect (get login link)** |
| Running | Joined. tailnet IPs shown | **Disconnect**, **Log out of tailnet** |
| Stopped | Logged in but link is down | **Reconnect**, **Log out of tailnet** |

### First-time connect

1. Open **Cockpit > AryaOS Site > VPN (Tailscale)**.
2. If you see *Tailscale daemon not running*, click **Start Tailscale service**.
3. Click **Connect (get login link)**. The card runs `tailscale up` and waits
   for a login URL.
4. A one-time link of the form `https://login.tailscale.com/...` appears in the
   card. **Open it on any device already signed in to your tailnet** and
   approve the node.
5. The card flips to **Running** and shows the node's tailnet IP address. The
   box is now reachable from your other tailnet devices.

!!! tip "Authorize from your phone"
    You do not have to authorize the link on the box itself - that's the point.
    Copy the login link to a phone or laptop that's already signed in to your
    tailnet, approve it there, and the field unit joins. Click **Cancel login**
    in the card if you change your mind before authorizing.

### Disconnect or leave the tailnet

- **Disconnect** (`tailscale down`) drops the WireGuard link but keeps the node
  enrolled - reconnect later without a new login link.
- **Log out of tailnet** (`tailscale logout`) removes the enrollment entirely.
  The node must get a **new** login link to rejoin. Use this before handing a
  unit to someone else or standing it down.

## Reaching the box over the tailnet

Once the node is **Running**, use its tailnet identity from any of your
signed-in devices:

- **Tailnet IP** - shown in the VPN card (a `100.x.y.z` address). Open Cockpit at
  `https://100.x.y.z/admin/` on port 443. Port 9090 accepts loopback connections only.
- **MagicDNS name** - if MagicDNS is enabled on your tailnet, the box is
  reachable by its hostname (`aryaos-xxxx`) with no IP to remember. Enable
  MagicDNS in the Tailscale admin console. It is a tailnet-wide setting, not an
  AryaOS one.

!!! note "The tailnet IP is separate from the LAN IP"
    The `100.x.y.z` tailnet address rides alongside the box's normal Wi-Fi,
    Ethernet address. Use whichever
    path is reachable from where you are standing.

## Related

<div class="grid cards" markdown>

- :material-wifi: **Wi-Fi & onboarding** - get the box onto a network first. [Wi-Fi & onboarding hotspot](wifi-hotspot.md)
- :material-wall-fire: **Firewall** - what's exposed on the box. [Firewall](firewall.md)
- :material-shield-lock: **Security posture** - the full hardening picture. [Security posture](../security.md)
- :material-tune: **AryaOS Site** - the admin page hosting the VPN card. [AryaOS Site](../admin/aryaos-site.md)

</div>
