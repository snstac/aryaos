# Factory reset

A **factory reset** restores selected defaults and clears device identity without re-flashing the
media. Use it to recover from a configuration problem or prepare a box for reuse.
It does not return the box to the state of a fresh image.

!!! info "This is not a secure wipe"
    Factory reset restores settings and clears identity. Neither factory reset nor
    [Zeroize](./zeroize.md) guarantees secure erasure. Do not rely on either before
    the media leaves your control. Follow your organization's approved procedure
    if it requires media sanitization.

## What it does - and does not

=== "What it clears"

    - **Site config** - restores `/etc/aryaos/aryaos-config.txt` and
      `/etc/cotbridge.ini` from the packaged defaults in
      `/usr/share/aryaos/defaults`. It resets `issue`, `issue.net`, and `motd`.
    - **Bundled defaults** - restores `/etc/default/gpsd` and `/etc/default/dronecot-dji`
      when their bundled default files are present. This happens before the
      package step, even when the box is offline.
    - **Gateway package defaults** - restores `adsbcot`, `dronecot`,
      `gutcheck`, and `cotbridge` from packaged bytes bundled in the image. It then creates a new GutCheck web token.
      This works offline and applies to every role. The helper checks each
      installed package version and bundled checksum before it copies files.
      If the bundle does not match, an online reset tries to reinstall the current versions.
      It removes only those four managed conffiles before reinstalling them.
      A failed reinstall restores the previous files and attempts pending dpkg
      configuration. Offline mismatches and failed byte checks stop the reset
      with a warning and nonzero status. Unrelated settings remain unchanged.
    - **Operator-uploaded TAK certificates** - deletes the files under
      `/etc/aryaos/tls`, `/etc/cotbridge/tls`, and the per-gateway `tls`
      directories (the directories themselves are kept).
    - **Device identity** - removes the machine-id and first-boot markers.
      If first-boot setup runs, it regenerates the
      [`DEVICE_SUFFIX`](../reference/glossary.md#device_suffix), hostname, and
      per-device web TLS certificate. It expires the default login password again.
    - **Sensor role state** - stops and disables the old sensor pipelines,
      clears the hardware-autodetection marker, and lets first boot
      protocol-probe attached hardware again before enabling its capabilities.
    - **Crash-guard state** - clears any sticky safe-mode latch and short-boot
      counter, then restores USB power. The intentional reset reboot therefore
      cannot be mistaken for a brownout crash loop.
    - **Local state** - drops update, support-bundle, and config-backup state
      JSON that referenced the old identity.

=== "What it keeps"

    - **The OS and all installed packages** - nothing is uninstalled or
      re-flashed.
    - **The network connection, by default** - saved Wi-Fi/NetworkManager
      connections and the onboarding hotspot password are **preserved** unless
      You pass `--wipe-network`, so a remote box is not stranded off the network
      after a reset. (The AntSDR point-to-point link is always kept.)

Factory reset clears the first-boot markers and requests a restart unless you pass `--no-reboot`.
If first-boot setup runs, it regenerates device identity and the web TLS certificate.
First-boot setup also checks attached sensors and configures their transports.

## When to use it

- Re-issuing a unit to a new operator or a new mission.
- Recovering from a configuration you cannot unwind by hand.
- Clearing a lab/test box back to a known baseline.

!!! warning "Back up first"
    A factory reset overwrites your site config and deletes uploaded TAK
    certs. If there's any chance you will want the current setup again - or want
    to move it to a replacement box - make a
    [backup](./backup-restore.md) first.

## How to run it

=== "In Cockpit (recommended)"

    1. Open **Cockpit > AryaOS Site > Factory reset**.
    2. Read the confirmation, which lists what will be cleared, and confirm.
    3. The card requests the reset service (`--service`). The reset requests a restart for first-boot setup.

=== "From the shell"

    ```bash
    sudo aryaos-factory-reset                  # keep network; prompt to confirm
    sudo aryaos-factory-reset --wipe-network   # ALSO remove saved Wi-Fi + hotspot password
    sudo aryaos-factory-reset --no-reboot      # do the reset but stay up (testing)
    ```

    Interactively, the command lists what it will clear and requires you to
    **type the hostname** to proceed:

    ```text
    Type the hostname (aryaos-1a2b) to proceed:
    ```

    | Flag | Effect |
    | --- | --- |
    | *(none)* | Reset config + identity, **keep** the network, prompt, then reboot. |
    | `--wipe-network` | Also remove saved Wi-Fi/NetworkManager connections and the hotspot password (box reverts to open onboarding). |
    | `--service` | Non-interactive (used by the Cockpit card, which already confirmed). |
    | `--no-reboot` | Do the reset but do not reboot - for testing. |

## Factory reset vs. Zeroize

Factory reset restores selected defaults for reuse. Zeroize targets additional
files and credentials. Neither action guarantees first-boot setup will succeed.

| | Factory reset | [Zeroize](./zeroize.md) |
| --- | --- | --- |
| **Goal** | Restore selected defaults for reuse | Attempt to delete selected files and credentials |
| **Config & identity** | Restores defaults and clears identity | Targets site settings and identity files |
| **Certs & keys** | Targets uploaded TAK certificates | Targets selected certificates, keys, and local login credentials |
| **Logs / tracks / history** | Targets recorded COTBridge tracks | Targets selected logs, tracks, and shell history |
| **Network** | Keeps saved networks by default | Targets saved connections and the hotspot password unless it retains network settings. Saved passwords can remain. |
| **Secure erase guaranteed?** | No | No. Flash media can retain old data. |

Zeroize cannot be undone. Data and credentials can remain even with the default settings.

## Related

<div class="grid cards" markdown>

- :material-content-save: **Back up & restore** - snapshot config before you reset. [Back up & restore](./backup-restore.md)
- :material-nuke: **Zeroize** - attempts to remove selected data and credentials. It does not guarantee secure erasure. [Zeroize](./zeroize.md)
- :material-console: **CLI helpers** - the full `aryaos-factory-reset` reference. [CLI helpers](../reference/cli-helpers.md#aryaos-factory-reset)
- :material-restart: **First boot** - what the box does when it comes back up. [First boot & first login](../get-started/first-boot.md)

</div>
