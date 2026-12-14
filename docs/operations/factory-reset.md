# Factory reset

A **factory reset** restores selected defaults and clears device identity. It does not write a new image.
Use a factory reset to recover from a configuration problem or to prepare a device for reuse.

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
    - **Bundled defaults** - restores `/etc/default/gpsd` and `/etc/default/dronecot-dji` when their bundled files exist.
    - **Gateway defaults** - restores the managed `adsbcot`, `dronecot`, `gutcheck`, and `cotbridge` files from verified, version-matched bundled package bytes.
      It creates a new GutCheck web token. This works offline for every role.
      If the bundle does not match, an online reset tries a current-version reinstall.
      It removes only the four managed conffiles first. A failed reinstall restores the previous files.
      It also attempts pending package configuration.
      A failed byte check stops the reset with a nonzero status. Unrelated settings remain unchanged.
    - **Operator-uploaded TAK certificates** - deletes the files under
      `/etc/aryaos/tls`, `/etc/cotbridge/tls`, and the per-gateway `tls`
      directories (the directories themselves are kept).
    - **Device identity** - removes the machine-id and first-boot markers.
      If first-boot setup runs, it regenerates the
      [`DEVICE_SUFFIX`](../reference/glossary.md#device_suffix), hostname, and
      per-device web TLS certificate. It can require a password change at the next login.
    - **Sensor settings** - stops and disables the previous sensor services.
      It clears the automatic detection marker and retry counter. After restart, first boot scans attached hardware.
      The scan can repeat three times before it writes detected capabilities to `ARYAOS_CAPABILITIES`.
      If every scan is empty, first boot can retry on the next two starts.
      Detection can miss attached hardware. Check the configured capabilities after startup.
    - **Safe-mode state** - attempts to clear safe mode and its boot counter.
      It also attempts to restore USB power.
    - **Local state** - drops update, support-bundle, and config-backup state
      JSON that referenced the old identity.

=== "What it keeps"

    - **The operating system and installed packages** - the reset does not write a new image.
      It can reinstall selected packages to restore their defaults.
    - **Saved networks by default** - the reset normally keeps saved connections and the hotspot password.
      Keeping these settings does not guarantee access after the reset.
      The network removal option leaves the AntSDR connection file in place.

Factory reset clears the first-boot markers and requests a restart unless you pass `--no-reboot`.
If first-boot setup runs, it regenerates device identity and the web TLS certificate.
First-boot setup also checks attached sensors and configures their transports.

## When to use it

- To prepare a device for reuse under your control.
- To recover from a configuration problem that you cannot correct by changing settings.

!!! caution "Data loss and loss of access"
    If you must keep the current configuration, save a [backup](./backup-restore.md) on a different device before the reset.
    A factory reset can overwrite site settings and delete uploaded TAK certificates.
    Before you start, make sure that you have local access.
    The device can lose its network connection.

## How to run it

=== "In Cockpit (recommended)"

    If an earlier request to remove saved networks failed, a later service run in the same boot can still remove them.

    1. Open **Cockpit > AryaOS Site > Reset & decommission**.
    2. To remove saved networks, select **Also remove saved Wi-Fi networks & hotspot password**.
    3. In **Factory reset**, type the current hostname.
    4. Select **Factory reset & reboot**.
    5. Read the confirmation dialog.
    6. If the device and action are correct, confirm the reset.

    Cockpit requests a service start. An accepted request does not confirm that the reset is complete.

=== "From the shell"

    Use a local console if the reset can interrupt your connection.
    Do not use `--service` for interactive recovery. It does not ask for confirmation.

    ```bash
    sudo aryaos-factory-reset                  # keep network; prompt to confirm
    sudo aryaos-factory-reset --wipe-network   # ALSO remove saved Wi-Fi + hotspot password
    sudo aryaos-factory-reset --no-reboot      # do the reset but stay up (testing)
    ```

    Read the notice. If the device and action are correct, type the hostname at the prompt.

    ```text
    Type the hostname (aryaos-1a2b) to proceed:
    ```

    | Flag | Effect |
    | --- | --- |
    | *(none)* | Ask for confirmation. Restore selected defaults, keep saved networks, and request a restart. |
    | `--wipe-network` | Also attempt to remove saved networks and the hotspot password. |
    | `--service` | Run without an interactive confirmation. Cockpit asks for confirmation separately. |
    | `--no-reboot` | Do the reset but do not reboot - for testing. |

## Check the device after the reset

1. After the reset restart, find the device by its current address or hostname. The suffix can change.
2. Before remote sign-in, verify the device identity through your organization's approved procedure.
3. Follow [First boot & first login](../get-started/first-boot.md) for sign-in.
4. Check the configured `ARYAOS_CAPABILITIES` after the hardware scan completes.
5. Check the required site settings, gateway defaults, and TAK connection.
6. If startup or sign-in fails, see [Troubleshooting](../troubleshooting.md).

Do not bypass a browser certificate warning or an SSH host key warning to regain access.

The hostname and web certificate can change. A factory reset does not set a new login password.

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
