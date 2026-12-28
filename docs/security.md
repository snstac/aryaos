# Security posture

AryaOS devices are field appliances. An operator wearing gloves must be able
to administer them through Cockpit. They must survive hostile LANs and support
recovery without key material. The hardening below reflects those
trade-offs. Everything ships in both dev/lab and release images - the two
flavors differ only in *access* (lab SSH key, passwordless sudo, password
expiry), never in posture.

## Access

- **Authorized-use notices** are shown before authentication over SSH
  (`/etc/issue.net`), on local consoles (`/etc/issue`), after login
  (`/etc/motd`), and persistently on the HTTPS landing page. The notice states
  that access is restricted and activity can be monitored, recorded, and
  audited. This is CMMC-aligned preparatory language, not a claim that a
  particular deployment is CMMC certified or compliant.
- **Default password** (`pi` / published) is force-expired at first login on
  release images (`chage -d 0`, `aryaos-firstboot.sh`).
- **sshd** (`/etc/ssh/sshd_config.d/50-aryaos.conf`): root login disabled,
  empty passwords disabled, `MaxAuthTries 4`, `LoginGraceTime 30`, no X11
  forwarding. Password authentication stays **enabled** by design - field
  operators can have no keys. See the default-password expiry above.
- **fail2ban** (`/etc/fail2ban/jail.d/aryaos.local`): sshd jail, systemd
  backend, 15 min bans.
- **sudo** is fully logged (JSON I/O logging, `/etc/sudoers.d/aryaos`). No
  NOPASSWD on release images (asserted by `scripts/verify-image.sh`).

## Network

- **firewalld** is enabled with separate default and hotspot zones. The default
  zone (`/etc/firewalld/zones/public.xml`) permits SSH, HTTP/HTTPS, mDNS,
  DHCP/DNS, Mesh SA (`6969/udp`), and NTP. The `aryaos-hotspot` zone permits
  onboarding (`9080/tcp`) and web admin, but not inbound SSH or Mesh SA. Custom service
  definitions live in `/etc/firewalld/services/aryaos-*.xml`.
- Operators manage the firewall in **Cockpit > Networking > Firewall** (no
  shell needed).
- The AntSDR point-to-point link (`eth1`, `aryaos-antsdr.nmconnection`) is in
  the **trusted** zone. This lets the sensor reach the `dronecot-dji` listener.
- Docker is installed but disabled on a stock Air image. Operator-enabled containers can publish ports through Docker's own firewall rules.
- **cockpit-ws** binds loopback only. Lighttpd terminates TLS on `:443` and
  proxies `/admin`.
- **sysctl** (`/etc/sysctl.d/90-aryaos-hardening.conf`): no ICMP redirects,
  no source routing, loose RPF (multi-homed + multicast), syncookies, kptr/
  dmesg restricted, unprivileged eBPF off.

## TLS keys

- pi-gen deletes SSH host keys at image build. They regenerate per device on
  first boot.
- The web (portal/Cockpit) TLS key is **generated per device** by
  `aryaos-web-tls-init.service` after the clock is ready (marker
  `/etc/aryaos/.web-tls-regenerated`) - published images no longer share one
  snakeoil key across the fleet.
- Site TAK TLS material lives in `/etc/aryaos/tls` (`root:tak-certs`, key
  `0640`, dir `0750`). The Node-RED user owns only the site config file, not
  the TLS directory.

## Updates

- **Debian security fixes install automatically** every day
  (`unattended-upgrades`, `/etc/apt/apt.conf.d/52unattended-upgrades-aryaos`).
  No automatic reboots. The snstac sensor stack is *not* auto-upgraded -
  restarting sensors mid-operation is an operator decision.
- **One-click updates**: Cockpit > AryaOS Site > *Software updates* checks
  and installs everything (sensor stack included) from the signed
  [snstac apt repository](https://snstac.github.io/packages). The backend is
  `/usr/local/sbin/aryaos-update` (`check|apply|status`) run under
  `aryaos-update.service`, so an upgrade survives a closed browser session.
  `readsb` stays on `apt-mark hold` and is reported as held.
- Per-package operations: Cockpit > Software updates (PackageKit).

## Node-RED admin password

Node-RED is disabled on a new image. Release first boot attempts to replace the packaged password with a random one.
The editor can run arbitrary code as the `node-red` user. **Set an operator-known password before enabling it**. Cockpit > AryaOS Site > *Node-RED admin password* does
this in the browser. The backend is
`/usr/local/sbin/aryaos-set-nodered-password` (reads the new password on
stdin, bcrypt-hashes it with Node-RED's bundled bcryptjs, rewrites the
`adminAuth` and `httpNodeAuth` entries in `settings.js`, restarts Node-RED).

## Support bundles

Cockpit > AryaOS Site > *Support bundle* generates a downloadable diagnostics
tarball via `/usr/local/sbin/aryaos-support-bundle`: system/package/service
state, capped journals, network and firewall state, and sensor-gateway
configs. The helper redacts matching values in copied config files, but does not
apply that redactor to journals and command output. Review a bundle before sharing it.
It does not copy `/etc/aryaos/tls` directly. Bundles land in
`/var/lib/aryaos/support/` (`0600`, three newest kept).

## Decommissioning

AryaOS provides two options to remove selected settings or data.
If you need the configuration, **[back it up](operations/backup-restore.md)
first**. Store full backups securely because they contain private keys and Wi-Fi PSKs.

- **[Factory reset](operations/factory-reset.md)**
  (`/usr/local/sbin/aryaos-factory-reset`) - restores config to packaged
  defaults, deletes uploaded TAK certs, clears device identity so first boot
  re-runs, and reboots. Keeps the OS, packages, and (by default) the network.
  This is for **re-use**. It does **not** securely erase anything.
- **[Zeroize](operations/zeroize.md)** (`/usr/local/sbin/aryaos-zeroize`) attempts
  to delete selected files and credentials and clear device identity. You
  cannot undo it. If you keep saved networks, saved passwords can remain.
  Even with the default settings, other data or credentials can remain.

!!! danger "No guarantee of secure erasure"
    Flash media can retain old data. Do not rely on factory reset or Zeroize
    alone before the media leaves your control. If your organization requires
    media sanitization, follow its approved procedure.

## Enforcement

`scripts/verify-image.sh` loop-mounts every built image and asserts this
contract (packages, config files, enabled units, lab/release access split)
before CI publishes anything. Runtime checks live in
`scripts/aryaos-test/tests/09-security.sh` and run against a live unit via
`ARYAOS_SSH=pi@<host> ./scripts/aryaos-test/run.sh`.
