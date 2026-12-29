# Dev Pi integration tests

Reusable SSH-based checks for a lab Raspberry Pi running an AryaOS image. Use after flashing CI, syncing portal files, or cutting a release.

## Quick start

From the repository root:

```bash
./scripts/aryaos-test/run.sh
make test-dev-device
```

The default path discovers exactly one device through AryaOS Mesh SA. Select a
device or provide an explicit fallback target:

```bash
ARYAOS_DEV_DEVICE=aryaos-e406 make test-dev-device
ARYAOS_SSH=pi@10.0.0.5 ./scripts/aryaos-test/run.sh
```

For a known hardware kit, require its capabilities explicitly. This prevents a
quiet receiver from being omitted during first-boot discovery and then skipped
by the capability-aware modules:

```bash
ARYAOS_SSH=pi@10.0.0.5 ARYAOS_EXPECT_CAPABILITIES="adsb rid" \
  ARYAOS_TEST_TIER=strict ./scripts/aryaos-test/run.sh
```

Optional pre-sync:

```bash
ARYAOS_DEV_DEVICE_SYNC=1 ./scripts/test-dev-device.sh
```

This runs `sync-to-dev-pi.sh` and `sync-portal-review.sh`, then the same test runner.

## PQC release gate

Run the gate from the repository root on a local or self-hosted Linux runner.
Use Bash, Python 3, GNU coreutils, OpenSSH 10 and OpenSSL 3.5 with hybrid groups.
The gate uses a pinned SSH connection and reads the effective configuration with `sudo -S /usr/sbin/sshd -T`.

1. Flash the candidate archive on an isolated arm64 device.
2. Keep the compressed archive and its original `image-info.json`.
3. Record `artifact_sha256`, `build_id`, `image_commit` and `image_ref` in a separate JSON object during flashing.
4. Compare the measured archive SHA-256 with the release digest.
5. Use the release tag as the build ID and the full commit from the metadata.
6. Verify the SSH host key independently before using the pin file.
7. If sudo requires a password, supply it through protected standard input, never through arguments or logs.

```sh
./tools/pqc-gate.sh --host HOST --user USER --known-hosts PIN_FILE \
  --identity SSH_KEY --image-commit FULL_SHA --image-ref BUILD_REF \
  --artifact-sha256 ARCHIVE_SHA256 --build-id BUILD_ID \
  --artifact-file ARCHIVE.img.xz --image-info image-info.json \
  --flash-record flash-record.json --probe-mode exact-image
```

Only exit status zero with `RECEIPT PASS exact-image` qualifies.
The gate compares the archive, metadata, flash record and live image stamp.
It cannot attest to the flash operation itself. A pin mismatch stops the test.
The `temporary-config` mode never qualifies.

- Require `mlkem768x25519-sha256` first in the server offer, effective configuration and negotiated SSH session.
- Require TLS 1.3 with `X25519MLKEM768` on port 443 for both default and hybrid-only group offers.
- Require protocol version alerts for TLS 1.0, 1.1 and 1.2. A timeout does not count.
- Require a P-384 or P-521 EC leaf. The legacy `--strict-cert` option no longer changes the result.

Save the dated receipt and package versions with the release notes.
Test the portal and Cockpit in supported browsers, including a classical TLS 1.3 client.
After a DHCP change, wait for the next certificate timer run.
Check the new IP SAN and unchanged public key.
Check a second device for a different key.

### Outbound TAK connections

[PyTAK](https://github.com/snstac/pytak/blob/8152b9b3b5d6476ce30596f7809e73fb322d573c/src/pytak/client_functions.py#L1046-L1216)
passes a Python `PROTOCOL_TLS_CLIENT` context to `asyncio.open_connection` for CoT over TLS.
It sets ciphers but leaves group selection to system OpenSSL.
Stock Air excludes GutCheck. Where installed, [GutCheck](https://github.com/snstac/gutcheck/blob/4be7bf8bcfc404660a75c2a35cd460108d3bdee9/src/gutcheck/commands.py#L80-L127)
uses PyTAK for CoT transport. The lighttpd policy does not control outbound TLS.

An x86-64 loopback test used PyTAK 7.6.1 and OpenSSL 3.5.10 with mutual TLS.
The `openssl s_server -trace` ClientHello showed these supported groups in order:

```text
X25519MLKEM768:X25519:P-256:X448:P-384:P-521:ffdhe2048:ffdhe3072
```

The client sent key shares for X25519MLKEM768 and X25519.
The hybrid test server selected X25519MLKEM768. An X25519-only server selected X25519.
These results do not establish the group for a field peer.

For each TAK peer, check the server TLS log during a PyTAK connection.
Record the negotiated version and group.
Record classical-only TAK servers and external Java endpoints as exceptions.
If the server lacks evidence, record the result as unknown.

## Current lab fleet

Use the capability profile only when it adds hardware-specific checks. The
default profile already follows `ARYAOS_CAPABILITIES` for ADSBee and DroneScout
nodes. The `uas` profile additionally requires AntSDR Ethernet and is therefore
wrong for an ADSBee plus DS110 box.

```bash
# AryaAir: ADSBee, DroneScout, and GNSS
ARYAOS_SSH=pi@192.168.0.45 ARYAOS_TEST_PROFILE=air \
  ARYAOS_TEST_TIER=strict \
  ./scripts/aryaos-test/run.sh
ARYAOS_SSH=pi@192.168.0.199 ARYAOS_TEST_PROFILE=air \
  ARYAOS_TEST_TIER=strict \
  ./scripts/aryaos-test/run.sh

```

The `air` profile requires `adsb` and `rid`. It tests ADSBee and DroneScout without running AntSDR checks.

For an unattended fleet soak, first populate the dedicated known-hosts file,
then run the sampler. Raw JSONL is the source of truth. Regenerate summaries
from it when analysis changes.

```bash
ssh-keyscan -H 192.168.0.44 192.168.0.45 192.168.0.149 192.168.0.199 \
  > /tmp/aryaos-burnin-known-hosts
./scripts/aryaos-burnin.py \
  --hosts 192.168.0.44 192.168.0.45 192.168.0.149 192.168.0.199 \
  --duration-hours 8 --interval 60 --enforce-acceptance
```

If the image lacks the lab key, read the password from an environment variable.
The sampler does not store the password in its arguments or artifacts.

```bash
read -r -s ARYAOS_BURNIN_PASSWORD
export ARYAOS_BURNIN_PASSWORD
./scripts/aryaos-burnin.py \
  --hosts 192.168.0.85 --password-env ARYAOS_BURNIN_PASSWORD \
  --duration-hours 8 --interval 60 --min-gnss-3d-ratio 0.95 \
  --enforce-acceptance
unset ARYAOS_BURNIN_PASSWORD
```

The generated `summary.json` reports service state counts, automatic restart ranges, boot IDs,
filesystem alerts, and per-gateway `gateway_activity`. Gateway activity includes observed samples,
total counter growth, counter resets, the last counters, and the range of CoT write errors. Positive
receive and emit growth with a zero write-error range proves that the live hardware path generated
data during the sampled window. A counter reset is not by itself an automatic service crash.
Correlate it with systemd `NRestarts`, the journal event cursor. The sudo audit record to
distinguish a controlled package or operator restart from an unexplained failure. Completed systemd
completed systemd oneshots are not reported as service drops. Samples also carry the resilient clock
decision from `/run/aryaos/time-status.json`. The raw burn-in record shows peer NTP, holdover, and
degraded operation.
GNSS summaries contain fix health and satellite counts. They never contain coordinates.

The release gate rejects probe failures, service drops, restart growth,
reboots, USB changes, filesystem alerts, throttling, and gateway write errors.
It also rejects network errors, excessive temperatures, high disk use, and
excessive memory growth.

When sampler analysis changes after a long run, keep the raw JSONL and
regenerate the summary from it:

```bash
python3 scripts/aryaos-burnin.py \
  --summarize-existing .aryaos-burnin/<run>/samples.jsonl \
  --summary-output .aryaos-burnin/<run>/summary.json \
  --enforce-acceptance
```

## Lifecycle HIL

The lifecycle runner creates both backup forms and verifies a restore sentinel.
It encrypts off-device full backups and can test enrollment through stdin. It
scans support bundles for credentials and restores the prior TAK state. The
restore digest covers `/etc/aryaos`, COTBridge, and `/etc/default/*cot*`.
It excludes only `/etc/aryaos/.capabilities-autodetect-tries`: first boot can
advance this runtime retry counter after the restore reboot. Backups still
carry it so a restore preserves the remaining detection retry budget. The
runner does not delete or reset it, and every other scoped file remains in
the digest. It can factory-reset one designated lab device while retaining
its network:

```bash
# Paste the one-time URL when prompted by `read -s`; it is not echoed.
read -r -s ENROLLMENT_URL
printf '%s\n' "${ENROLLMENT_URL}" | ./scripts/aryaos-lifecycle-hil.sh \
  --hosts 192.168.0.44 192.168.0.45 192.168.0.149 192.168.0.199 \
  --enroll-stdin --factory-reset 192.168.0.45
unset ENROLLMENT_URL
```

This is destructive lab testing. Do not select a factory-reset host without a
known network path and working lab-key access. The runner intentionally does
not expose or exercise `aryaos-zeroize`.

## SSH authentication

Same order as [dev-pi.md](dev-pi.md) and [scripts/sync-to-dev-pi.sh](https://github.com/snstac/aryaos/blob/main/scripts/sync-to-dev-pi.sh):

1. Normal **`ssh`** (agent / `~/.ssh/config`)
2. Repo dev key **`shared_files/aryaos/ssh/aryaos-dev-lab`**
3. **`ARYAOS_DEV_DEVICE_PASSWORD`** or gitignored **`scripts/.dev-pi-creds.local`** with **`sshpass`**

Release images intentionally omit the lab key and passwordless-sudo grant. If password
authentication is selected, the runner sends the password to `sudo -S -v` over SSH stdin (never in
argv). Verifies that the resulting global timestamp supports the suite's existing `sudo -n` checks.
An explicitly exported `ARYAOS_DEV_DEVICE_PASSWORD` takes precedence over the fallback credentials
file.

## Layout

```
scripts/aryaos-test/
  run.sh              # entry: SSH, stage files on Pi, run modules
  lib.sh              # ok / fail / warn / skip counters
  expectations.yml    # expected units, paths, gateway IDs
  validate_portal.py  # portal JSON schema (stdlib Python 3)
  tests/
    01-services.sh    # systemd active / TAK gateway units
    02-config.sh      # aryaos-config, cotbridge, adsbcot, readsb
    03-adsb.sh        # readsb SDR flags, aircraft.json
    04-portal.sh      # HTTPS/HTTP CGI + validate_portal.py
    05-packages.sh    # overlay package, calfire tiles
    06-optional-uas.sh # docker, MQTT, Bluetooth and UAS role checks
    07-antsdr.sh       # UAS-profile AntSDR Ethernet/feed health
    08-tak-dp.sh       # authenticated TAK data-package import boundary
    09-security.sh     # firewall, SSH, updates, swap, sudo log headroom, TLS
    10-storage.sh      # root/FAT symptoms, SD identity, cmdline, boot artifacts
    11-wifi-rid.sh     # enabled Wi-Fi RID adapter/service/data-path health
    15-lifecycle.sh    # installed helpers, backup inventory/modes, redaction guard
```

Expectations live in **`expectations.yml`**. Update that file when image defaults change.

## Tiers

| Tier | Behavior |
|------|----------|
| **default** | Hard fail on core services, config parity, portal JSON, readsb SDR build, unified ADS-B path |
| **strict** | Reserved for future stricter checks (`ARYAOS_TEST_TIER=strict`) |
| **minimal** | Reserved for smoke-only runs (`ARYAOS_TEST_TIER=minimal`) |

### Hard fail (exit 1)

- SSH unreachable
- Any capability named by `ARYAOS_EXPECT_CAPABILITIES` is not enabled
- Core units: `readsb`, `adsbcot`, `lighttpd`, `gpsd`
- Check `cotbridge`, `lincot`, `adsbcot`, and the supported `dronecot-*` instances.
- Config: `COT_URL=udp+wo://127.0.0.1:28087`, adsbcot `FEED_URL`, cotbridge ingress (when present)
- readsb `--help` includes RTL-SDR, SoapySDR, HackRF
- `/run/adsb/aircraft.json` exists and is valid JSON
- Portal CGI returns HTTP 200 JSON with required keys and gateway IDs
- Sudo I/O audit history is bounded to 128 sessions and `/var/log` is below 95%
- Install media has a valid manufacturer identity. The boot command line is
  printable and names the mounted root PARTUUID. model-specific kernel and
  initramfs files are present and plausibly sized

### Warn / skip (exit 0)

- Empty `aircraft.json` (no ADS-B traffic)
- Inactive optional TAK gateways
- CalFire tiles still present (until removal lands on main)
- GNSS fix quality, DroneScout/docker/MQTT, Bluetooth `hci0`

## Output

Each module prints lines like:

```
OK   readsb active
WARN aircraft.json empty (no ADS-B traffic)
FAIL adsbcot FEED_URL
---
passed=18 failed=1 warned=3 skipped=2
```

The runner exits **1** if any module reports failures. **0** if only warnings/skips.

## Related docs

- [dev-pi.md](dev-pi.md) - lab Pi setup, sync, portal deploy
- [portal.md](portal.md) - portal JSON schema and TAK gateway list
- [AGENTS.md](https://github.com/snstac/aryaos/blob/main/AGENTS.md) - agent workflow after portal or image changes
