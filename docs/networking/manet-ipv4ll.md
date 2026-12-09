# Ethernet without DHCP

If no DHCP server provides an address, AryaOS uses a local `169.254.x.x` address on Ethernet.
The address keeps the device reachable on the same wired network. **Ethernet without DHCP** works alongside DHCP:

- DHCP remains enabled and supplies the normal routed address when available.
- NetworkManager also assigns a collision-checked `169.254.x.x/16` address, so
  management and Mesh SA do not wait for repeated DHCP timeouts.
- When DHCP succeeds, both addresses coexist. AryaOS prefers the DHCP address
  for multicast output on that interface, avoiding duplicate Mesh SA events.
- Ethernet also keeps IPv6 link-local enabled. This gives NetworkManager a
  completed address family immediately, so DHCP can continue in the background
  without disconnect/retry cycles. It does not create routed IPv6 connectivity.
- No routing, NAT, or bridge is created between Ethernet, Wi-Fi, and Bluetooth.

The feature is enabled by default. Control it in **Cockpit > AryaOS Site >
Ethernet without DHCP** or with:

```bash
aryaos-ipv4ll status
sudo aryaos-ipv4ll enable
sudo aryaos-ipv4ll disable
```

Enable and disable update ordinary DHCP Ethernet profiles but deliberately do
not reconnect them. The new state applies when Ethernet next activates or the
device reboots, preventing a web or SSH management session from being dropped.
Static-address profiles and the dedicated AntSDR link are never changed.
AryaOS assigns profiles without an operator-selected firewall zone to `public`.
This zone allows SSH, HTTPS, and Mesh SA over the local Ethernet address.

At boot, `aryaos-ipv4ll-apply.service` reconciles NetworkManager profiles that
were created after package installation. It immediately reapplies only changed,
active DHCP Ethernet profiles before `network-online.target`. This closes the
first-boot gap without reconnecting a live session when an operator changes the
setting later.

## Find the device without a DHCP server

The other device also needs a local `169.254.x.x` address. When both devices have one, use
`aryaos-xxxx.local` through mDNS or inspect the AryaOS/LINCOT SA beacon on
`239.2.3.1:6969`. The web portal, Cockpit, SSH, Gutcheck, and Mesh SA retain the
normal wired-LAN firewall policy.

AryaOS resolves all active physical Ethernet and Wi-Fi addresses, plus `pan0`,
into `/run/aryaos/multicast.env`. COTBridge then sends each Mesh SA event once
on every resolved link. Container bridges, VPNs, tunnels, and trusted sensor
links are excluded. When a link gains or loses an address, NetworkManager refreshes the list
and restarts the services that use it. This includes changes to local Ethernet addresses.
The resolver's idempotent oneshot has no systemd start
limit because one NetworkManager transition can legitimately emit several
dispatcher events. Losing one link does not stop the remaining outputs.

AryaOS also defines `network-online.target` as any usable NetworkManager
connection rather than waiting for every optional DHCP attempt to settle. This
keeps offline boots healthy while Ethernet continues accepting a later lease.

For an advanced fixed selection, set a comma-separated list instead of `auto`:

```ini
PYTAK_MULTICAST_LOCAL_ADDRS=10.41.0.1,169.254.28.4
```

`PYTAK_MULTICAST_LOCAL_ADDR=0.0.0.0` does not mean fanout: it lets Linux select
one route. Use the plural setting for deterministic multi-link multicast.
