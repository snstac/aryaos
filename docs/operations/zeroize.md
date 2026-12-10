# Zeroize

!!! caution "Data loss"
    Before you start, back up any data or configuration that you must keep.
    You cannot undo Zeroize.

!!! danger "Flash-media limitation"
    Do not rely on Zeroize alone before the media leaves your control.
    Zeroize does not guarantee secure erasure. Flash media can retain old data.
    Data and credentials can remain even with the default settings.
    If you keep saved networks, saved passwords can remain.
    If your organization requires media sanitization, follow its approved procedure.

**Zeroize** attempts to delete selected files and credentials and clear device identity.
It requests a restart for first-boot setup. It does not reinstall the operating system.
On flash media (microSD, eMMC, NVMe), wear leveling can leave old data in blocks that software cannot reach.

## What Zeroize targets {#what-gets-erased}

Zeroize (`/usr/local/sbin/aryaos-zeroize`) attempts to overwrite and remove the files it targets.
Where the overwrite and removal fail, the helper can fall back to deletion alone.
These operations are best effort.

| Category | What Zeroize targets |
| --- | --- |
| **TLS / TAK key material** | `/etc/aryaos/tls`, `/etc/cotbridge/tls`, the per-gateway `tls` trees, the snakeoil key, and `/etc/lighttpd/ssl`. |
| **SSH host keys** | Targets the SSH host keys for removal and attempts to regenerate them (`ssh-keygen -A`). |
| **VPN state** | Attempts `tailscale logout` if available and targets `/var/lib/tailscale`. |
| **Node-RED credentials** | Targets `flows_cred.json` and attempts to set a random admin password if the password helper is available. |
| **Recorded tracks & local files** | `/var/lib/cotbridge/tracks`, `/var/www/html/recorder` (recorded CoT), `/var/lib/aryaos/backups`, `/var/lib/aryaos/support`, and the state JSON files. |
| **Saved networks** | Zeroize targets `/etc/NetworkManager/system-connections` and the onboarding hotspot password unless it retains network settings. See the warning below for service runs. |
| **Site configuration** | Targets the operator copies of `aryaos-config.txt` and `cotbridge.ini`. Restores their packaged defaults if available. |
| **Login credentials & shell history** | Replaces and expires the `pi` password if the account exists. Attempts to lock root and other interactive local accounts. Targets the default `authorized_keys` files, lab-only sudo grant, and root/per-user `.bash_history`. |
| **Logs** | Attempts to rotate and vacuum the system journal and overwrite and remove files under `/var/log`. |
| **Device identity** | Clears the machine ID and selected first-boot markers. First-boot setup can derive [`DEVICE_SUFFIX`](../reference/glossary.md#device_suffix) and the hostname again. |
| **Free space** | Attempts to overwrite free space on the filesystem that contains `/var/lib/aryaos`, leaving a reserve. Then attempts `fstrim -av` if available. |

The free-space overwrite is the slow step - the command prints *"overwriting
free space (this can take a while)..."* while it runs. This message does not verify erasure.

## How to run it

Before you start, make sure that you have local access. Zeroize can remove remote access even if it keeps saved networks.

=== "In Cockpit (recommended)"

    A failed request to keep networks can leave that option set for a later Zeroize service run in the same boot.
    Saved connections and the hotspot password can remain even if you leave the checkbox clear.

    1. Open **Cockpit > AryaOS Site > Zeroize**.
    2. To retain saved connections and the hotspot password, select
       **Keep saved Wi-Fi networks (default: wipe them)**.
    3. Type `ERASE <hostname>` with the device's hostname in place of `<hostname>`.
    4. Select **Zeroize & reboot**.
    5. To start Zeroize, confirm in the dialog.

    The card requests the Zeroize service (`--service`). The service requests a restart at the end.
    An accepted start request does not confirm that Zeroize has completed.

=== "From the shell"

    ```bash
    sudo aryaos-zeroize
    sudo aryaos-zeroize --keep-network
    sudo aryaos-zeroize --no-reboot
    ```

    In interactive mode, read the data loss and flash-media notices before you confirm.
    The installed tool can show the warning below. It does not guarantee full erasure or a clean first boot.
    The example hostname is `aryaos-1a2b`.

    ```text
    !!! ZEROIZE: this destroys all keys, credentials, logs, tracks, and
    !!! identity on aryaos-1a2b and reboots it to a clean state.
    Type ERASE aryaos-1a2b to proceed:
    ```

    | Flag | Effect |
    | --- | --- |
    | *(none)* | Attempts to remove saved connections and the hotspot password along with the other Zeroize targets. Requests a restart. |
    | `--keep-network` | Skips removal of saved connections and the hotspot password. Saved passwords can remain. |
    | `--service` | Direct shell use skips the interactive warning and confirmation prompt. Cockpit confirms separately. The same retention warning applies to any service-mode run. |
    | `--no-reboot` | Runs Zeroize without its final restart request. |

## Check the device after Zeroize

An accepted request, a restart, or a successful sign-in does not verify that Zeroize removed data.
Do not start Zeroize again if you cannot tell whether the first request ran.

If the device starts again and you must return it to service:

1. At a local console, check for a sign-in prompt.
2. If the device prompts for a new password, set a new password.
   For bootstrap sign-in, see [First boot & first login](../get-started/first-boot.md).
3. Before you use remote access again, verify the device identity and its keys or certificate through a trusted method.
   Zeroize can change the hostname, SSH host keys, and web certificate.
4. If startup or access fails, see [Troubleshooting](../troubleshooting.md).

Do not bypass a browser certificate warning or an SSH host key warning to regain access.

Do not restore a backup onto a device that you intend to decommission. A restore can put credentials back on the device.

## Zeroize vs. factory reset

[Factory reset](./factory-reset.md) restores selected configuration to defaults for reuse.
It keeps saved networks by default. Zeroize also targets logs and shell history.
Zeroize targets saved connections and the hotspot password unless it retains network settings.
Neither action guarantees secure erasure. See the [comparison table](./factory-reset.md#factory-reset-vs-zeroize).

## Related

<div class="grid cards" markdown>

- :material-backup-restore: **Factory reset** - restore selected defaults for reuse. [Factory reset](./factory-reset.md)
- :material-shield-lock: **Security posture** - where zeroize fits in decommissioning. [Security posture](../security.md#decommissioning)
- :material-console: **CLI helpers** - the full `aryaos-zeroize` reference. [CLI helpers](../reference/cli-helpers.md#aryaos-zeroize)

</div>
