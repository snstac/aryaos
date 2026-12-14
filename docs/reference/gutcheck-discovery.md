# GutCheck Discovery v1

This is the discovery protocol for devices on the same local network. Its layered shape is informed
by military service-discovery requirements. This includes the kinds of capabilities described around
NATO/STANAG 4817. But version 1 is an AryaOS protocol and makes **no STANAG conformance claim**.

## Identity document

`GET /.well-known/gutcheck` is unauthenticated and returns only:

- schema and protocol version.
- a stable opaque UUID derived from (but not revealing) the machine ID.
- product name, hostname, and `.local` FQDN.
- discovery, landing-page, and admin service URLs.

It deliberately excludes location, health, roles, sensor capabilities,
interface inventory, credentials, and TAK destinations. GutCheck's operational
API on port 8181 remains bearer-token protected.

## Transports

| Transport | Contract | Purpose |
| --- | --- | --- |
| CoT | Site output, `<detail><__aryaos>` | Position. Rich detail requires a designated TAK destination. |
| DNS-SD | `_aryaos._tcp.local.`, mDNS UDP 5353 | Browse identity and HTTPS service location. |
| SSDP | `urn:snstac-com:service:gutcheck:1`, UDP 1900 | Broad L2 identity discovery and active search. |

SSDP responses are rate-limited per source. Parsers reject oversized,
ambiguous, duplicate-header, and malformed datagrams. CoT XML rejects DTD and
entity declarations before parsing.

Discovery is off by default. Enable it only on trusted links. The CoT output
follows the separate COTBridge site route. Rich capability and health detail
is off unless that route reaches a designated TAK destination.
When enabled, DNS-SD and SSDP use the trusted local interfaces.
On a wired network without a DHCP server, [Ethernet without DHCP](../networking/manet-ipv4ll.md)
provides the address needed to join multicast groups.

## Source precedence

The same opaque discovery ID joins CoT, DNS-SD, and SSDP observations into one
node. DNS-SD/SSDP can refresh network presence and service URLs, but can not
refresh or replace CoT-derived health and position. GutCheck owns the one
AryaOS position marker. It does not send a second discovery marker.
