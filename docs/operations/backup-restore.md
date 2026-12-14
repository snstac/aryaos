# Back up & restore configuration

A configuration backup contains selected AryaOS settings, not a copy of the entire device.
Use a backup to keep a copy of the settings before you change them.

!!! danger "Protect the archive"
    Store the archive in a secure location. A full backup can contain private keys and saved passwords.
    A backup with selected secrets removed can still contain sensitive settings.
    Before you share any archive, examine its contents for sensitive data.

## Make a backup

Use a Cockpit session with administrative access or a shell with `sudo` access.

=== "In Cockpit (recommended)"

    1. Open **Cockpit > AryaOS Site > Backup & restore**.
    2. To omit selected secrets, clear **Include private keys & Wi-Fi passwords**.
    3. Select **Create backup**.
    4. When Cockpit shows **Backup created.**, select **Download**.
    5. Save the downloaded archive in a secure location on a different device.

=== "From the shell"

    1. To make a full backup, run `sudo aryaos-config-backup backup`.
       To omit selected secrets, run `sudo aryaos-config-backup backup --no-secrets` instead.
    2. If the command succeeds, find the archive path on the last line of output.
    3. Copy the archive to a secure location on a different device.

    To list backups on the device in JSON format, run `sudo aryaos-config-backup list`.

    Example output from a full backup:

    ```text
    Backup written (18422 bytes).
    /var/lib/aryaos/backups/aryaos-config_aryaos-1a2b_20260718T140355Z.tar.gz
    ```

## What's in a backup

The helper skips paths that do not exist. The archive includes `MANIFEST.txt`, which lists the selected paths.

| Area | Examples |
| --- | --- |
| **Site and TAK settings** | `/etc/aryaos`, `/etc/cotbridge.ini`, and `/etc/cotbridge`. |
| **Onboarding hotspot** | `/etc/comitup.conf` and `/etc/comitup.json`. |
| **Receiver and gateway settings** | Selected files under `/etc/default` and selected service configuration directories. |
| **Full backup** | Can include network passwords, TAK certificates and keys, and other credentials. |
| **Backup with `--no-secrets`** | Omits selected secrets and clears `ap_password` in the archived `/etc/comitup.conf`. |

The manifest records the time, hostname, AryaOS version, selected paths, and secret status.
The manifest identifies an AryaOS archive, but it does not authenticate its contents.

## Where backups land

The helper writes archives to `/var/lib/aryaos/backups/`. The archive name identifies the device and time.

- The backup helper uses mode `0600` for new archives and `0700` for the directory.
- When you create a backup, the helper removes older matching archives and keeps the five newest.
- `/var/lib/aryaos/config-backup.json` supplies the last backup's details to Cockpit.

## Restore a backup

!!! caution "Configuration changes"
    Use only a trusted archive. Restore can replace live configuration files.
    Files that are not in the archive can remain on the device.
    Before you restore network settings, make sure that you have local access.
    The restored settings can prevent you from connecting over the network.

=== "In Cockpit"

    1. Open **Cockpit > AryaOS Site > Backup & restore**.
    2. In **Restore from a backup archive**, select the saved archive.
    3. Select **Restore**.
    4. If the dialog shows the correct archive, confirm the restore.
    5. Wait for **Restore complete. Reboot to fully apply.**

=== "From the shell"

    1. Copy the trusted archive to the device if it is not already there.
    2. Run this command with the path to your archive:

        ```bash
        sudo aryaos-config-backup restore /var/lib/aryaos/backups/aryaos-config_aryaos-1a2b_20260718T140355Z.tar.gz
        ```

    3. If the prompt shows the correct archive, type `y` to confirm.
    4. Wait for the completion message:

        > Restore complete. A reboot is recommended to fully apply network and identity changes.

The helper checks for a manifest entry. It does not authenticate the archive.
It attempts to start affected running services again, including GutCheck after the cutover.
It does not start the device again.
A completed restore does not verify that the services work.

## Check the device after a restore

1. After a successful restore, start the device again to apply network and identity changes.
2. Find the device by its current address or hostname. A previous reset can change the suffix.
3. If the certificate changed, verify it through your organization's approved procedure before you reconnect.
4. Check the site settings, saved networks, configured `ARYAOS_CAPABILITIES`, and TAK connection.
5. Check the required services separately from the saved settings.
6. If the restore reports an error or you cannot reconnect, see [Troubleshooting](../troubleshooting.md).

A restore overlays saved files. Files outside the archive can remain.
A factory reset before restore does not guarantee an exact copy of the earlier device.
The lifecycle test excludes `/etc/aryaos/.capabilities-autodetect-tries` from its configuration digest because the counter can advance after restart.
A matching digest does not prove that the services run or that TAK receives data.

## Migrating to a replacement box

1. Select a trusted backup that contains the settings you must migrate.
2. Complete [First boot & first login](../get-started/first-boot.md) on the replacement device.
3. Follow the [restore procedure](#restore-a-backup) on the replacement device.
4. Follow the [checks after a restore](#check-the-device-after-a-restore).

The archive does not include the per-device web TLS certificate. It can include site settings that affect device identity.

## Related

<div class="grid cards" markdown>

- :material-backup-restore: **Factory reset** - restore selected defaults. [Factory reset](./factory-reset.md)
- :material-nuke: **Zeroize** - attempts to remove selected data and credentials. Do not rely on it to sanitize media for transfer. [Zeroize](./zeroize.md)
- :material-console: **CLI helpers** - the full `aryaos-config-backup` reference. [CLI helpers](../reference/cli-helpers.md#aryaos-config-backup)
- :material-tune: **AryaOS Site** - the admin page hosting the backup card. [AryaOS Site](../admin/aryaos-site.md)

</div>
