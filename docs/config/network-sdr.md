# Network SDR sharing

The stock AryaOS Air image can share an RTL-SDR dongle over the network with
`rtl_tcp`. A dongle can do only one job at a time. Sharing it stops its decoder.
The stock image does not include SoapyRemote.

!!! danger "Raw SDR sharing is unauthenticated - opt-in only"
    Any client that can reach the port can tune the dongle and receive raw IQ.
    Sharing is off by default. The firewall does not open the port by default.
    Share only on a trusted network or a [VPN](../networking/vpn-tailscale.md).
    Stop sharing when you finish.

## Servers

| Server | Devices | Client connects as | Port |
|---|---|---|---|
| **rtl_tcp** | RTL-SDR only (per dongle) | `rtl_tcp` host:port (SDR#, GQRX, dump1090...) | `1234 + index` |

## Sharing a dongle

```bash
aryaos-sdr list                         # find the dongle index
sudo aryaos-sdr share 0 rtltcp          # RTL-SDR 0 over rtl_tcp on :1234
sudo aryaos-sdr share 0 off             # stop sharing (then re-apply a role to decode)
aryaos-sdr share-status                 # JSON: which share servers are running
```

Resume normal decoding after sharing with `sudo aryaos-role set <role>`.

## Opening access (deliberately)

The share ports are closed by default. To reach a share, either **bind to the VPN**:

```bash
# rtl_tcp bound to the Tailscale address only:
sudo systemctl edit aryaos-rtltcp@0     # add: [Service]\nEnvironment=AOS_RTLTCP_BIND=100.x.y.z
```

The stock image includes the `aryaos-rtltcp` firewall service definition but does
not attach it to a zone. If you need a firewall rule, use a zone limited to the
trusted clients. Do not open the service on the public zone.

## See also

- [Radios & SDRs](radios-sdr.md) - SDR serials and decoder assignment
- [VPN (Tailscale)](../networking/vpn-tailscale.md) - the recommended path for remote SDR access
