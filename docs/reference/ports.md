# Ports & protocols

Every port, multicast group, and network address AryaOS uses. What each is for. Use this when configuring a firewall, troubleshooting connectivity, or reaching a service directly.

!!! info "Most services are localhost or firewalled by default"

## Listening ports

| Port | Proto | Service | Purpose |
|---|---|---|---|
| 22 | TCP | SSH (`sshd`) | Optional remote shell. Hardened: no root login, `MaxAuthTries 4`, `fail2ban`. |
| 443 | TCP | Portal / proxy (`lighttpd`) | HTTPS portal. Proxies `/admin` to Cockpit. Uses a per-device TLS certificate. |
| 1880 | TCP | Node-RED | Low-code editor and dashboards. Admin API is password-protected via `adminAuth`. |
| 4349 | TCP | GPSCOT | Default GPSCOT network-GPS / NMEA fan-out port. |
| 9080 | TCP | Comitup portal | Captive Wi-Fi-onboarding web UI. Only listens while in hotspot mode. |
| 9090 | TCP | Cockpit | The web admin surface (HTTPS). Also reachable via the 443 portal proxy at `/admin`. |
| 28087 | UDP | COTBridge hub | Local CoT hub. Feeders write `udp+wo://127.0.0.1:28087`. COTBridge reads `udp+ro://127.0.0.1:28087`. **Localhost only.** |

!!! note "Standard infrastructure ports"
    AryaOS also uses the usual system services allowed by firewalld: mDNS (5353/udp, for `aryaos-xxxx.local`), DHCP, and DNS on the hotspot and PAN interfaces.

## Multicast groups

| Group | Port | Proto | Purpose |
|---|---|---|---|
| `239.2.3.1` | 6969 | UDP | **Mesh SA** multicast group. The default site output is [ATAK Mesh SA (1-way)](glossary.md#mesh-sa). |

Multicast source fanout is controlled by `PYTAK_MULTICAST_LOCAL_ADDRS` in the
site config (default `auto`). AryaOS sends once on every eligible active local
link. See [Ethernet without DHCP](../networking/manet-ipv4ll.md),
[Relay & routing](../deploy/relay-routing.md).

## Network addresses

| Interface | Address | Purpose |
|---|---|---|
| Wi-Fi hotspot (`wlan0`) | `10.41.0.1/24` | Onboarding/AP network `AryaOS-xxxx`. Phones and laptops get DHCP here. This is the default multicast bind address. |
| DHCP-less Ethernet | `169.254.x.x/16` | Optional RFC 3927 fallback used only when DHCP supplies no IPv4 address. |

See [Wi-Fi & onboarding hotspot](../networking/wifi-hotspot.md).

## Egress (outbound)

AryaOS forwards CoT outward through COTBridge:

| Destination | URL | When |
|---|---|---|
| [ATAK Mesh SA (1-way)](glossary.md#mesh-sa) | `udp+wo://239.2.3.1:6969` | Default - phones on the hotspot see tracks with no server |
| TAK Server | `tls://host:port` (or `tcp://`) | When a TAK connection is imported |

Importing a connection data package or `tak://` enrollment link changes the
site-wide output to the resulting persistent TAK Server connection. See
[Connect to a TAK Server](../deploy/connect-tak-server.md).

## See also

<div class="grid cards" markdown>

- :material-security: **Firewall** - Manage the allowlist. [Firewall](../networking/firewall.md)
- :material-book-open: **Glossary** - What these protocols are. [Glossary](glossary.md)
- :material-package: **Software suite** - The services behind each port. [Software suite](software-suite.md)

</div>
