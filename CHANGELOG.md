# Changelog

## [Unreleased]
- **Portal v2: AUTHORIZED USE ONLY banner now renders above everything else,
  and the TAK output destination is a chip, not a standalone box.** The
  legal/warning banner used to sit inside the tile deck, below the TAK
  target box, so it rendered after the app bar and switch-view strip. It is
  now the first element on the page. The standalone "TAK target: ..." box
  is replaced by a TAK OUTPUT chip in the same Sensors & Gateways grid as
  AIRCRAFT/UAS/SENSORS (icon, label, destination name + URL as status
  text), reading only public Mesh target information from `cot_target`.
  The `cot_target_state` discriminator distinguishes an unset lane
  (amber "NOT CONFIGURED") from an enabled, nonpublic destination
  (neutral "TARGET NOT SHOWN") without exposing its URL. A legacy status
  response without this field reads "NO PUBLIC TARGET", not an assumed
  disabled lane.
- **adsbcot now actually reads the AryaOS site config (`SENSOR_BEACON=0` by
  default), closing a Null Island beacon gap.** adsbcot's own sensor
  heartbeat falls back to `SENSOR_LAT`/`SENSOR_LON` (default `0.0`/`0.0`,
  i.e. Null Island) whenever gpsd has no fix, and only a config key the
  image never actually wired up — `SENSOR_BEACON=0` — suppresses that
  heartbeat entirely. The three places that used to patch this in were all
  a sed/`lineinfile` edit of the dpkg-owned `/lib/systemd/system/adsbcot.service`
  (the pi-gen chroot script, and two Ansible tasks that additionally ran
  *before* the adsbcot package was even installed), so none of them
  reliably held across an adsbcot package install/upgrade. adsbcot now gets
  an `/etc/systemd/system/adsbcot.service.d/aryaos-config.conf` drop-in
  instead — the same upgrade-safe mechanism already used for
  lincot/cotbridge/sikw00fcot — wired into the overlay `.deb`, the pi-gen
  image build, and the Ansible live-apply role. `verify-image.sh` and the
  bench HIL now check that the unit is actually wired to the site config,
  not just that the config file's default looks right.
- Add `aryaos-state` read-only CLI and state contracts for safe mode, radio silence, and Zeroize.
- **New `manned`/`unmanned` role presets; `air` redefined as their union.**
  `manned` (`adsb`) and `unmanned` (`dji rid`) are now first-class presets
  alongside the existing `multi`/`cuas`/etc., and `air` is computed as their
  union instead of a separately-maintained fixed string. This grows `air`
  from `adsb rid` to `adsb dji rid` — DJI DroneID detection is now part of
  the air picture by default, matching what `multi` and `cuas` already
  enable unconditionally. This only takes effect on a deliberate
  `aryaos-role set air` / Cockpit "Apply role"; boot, safe-mode-exit, and
  the postinst upgrade path re-apply the stored `ARYAOS_CAPABILITIES`
  string verbatim and do not pick up the new preset by themselves.
- **Postinst's legacy `air`/`cuas`/`multi` migration no longer re-derives a
  preset's capabilities at upgrade time.** This one-time migration (for
  boxes still carrying a pre-DroneScout `ARYAOS_ROLE`/`ARYAOS_CAPABILITIES`
  marker) used to call `aryaos-role set <role>`, which resolves a role name
  through `role_caps()` *at the moment the package upgrade runs* — so the
  `air` growth above would have silently reached any such box on its next
  routine `apt` upgrade, with no operator action, the same bug class fixed
  in v2.4.3's safe-mode-exit entry. It now applies a frozen literal
  capability string for each arm. Later changes to role presets do not
  change what the older migration applies.
- **Portal status no longer reports hardware-absent sensors as "down".**
  `/cgi-bin/aryaos-portal-status` classified an enabled unit that is
  cleanly inactive via its `ExecCondition` hardware guard (no AntSDR for
  `dronecot-dji`, no serial receiver for `dronecot-dronescout` — the same
  condition `aryaos-health` reports as `"unavailable"`) the same as a
  genuinely failed unit: `"down"`. With `air` now enabling `dji`
  unconditionally, every air box without an AntSDR attached showed a false
  DOWN sub-item and a DEGRADED aggregate "UAS" tile. The CGI now reports
  `"unavailable"` for that condition, and the v2 dashboard's UAS tile
  aggregate ignores absent/unavailable members, so a DroneScout receiver
  that is up alongside hardware that was never attached reads ACTIVE.


## v2.4.3 — 2026-09-22

Field-hardening release from a DragonEgg (LimeSDR Mini v2 + GPS) in-service run
on `aryaos-a29c`. All four issues were found on live hardware and confirmed in
the source; each ships with a regression test that fails against 2.4.2.

### Fixed

- **SDR-backed AIS no longer auto-applies.** `aryaos-capability-scan` marked
  `ais` available from a bare SDR with no `manual_only`, so a box with one
  LimeSDR and no AIS receiver latched `ARYAOS_CAPABILITIES="ais"` at first boot
  and ran `aiscot` against a radio pointed at nothing. The contention loop that
  should have demoted it skips any capability whose `auto_apply` is already
  false, and `adsb` is `manual_only` on a non-RTL SDR — so the higher-priority
  entry was passed over and `ais` was never demoted. Once `aiscot` was running,
  the "already running implies available" rule re-confirmed the mistake on every
  later scan. A dedicated NMEA/dAISy receiver still auto-applies, unchanged.
- **Exiting safe mode no longer re-tasks the box.** `aryaos-safe-mode off` read
  the legacy `ARYAOS_ROLE` and defaulted an empty value to `multi`. Capability
  sets with no legacy preset, such as `ble-rid`, persist `ARYAOS_ROLE=""`, so
  clearing safe mode ran `aryaos-role set multi`, replacing the active capability set
  and starting `readsb` on an SDR it cannot drive. Safe mode now restores the
  capability set verbatim, preserves an intentionally empty set, and falls back
  to the legacy role only for configs predating capabilities.
- **Safe mode now gates every sensor unit it stops.**
- **`aryaos-config-backup --no-secrets` no longer ships the Wi-Fi hotspot
  passphrase.** `/etc/comitup.conf` is ordinary config apart from one key, so it
  was archived verbatim including `ap_password` in cleartext. The key is now
  redacted while the rest of the file is preserved. The passphrase only appears
  once an operator sets a hotspot password — which the "Secure the device"
  checklist instructs — so only correctly-hardened boxes were affected.
  `aryaos-support-bundle` was never affected.

### Added

- `scripts/test_safe_mode.py` and `scripts/test_config_backup.py`; AIS coverage
  in `scripts/test_capability_scan.py`.
- `scripts/verify-image.sh` asserts the safe-mode gate across all sensor units,
  capability-restoring safe-mode exit, `manual_only` SDR-backed AIS, and
  hotspot-passphrase redaction.

## AryaOS 2 / v2.1.19 — 2026-08-16

AryaOS 2 is a complete rewrite of the April 2024 AryaOS 1.0 image. See the
[launch announcement](docs/launch/aos2/announcement.md),
[complete v1 comparison](docs/launch/aos2/feature-matrix.md), and
[migration FAQ](docs/launch/aos2/faq.md).

### Added

- Conservative first-boot capability discovery, signal-level capability state,
  and air, maritime, C-UAS, multi-sensor, and relay roles.
- ADSBee and SoapySDR receiver support; Wi-Fi and Bluetooth Remote ID;
  DroneScout, DJI DroneID, SiK/MAVLink, and offline APRS paths.
- GDLCOT output for ForeFlight and other GDL90 electronic flight bags.
- COTBridge as the local CoT hub, with structured ingress/egress lanes, a
  validated Cockpit editor, local recording, and normalized runtime health.
- Authenticated TAK data-package import and one-time `tak://` enrollment that
  install shared TLS credentials and configure the COTBridge output lane.
- GPSCOT network position, LINCOT host health/capability beacons, Mesh SA
  neighbor discovery, and GNSS/PPS-disciplined network time.
- HTTPS field command deck and Cockpit controls for device roles, gateways,
  TAK, TLS, radios, hotspot security, Tailscale, radio silence, updates, diagnostics,
  backups, reset, and zeroize.
- Local-only Bluetooth PAN, onboarding-network isolation, persistent radio
  silence, spectrum survey/ZMeta output, SDR retasking, and opt-in rtl_tcp,
  SoapyRemote, and SpyServer sharing.
- One-click updates, redacted support bundles, full/no-secrets configuration
  backup and restore, factory reset, best-effort zeroize, and local CoT
  recording/query/export/purge.
- Brownout/crash-loop safe mode, zram swap, RAM-backed volatile logs, fstrim,
  NVMe guidance, local documentation, and release-image self-download.
- SPDX and CycloneDX SBOMs, signed package delivery, mounted-image verification,
  strict hardware integration tests, lifecycle gates, and burn-in evaluation.

### Changed

- Rebuilt the image on Debian Trixie using pi-gen and shared Ansible roles.
- Optional sensors now ship disabled and start only after deliberate role or
  capability selection; the CoT/GNSS core remains available.
- Local gateways write to the private COTBridge bus. The `site-output` lane owns
  the external Mesh SA or TAK Server destination.
- Cockpit is the administration surface. Node-RED remains optional automation,
  runs unprivileged with empty default flows, binds to loopback, and is exposed
  through HTTPS.
- Tailscale replaces ZeroTier for optional remote access.
- Runtime/package names use COTBridge, GPSCOT, and GDLCOT without legacy service
  aliases.
- Packages install and update from the signed Sensors & Signals apt repository;
  the `aryaos-overlay` package is also attached to image releases.

### Security

- Added a firewalld inbound allowlist, isolated onboarding zones, fail2ban,
  hardened SSH and sysctl settings, and daily Debian security upgrades.
- Release images contain no lab SSH key or lab sudo grant, prohibit root SSH,
  and expire the bootstrap password at first login.
- Each device generates unique web TLS material; TAK keys are protected from
  Node-RED and other unrelated service accounts.
- TAK package import requires authentication; XML parsing is bounded against
  entity-expansion denial of service; the neighbor parser is sandboxed.
- Zeroize removes the active site/COTBridge target and TLS material, replaces
  and expires the `pi` password, locks other local login accounts and root,
  removes authorized keys and shell histories, and restores packaged defaults.
- Restore regenerates missing per-device web TLS material before restarting the
  portal.

### Removed

- Bundled CloudTAK. Use Mesh SA or connect AryaOS to an existing TAK Server.
- Private dhbridge and kraktak components from public builds. The local
  Bluetooth PAN phone-to-box link remains.
- Node-RED's role as the system configuration path and its default demo flows.

### Migration

- AryaOS 1 devices require a fresh flash; an in-place Bookworm-to-Trixie upgrade
  is not supported.
- Preserve authorized TAK credentials, custom Node-RED flows, radio tuning, and
  site settings before replacing the v1 card, then import or recreate them in
  AOS2.
- The downloadable image remains arm64. A dedicated amd64 image is not included.

### Validation

- Overlay `aryaos-overlay_2.1.19_all.deb` passed all 165 local unit tests, shell
  checks, Ansible syntax checks, and strict HIL on four sensor nodes.
- A 5,000-event-per-node paced test ran at approximately 675 events per second
  with zero COTBridge write errors. Extended fleet sampling recorded no probe
  failures, failed units, throttling, or automatic core-service restart growth.

These figures describe the release test fleet, not guaranteed performance or
RF range for every deployment. Zeroize is best-effort on wear-leveled flash and
is not guaranteed forensic erasure.

## AryaOS 1.0.0

Rename of AirTAK OS to AryaOS.

Includes:
* ADS-B Gateway
* AIS Gateway
* Remote ID Gateway

## AirTAK OS R03

- Fixes #38: Upgraded to Debian bookworm.
- Fixes #37: Replace broken comitup/python-networkmanager dependency.
- Fixes #36: Bundle TFR2COT Node-RED Nodes.
- Fixes #34: Add PAR Sit(x) support.
- Fixes #33: COT_URL not updated from web UI.
- Fixes #32: Show AirTAK's IP in Dashboard.
- Fixes #26: Show WiFi QR-Code in Web Dashboard.
- Fixes #22: Set static position.

## AirTAK OS R02

- Fixes #3: Added Web dashboard to monitor, configure & control AirTAK.
- Fixes #2: Fixed bad dump978 config.
- Fixes #4: Added ability to enable, disable & reset WiFi.
- Built mkdocs based documentation site: https://airtak.readthedocs.io/
- Replaced wifi-connect with comitup for managing WiFi Hotspot.
- Default WiFi network has changed to 10.41.0.1/24
- Rewrote AirTAK web page in UIkit.

## AirTAK OS R01

Initial Release
