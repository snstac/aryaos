#!/usr/bin/env python3
"""Regression checks for service defaults and drop-ins."""

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).parents[1]


class ServiceDefaultsTestCase(unittest.TestCase):
    def test_legacy_air_and_cuas_roles_include_dronescout(self):
        role = (ROOT / "shared_files/aryaos/aryaos-role").read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()

        self.assertIn('multi)     echo "adsb ais dji rid sik sapient"', role)
        self.assertIn('manned)    echo "${manned}"', role)
        self.assertIn('unmanned)  echo "${unmanned}"', role)
        self.assertIn('local manned="adsb" unmanned="dji rid"', role)
        self.assertIn('cuas)      echo "dji rid sik sapient"', role)
        # Review finding B1 (PR #302): these one-time legacy migrations must
        # apply a FROZEN LITERAL capability string, never
        # `aryaos-role set <role>` (which re-derives via role_caps() and
        # would silently track whatever a preset means TODAY on a routine
        # package upgrade). See test_postinst_legacy_migrations.py for
        # behavioural assertions that actually run this logic.
        self.assertIn('"air|adsb") aryaos_caps_migration="adsb rid"', postinst)
        self.assertIn(
            '"cuas|dji sik sapient") aryaos_caps_migration="dji rid sik sapient"',
            postinst,
        )
        self.assertIn(
            '"multi|adsb ais dji sik sapient") '
            'aryaos_caps_migration="adsb ais dji rid sik sapient"',
            postinst,
        )
        self.assertIn(
            '/usr/local/sbin/aryaos-role caps "$aryaos_caps_migration"', postinst
        )
        self.assertNotIn('aryaos-role set "$aryaos_role_migration"', postinst)
        self.assertNotIn("aryaos_role_migration", postinst)
        self.assertIn('aryaos-role caps "${configured_caps:-none}"', postinst)
        self.assertIn('configured_sdr_tasks="$(cat /etc/aryaos/sdr-tasks)"', postinst)
        self.assertIn("systemctl enable --now aryaos-sdr-tasks.service", postinst)

    def test_gateway_restart_inventory_is_complete_and_migrated_safely(self):
        config = (ROOT / "shared_files/aryaos/aryaos-config.txt").read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        expected = (
            "cotbridge gpscot lincot gutcheck adsbcot aiscot acarscot aprscot "
            "gdlcot dronecot-dji dronecot-dronescout dronecot-wifi dronecot-ble "
            "sikw00fcot sapientcot"
        )

        self.assertIn(f'AOS_SERVICES="{expected}"', config)
        self.assertIn(f'new_aos_services="{expected}"', postinst)
        self.assertIn('managed_aos_services="$new_aos_services dronecot adsbxcot spotcot', postinst)
        self.assertIn('migrated_aos_services="$new_aos_services${custom_aos_services:+ $custom_aos_services}"', postinst)
        self.assertIn('if [ "$configured_aos_services" != "$migrated_aos_services" ]', postinst)
        self.assertNotIn('if [ "$configured_aos_services" = "$old_aos_services" ]', postinst)
        self.assertNotIn("adsbxcot", config)
        self.assertNotIn("spotcot", config)

        role = (ROOT / "shared_files/aryaos/aryaos-role").read_text()
        for stale_or_unassigned_service in (
            "adsbxcot",
            "aprscot",
            "dronecot",
            "spotcot",
        ):
            self.assertIn(stale_or_unassigned_service, role)

    def test_hil_noninteractive_path_includes_aryaos_helpers(self):
        library = (ROOT / "scripts/aryaos-test/lib.sh").read_text()

        self.assertIn("/usr/local/sbin", library)

    def test_config_backup_preserves_private_gutcheck_settings(self):
        backup = (
            ROOT / "shared_files/aryaos/aryaos-config-backup"
        ).read_text()
        verifier = (ROOT / "scripts/verify-image.sh").read_text()
        hil = (ROOT / "scripts/aryaos-test/tests/02-config.sh").read_text()

        config_paths = backup.split("config_paths() {", 1)[1].split("\n}", 1)[0]
        secret_paths = backup.split("secret_paths() {", 1)[1].split("\n}", 1)[0]

        self.assertIn("etc/default/acarsdec", config_paths)
        self.assertNotIn("etc/default/gutcheck", config_paths)
        self.assertIn("etc/default/gutcheck", secret_paths)
        self.assertIn('sed -n "/^secret_paths() {/,/^}/p"', verifier)
        self.assertIn("ACARS decoder settings included in config backups", verifier)
        self.assertIn("ACARS decoder settings included in config backups", hil)
        self.assertIn("Gutcheck settings included in full config backups", verifier)
        self.assertIn("Gutcheck settings included in full config backups", hil)

    def test_node_red_socket_io_parser_memory_exhaustion_fix(self):
        lock = json.loads(
            (ROOT / "shared_files/node-red/package-lock.json").read_text()
        )
        version = lock["packages"]["node_modules/socket.io-parser"]["version"]

        self.assertGreaterEqual(
            tuple(int(part) for part in version.split(".")),
            (4, 2, 7),
        )

    def test_node_red_engine_io_and_ws_advisory_fixes(self):
        # engine.io GHSA-v775-f652-7rv6 / GHSA-c8pq-854x-25q2 (fixed 6.6.13)
        # and ws GHSA-37g9-w4hg-h9qr. engine.io 6.6.13 needs ws ^8.23, so the
        # old ws ^7 override must not pin the dashboard's socket.io to ws 7.
        package = json.loads(
            (ROOT / "shared_files/node-red/package.json").read_text()
        )
        lock = json.loads(
            (ROOT / "shared_files/node-red/package-lock.json").read_text()
        )
        packages = lock["packages"]

        def version(name):
            return tuple(
                int(part) for part in packages[name]["version"].split(".")
            )

        self.assertGreaterEqual(version("node_modules/engine.io"), (6, 6, 13))
        self.assertGreaterEqual(version("node_modules/ws"), (8, 23, 0))
        self.assertEqual(package["overrides"]["engine.io"], "6.6.13")
        self.assertEqual(package["overrides"]["ws"], "^8.23.1")
        nested_ws = [
            key for key in packages
            if key.endswith("/node_modules/ws") and "engine.io" in key
        ]
        self.assertEqual(nested_ws, [])

    def test_gateway_plugin_scroll_release_floor_is_enforced(self):
        image_check = (ROOT / "scripts/verify-image.sh").read_text()
        hil_check = (
            ROOT / "scripts/aryaos-test/tests/05-packages.sh"
        ).read_text()
        aiscot_stage = (
            ROOT / "stages/stage-aiscot/00-install/01-run-chroot.sh"
        ).read_text()
        minimums = {
            "cockpit-adsbcot": "1.2.3",
            "cockpit-aiscot": "1.2.3",
            "cockpit-aprscot": "0.1.1",
            "cockpit-cotbridge": "1.2.2",
            "cockpit-dronecot": "1.3.0",
            "cockpit-lincot": "1.1.3",
            "cockpit-sapientcot": "0.1.1",
            "cockpit-aryaos": "2.3.0",
        }

        for package, version in minimums.items():
            requirement = f"require_pkg_version {package} {version}"
            self.assertIn(requirement, image_check)
            self.assertIn(
                f"require_package_version {package} {version}", hil_check
            )

        self.assertIn("overflow-y:[[:space:]]*auto", hil_check)
        self.assertIn("require_cockpit_stylesheets", hil_check)
        self.assertIn('href="index.css"', hil_check)
        self.assertIn('href="../../static/branding.css"', hil_check)
        # GH-PRIV-01: the cockpit plugins + sapientcot now install from the
        # signed snstac apt repository instead of version-pinned GitHub
        # release debs (those repos are private, so the release-download URLs
        # 403). Assert the apt install is present and no release URL remains.
        self.assertIn(
            "cockpit-aiscot cockpit-spyserver cockpit-aprscot cockpit-sapientcot",
            aiscot_stage,
        )
        self.assertIn("apt-get install -y --no-install-recommends sapientcot", aiscot_stage)
        self.assertNotIn("releases/download", aiscot_stage)

    def test_gpsd_defines_both_option_variables_used_by_vendor_unit(self):
        defaults = (ROOT / "shared_files/aryaos/gpsd.default").read_text()

        self.assertIn('GPSD_OPTIONS="-n"', defaults)
        self.assertIn('OPTIONS=""', defaults)

    def test_bluetooth_directory_mode_matches_debian_packaging(self):
        dropin = (
            ROOT
            / "shared_files/aryaos/systemd/bluetooth.service.d/aryaos-directory-mode.conf"
        ).read_text()
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()

        self.assertIn("ConfigurationDirectoryMode=0755", dropin)
        self.assertIn("bluetooth.service.d/aryaos-directory-mode.conf", builder)

    def test_missing_optional_ktls_module_is_overridden(self):
        override = (
            ROOT
            / "shared_files/aryaos/modules-load.d/lighttpd-mod-openssl.conf"
        ).read_text()
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        image_stage = (
            ROOT / "stages/stage-aryaos/00-install/00-run.sh"
        ).read_text()

        self.assertNotIn("\ntls\n", f"\n{override}\n")
        self.assertIn("optional kernel TLS module", override)
        self.assertIn("modules-load.d/lighttpd-mod-openssl.conf", builder)
        self.assertIn("modules-load.d/lighttpd-mod-openssl.conf", image_stage)

    def test_acars_start_limit_is_in_unit_section(self):
        unit = (ROOT / "shared_files/aryaos/systemd/acarsdec.service").read_text()
        unit_section, service_section = unit.split("\n[Service]\n", 1)

        self.assertIn("StartLimitIntervalSec=300", unit_section)
        self.assertIn("StartLimitBurst=5", unit_section)
        self.assertNotIn("StartLimit", service_section)

    def test_ais_receiver_is_private_and_fails_cleanly_when_unassigned(self):
        serial_unit = (ROOT / "shared_files/aiscot/ais-catcher.service").read_text()
        rtl_unit = (
            ROOT / "shared_files/aryaos/systemd/ais-catcher-rtl@.service"
        ).read_text()
        sdr_unit = (
            ROOT / "shared_files/aryaos/systemd/aryaos-ais-sdr.service"
        ).read_text()
        overlay_override = (
            ROOT
            / "shared_files/aryaos/systemd/ais-catcher.service.d/aryaos-private.conf"
        ).read_text()
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        unit_section, service_section = serial_unit.split("\n[Service]\n", 1)

        self.assertIn("StartLimitIntervalSec=300", unit_section)
        self.assertIn("StartLimitBurst=5", unit_section)
        self.assertNotIn("StartLimit", service_section)
        self.assertIn("ExecCondition=/bin/sh -c", service_section)
        for unit in (serial_unit, rtl_unit, sdr_unit, overlay_override):
            self.assertIn("AIS-catcher -X off", unit)
        self.assertIn("TimeoutStopSec=15s", overlay_override)
        self.assertIn("ais-catcher.service.d/aryaos-private.conf", builder)
        self.assertIn("ais-catcher-rtl@.service", builder)
        self.assertIn("aryaos-ais-sdr.service", builder)

    def test_lime_ais_task_uses_verified_soapy_arguments(self):
        helper = (ROOT / "shared_files/aryaos/aryaos-sdr").read_text()
        unit = (
            ROOT / "shared_files/aryaos/systemd/aryaos-ais-sdr.service"
        ).read_text()
        unit_section, service_section = unit.split("\n[Service]\n", 1)

        self.assertIn(
            "-gu DEVICE driver=lime,serial=${serial} ANTENNA LNAW "
            "GAIN LNA=30 -s 1536000",
            helper,
        )
        self.assertNotIn('-d SOAPYSDR -gs SOAPYSDR', helper)
        self.assertIn("StartLimitIntervalSec=300", unit_section)
        self.assertIn("StartLimitBurst=5", unit_section)
        self.assertIn("TimeoutStopSec=15s", service_section)

    def test_image_requires_aiscot_with_reconnect_safe_listener_cleanup(self):
        verifier = (ROOT / "scripts/verify-image.sh").read_text()
        hil = (ROOT / "scripts/aryaos-test/tests/05-packages.sh").read_text()

        self.assertIn("require_pkg_version aiscot 7.3.2", verifier)
        self.assertIn("require_package_version aiscot 7.3.2", hil)

    def test_node_red_installer_retries_transient_release_asset_failures(self):
        stage = (
            ROOT / "stages/stage-node-red/00-install/00-run.sh"
        ).read_text()

        self.assertIn("--retry-all-errors", stage)
        self.assertIn("--retry 5", stage)
        self.assertIn("api.github.com/repos/node-red/linux-installers/releases/assets/", stage)
        self.assertIn("Accept: application/octet-stream", stage)
        self.assertIn("NODE_RED_LINUX_INSTALLER_SHA256", stage)
        self.assertIn("sha256sum -c -", stage)

        workflow = (ROOT / ".github/workflows/pi-gen.yml").read_text()
        self.assertIn("Accept: application/octet-stream", workflow)
        self.assertIn("/tmp/node-red-installer", workflow)
        self.assertIn("sha256sum -c -", workflow)

    def test_overlay_packages_binary_serial_discovery(self):
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        assign = (ROOT / "shared_files/aryaos/aryaos-serial-assign").read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        verifier = (ROOT / "scripts/verify-image.sh").read_text()
        hil = (ROOT / "scripts/aryaos-test/tests/05-packages.sh").read_text()

        self.assertIn('aryaos-serial-classify" "/usr/local/libexec/aryaos/', builder)
        self.assertIn('aryaos-serial-assign" "/usr/local/sbin/aryaos-serial-assign', builder)
        self.assertIn("aryaos-serial-assign.service", builder)
        self.assertIn("--no-block try-restart gpsd.service", assign)
        self.assertIn("--no-block try-restart ais-catcher.service", assign)
        self.assertIn("is_adsbee_device", assign)
        self.assertIn("ADSBee Beast serial, handled by readsb", assign)
        self.assertIn("configured_gps_device", assign)
        self.assertIn("preserved verified assignment", assign)
        self.assertIn('[[ -e "$configured" ]] || return 1', assign)
        self.assertIn('$configured_real" != "$ais_real', assign)
        self.assertIn('if [[ -n "$configured_gps" ]]', assign)
        self.assertIn('gps_dev="$configured_gps"', assign)
        self.assertIn("gpsd_config=/etc/default/gpsd", postinst)
        self.assertIn('if [ ! -f "$gpsd_config" ]', postinst)
        self.assertIn(
            "for gpsd_key in START_DAEMON GPSD_OPTIONS OPTIONS DEVICES USBAUTO",
            postinst,
        )
        self.assertIn('grep -q "^${gpsd_key}=" "$gpsd_config"', postinst)
        self.assertIn("require_pkg_version aryaos-overlay 2.4.0", verifier)
        self.assertIn("require_package_version aryaos-overlay 2.4.0", hil)
        self.assertIn("require_pkg_version cotbridge 1.1.0", verifier)
        self.assertIn("require_package_version cotbridge 1.1.0", hil)
        self.assertIn('[[ "$current" == "$desired" ]] && return 1', assign)
        self.assertIn(
            'set_kv "$GPSD_DEF" DEVICES "$gps_dev" && GPS_DEVICES_CHANGED=1', assign
        )
        self.assertIn(
            'set_kv "$AIS_DEF" SERIAL_PORT "$ais_dev" && ais_changed=1', assign
        )
        self.assertIn(
            'set_kv "$AIS_DEF" SERIAL_BAUDRATE "$ais_baud" bare && ais_changed=1',
            assign,
        )
        self.assertIn('if [[ "$ais_changed" == 1 ]]', assign)
        serial_unit = (
            ROOT
            / "shared_files/aryaos/systemd/aryaos-serial-assign.service"
        ).read_text()
        self.assertIn("Before=ais-catcher.service gpsd.service readsb.service", serial_unit)

    def test_serial_hotplug_reassigns_after_boot(self):
        """A GNSS puck plugged in after boot must reach gpsd without a
        manual `systemctl restart aryaos-serial-assign gpsd`: a udev rule
        schedules a debounced re-run of aryaos-serial-assign, which stays
        the sole place device classification happens."""
        hotplug_rule = (
            ROOT / "shared_files/aryaos/udev/99-aryaos-serial-hotplug.rules"
        ).read_text()
        hotplug_helper = (ROOT / "shared_files/aryaos/aryaos-serial-hotplug").read_text()
        hotplug_unit = (
            ROOT / "shared_files/aryaos/systemd/aryaos-serial-hotplug.service"
        ).read_text()
        stage_install = (ROOT / "stages/stage-aryaos/00-install/00-run.sh").read_text()
        ansible_common = (ROOT / "stages/stage-aryaos/tasks/common.yml").read_text()
        verifier = (ROOT / "scripts/verify-image.sh").read_text()
        workflow = (ROOT / ".github/workflows/pi-gen.yml").read_text()

        # udev rule: matches USB-serial tty add events, triggers the unit, and
        # never decides GPS/AIS/RID/ADSBee/AntSDR itself.
        self.assertIn('SUBSYSTEM=="tty"', hotplug_rule)
        self.assertIn('KERNEL=="ttyUSB*"', hotplug_rule)
        self.assertIn('KERNEL=="ttyACM*"', hotplug_rule)
        self.assertIn('ENV{SYSTEMD_WANTS}+="aryaos-serial-hotplug.service"', hotplug_rule)

        # Debounced wrapper hands off to aryaos-serial-assign; it must not
        # duplicate device-skip logic or touch readsb/dronecot itself.
        self.assertIn("flock", hotplug_helper)
        self.assertIn("/usr/local/sbin/aryaos-serial-assign", hotplug_helper)
        self.assertNotIn("restart readsb", hotplug_helper)
        self.assertNotIn("restart dronecot", hotplug_helper)
        self.assertNotRegex(hotplug_helper, r"systemctl\s+\S*\s*restart\s+(readsb|dronecot)")

        self.assertIn("ExecStart=/usr/local/sbin/aryaos-serial-hotplug", hotplug_unit)
        self.assertNotIn("RemainAfterExit=yes", hotplug_unit)

        # Wired into the pi-gen stage, the Ansible path, verify-image, and CI.
        self.assertIn(
            'install -v -D -m 0755 "${SHARED_FILES}/aryaos/aryaos-serial-hotplug"',
            stage_install,
        )
        self.assertIn("aryaos-serial-hotplug.service", stage_install)
        self.assertIn("99-aryaos-serial-hotplug.rules", stage_install)
        self.assertIn("Install serial hotplug udev rule", ansible_common)
        self.assertIn("udevadm control --reload-rules", ansible_common)
        self.assertIn("aryaos-serial-hotplug.service", verifier)
        self.assertIn("99-aryaos-serial-hotplug.rules", verifier)
        self.assertIn("shared_files/aryaos/aryaos-serial-hotplug", workflow)

    def test_serial_assign_and_hotplug_never_overlap(self):
        """Review finding B1: the boot-time oneshot and a hotplug re-run (or an
        Ansible live-apply, or a manual invocation) must never both be probing
        serial ports or writing /etc/default/{gpsd,ais-catcher} at once."""
        assign = (ROOT / "shared_files/aryaos/aryaos-serial-assign").read_text()
        hotplug_helper = (
            ROOT / "shared_files/aryaos/aryaos-serial-hotplug"
        ).read_text()
        hotplug_unit = (
            ROOT / "shared_files/aryaos/systemd/aryaos-serial-hotplug.service"
        ).read_text()
        ansible_common = (
            ROOT / "stages/stage-aryaos/tasks/common.yml"
        ).read_text()

        # aryaos-serial-assign takes a process-wide lock for the whole run,
        # before it even starts enumerating /dev/serial/by-id, and every
        # caller (boot oneshot, hotplug wrapper, Ansible, manual) goes through
        # this same binary, so the lock covers all of them.
        self.assertIn('LOCKFILE="/run/aryaos-serial-assign.lock"', assign)
        self.assertIn("acquire_lock()", assign)
        self.assertIn('flock -w "$LOCK_TIMEOUT_SECS" 8', assign)
        self.assertIn("require_root\n\tacquire_lock\n\twait_for_serial", assign)

        # The hotplug wrapper refuses to run at all while the boot-time
        # oneshot has not yet completed (cold-plug replay at boot is a
        # no-op); it is also ordered After= the boot unit so systemd itself
        # queues a concurrently-created job behind it.
        self.assertIn('BOOT_UNIT="aryaos-serial-assign.service"', hotplug_helper)
        self.assertIn(
            'systemctl show -p ActiveState --value "$BOOT_UNIT"', hotplug_helper
        )
        self.assertIn("After=local-fs.target aryaos-serial-assign.service", hotplug_unit)

        # R1: the gate must also proceed (not drop the event forever) once
        # the boot run has settled into "failed" — only a still-pending
        # ("activating"/other) boot run should make this wrapper skip.
        self.assertIn("failed)", hotplug_helper)
        self.assertIn(
            "proceeding with this hotplug event instead of leaving it "
            "silently disabled until reboot",
            hotplug_helper,
        )
        serial_assign_unit = (
            ROOT / "shared_files/aryaos/systemd/aryaos-serial-assign.service"
        ).read_text()
        self.assertIn("Restart=on-failure", serial_assign_unit)
        self.assertIn("RestartSec=5", serial_assign_unit)
        self.assertIn("StartLimitBurst=3", serial_assign_unit)

        # R2 (minor): set_kv's atomic rename-over must preserve ownership too,
        # not only mode bits, in case this helper is ever reused for a
        # non-root-owned file.
        self.assertIn('chown --reference="$f" "$tmp"', assign)

        # set_kv writes are atomic (temp file + rename), not a read-then-sed-i
        # in place, so a writer that is killed mid-update cannot corrupt
        # /etc/default/gpsd or /etc/default/ais-catcher.
        self.assertIn('tmp="$(mktemp "${f}.XXXXXX")"', assign)
        self.assertIn('mv -f "$tmp" "$f"', assign)
        self.assertNotIn('sed -i "s|^${k}=.*|${desired}|" "$f"', assign)

        # gpsd is only try-restarted when DEVICES actually changed, mirroring
        # the existing ais_changed guard for ais-catcher.
        self.assertIn("GPS_DEVICES_CHANGED=0", assign)
        self.assertIn('if [[ "${GPS_DEVICES_CHANGED}" == 1 ]]', assign)

        # B2: Ansible's live-apply path must not retrigger every attached
        # USB-serial device on an already-running box; a rules-only reload is
        # enough (it only affects the next genuine hotplug add event).
        self.assertNotIn("udevadm trigger --subsystem-match=tty", ansible_common)

    def test_overlay_packages_ipv4ll_multicast_discovery(self):
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        config = (ROOT / "shared_files/aryaos/aryaos-config.txt").read_text()
        cotbridge_dropin = (
            ROOT
            / "shared_files/cotbridge/systemd/cotbridge.service.d/aryaos-config.conf"
        ).read_text()
        gdlcot_dropin = (
            ROOT
            / "shared_files/aryaos/systemd/gdlcot.service.d/aryaos-multicast.conf"
        ).read_text()
        gutcheck_dropin = (
            ROOT
            / "shared_files/aryaos/systemd/gutcheck.service.d/aryaos-health.conf"
        ).read_text()

        for name in ("aryaos-ipv4ll", "aryaos-multicast-links"):
            self.assertIn(
                f'aryaos/{name}" "/usr/local/sbin/{name}', builder
            )
        self.assertIn("aryaos-multicast-links.service", builder)
        self.assertIn("90-aryaos-ipv4ll.conf", builder)
        self.assertIn("PYTAK_MULTICAST_LOCAL_ADDRS=auto", config)
        self.assertIn("ARYAOS_IPV4LL_FALLBACK=1", config)
        self.assertIn("aryaos-ipv4ll enable", postinst)
        self.assertIn("aryaos-multicast-links.service", postinst)
        self.assertIn(
            "EnvironmentFile=-/run/aryaos/multicast.env", cotbridge_dropin
        )
        self.assertIn(
            "EnvironmentFile=-/run/aryaos/multicast.env", gdlcot_dropin
        )
        self.assertIn(
            "EnvironmentFile=-/run/aryaos/multicast.env", gutcheck_dropin
        )
        self.assertIn('Environment="DISCOVERY_INTERVAL=10"', gutcheck_dropin)
        self.assertIn("gdlcot.service.d/aryaos-multicast.conf", builder)
        resolver_unit = (
            ROOT / "shared_files/aryaos/systemd/aryaos-multicast-links.service"
        ).read_text()
        self.assertIn("After=NetworkManager.service", resolver_unit)
        self.assertIn("StartLimitIntervalSec=0", resolver_unit)
        self.assertNotIn("network-online.target", resolver_unit)
        dispatcher = (ROOT / "shared_files/aryaos/99-aryaos-dispatcher").read_text()
        self.assertIn("$AOS_SERVICES gdlcot gutcheck", dispatcher)
        self.assertIn('ADDRESS_FAMILIES=""', dispatcher)
        self.assertIn("add_address_family()", dispatcher)
        self.assertIn("add_address_family inet", dispatcher)
        self.assertIn("add_address_family inet6", dispatcher)
        wait_online = (
            ROOT
            / "shared_files/aryaos/systemd/NetworkManager-wait-online.service.d/aryaos.conf"
        ).read_text()
        self.assertIn("ExecStart=/usr/bin/nm-online --quiet --timeout=60", wait_online)
        self.assertNotIn("--wait-for-startup", wait_online)
        self.assertIn("NetworkManager-wait-online.service.d/aryaos.conf", builder)

        ipv4ll_unit = (
            ROOT / "shared_files/aryaos/systemd/aryaos-ipv4ll-apply.service"
        ).read_text()
        self.assertIn("After=NetworkManager.service", ipv4ll_unit)
        self.assertIn("Before=network-online.target", ipv4ll_unit)
        self.assertIn("ExecStart=/usr/local/sbin/aryaos-ipv4ll apply", ipv4ll_unit)
        self.assertIn("aryaos-ipv4ll-apply.service", builder)
        self.assertIn("systemctl disable --now aryaos-time-refresh.path", postinst)

    def test_resilient_time_bootstrap_is_packaged_and_bounded(self):
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        config = (ROOT / "shared_files/aryaos/aryaos-config.txt").read_text()
        chrony = (ROOT / "shared_files/aryaos/chrony/aryaos.conf").read_text()
        helper = (ROOT / "shared_files/aryaos/aryaos-time-bootstrap").read_text()
        cot_detail = (ROOT / "shared_files/aryaos/aryaos-cot-detail").read_text()
        cockpit_patch = (
            ROOT / "shared_files/aryaos/patch-cockpit-aryaos-dp"
        ).read_text()
        docs = (ROOT / "docs/config/site-config.md").read_text()
        bootstrap = (
            ROOT / "shared_files/aryaos/systemd/aryaos-time-bootstrap.service"
        ).read_text()
        feeder_gate = (
            ROOT
            / "shared_files/cotbridge/systemd/after-cotbridge.conf"
        ).read_text()
        tls_unit = (
            ROOT / "shared_files/aryaos/systemd/aryaos-web-tls-init.service"
        ).read_text()

        for artifact in (
            "aryaos-time-bootstrap",
            "aryaos-time-floor.service",
            "aryaos-time-bootstrap.service",
            "aryaos-time-ready.target",
            "aryaos-time-refresh.path",
            "aryaos-time-refresh.timer",
            "aryaos-web-tls-init.service",
        ):
            self.assertIn(artifact, builder)
        self.assertIn("ARYAOS_TIME_PEER_MODE=validated", config)
        self.assertIn("ARYAOS_TIME_BOOT_TIMEOUT=60", config)
        self.assertIn("ARYAOS_TIME_PEER_MODE ARYAOS_TIME_BOOT_TIMEOUT", postinst)
        self.assertIn('[ "${2:-}" != "$new_overlay_version" ]', postinst)
        self.assertIn("sourcedir /run/chrony-aryaos/sources", chrony)
        self.assertIn("local stratum 10 orphan", chrony)
        self.assertIn("Before=aryaos-time-ready.target", bootstrap)
        self.assertIn("TimeoutStartSec=315", bootstrap)
        self.assertIn("aryaos-time-ready.target", feeder_gate)
        self.assertNotIn("cotbridge.service.d/aryaos-time.conf", builder)
        self.assertIn("aryaos-time-ready.target", tls_unit)
        self.assertIn("Before=lighttpd.service\n", tls_unit)
        self.assertNotIn("Before=lighttpd.service cockpit.socket", tls_unit)
        self.assertIn("/run/aryaos/time-status.json", cot_detail)
        self.assertEqual(helper.count('[DATE, "-u", "--set"'), 2)
        self.assertIn('"set-browser"', helper)
        self.assertIn('[HWCLOCK, "--systohc", "--utc"]', helper)
        self.assertIn('[SYSTEMCTL, "stop", "chrony.service"]', helper)
        self.assertIn('[SYSTEMCTL, "start", "chrony.service"]', helper)
        self.assertIn('id="card-system-time"', cockpit_patch)
        self.assertIn(
            'cockpit.spawn([TIME_HELPER, "status"], { err: "message" })',
            cockpit_patch,
        )
        self.assertIn('startsWith("Failed to read device time:")', cockpit_patch)
        self.assertIn('[TIME_HELPER, "set-browser", String(browserEpochMs)]', cockpit_patch)
        self.assertIn('{ superuser: "require", err: "message" }', cockpit_patch)
        self.assertIn('cockpit.spawn(["/usr/bin/true"]', cockpit_patch)
        self.assertIn("CoT timestamps are never written directly", docs)
        self.assertIn("cryptographically authenticated", docs)

    def test_dronescout_hil_survives_rotated_startup_heartbeat(self):
        hil = (
            ROOT / "scripts/aryaos-test/tests/06-optional-uas.sh"
        ).read_text()
        self.assertIn(
            "MAVLink heartbeat received|Processing RID data", hil
        )
        self.assertIn(
            "Remote ID payloads not observed (airspace may be quiet)", hil
        )
        gutcheck_hil = (
            ROOT / "scripts/aryaos-test/tests/12-gutcheck.sh"
        ).read_text()
        self.assertNotIn('counters.get("emitted", 0) > 0', gutcheck_hil)
        self.assertNotIn('assert doc.get("events_seen", 0) > 0', gutcheck_hil)
        self.assertNotIn("\nassert items\n", gutcheck_hil)

    def test_overlay_migrates_dronescout_crlf_setting(self):
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        self.assertIn("dronecot-dronescout.default", builder)
        self.assertIn("SERIAL_CRLF_NORMALIZE=%s", postinst)
        self.assertIn("dronescout_crlf=1", postinst)
        self.assertIn("ID_VENDOR_ID=303a", postinst)
        self.assertIn(
            "try-restart lincot.service adsbcot.service aiscot.service",
            postinst,
        )

    def test_dronecot_instances_have_distinct_runtime_status(self):
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        health = (ROOT / "shared_files/aryaos/aryaos-health").read_text()
        image_check = (ROOT / "scripts/verify-image.sh").read_text()
        hil_check = (
            ROOT / "scripts/aryaos-test/tests/05-packages.sh"
        ).read_text()

        for instance in ("dronescout", "wifi", "ble"):
            name = f"dronecot-{instance}"
            defaults = (
                ROOT / f"shared_files/aryaos/{name}.default"
            ).read_text()
            self.assertIn(f"STATUS_APP={name}", defaults)
            self.assertIn(f'aryaos/{name}.default"', builder)
            self.assertIn(f'"{name}"', health)
            self.assertIn(f"^STATUS_APP={name}$", image_check)

        self.assertIn("for dronecot_instance in dronescout wifi ble", postinst)
        self.assertIn("STATUS_APP=dronecot-%s", postinst)
        self.assertIn("require_pkg_version dronecot 2.3.10", image_check)
        self.assertIn("require_package_version dronecot 2.3.10", hil_check)

    def test_aryaos_emits_one_enriched_host_beacon(self):
        site_config = (
            ROOT / "shared_files/aryaos/aryaos-config.txt"
        ).read_text()
        cot_detail = (
            ROOT / "shared_files/aryaos/aryaos-cot-detail"
        ).read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        image_check = (ROOT / "scripts/verify-image.sh").read_text()
        hil_check = (
            ROOT / "scripts/aryaos-test/tests/02-config.sh"
        ).read_text()
        package_hil = (
            ROOT / "scripts/aryaos-test/tests/05-packages.sh"
        ).read_text()
        gutcheck_dropin = (
            ROOT
            / "shared_files/aryaos/systemd/gutcheck.service.d/aryaos-health.conf"
        ).read_text()

        self.assertIn("SENSOR_BEACON=0", site_config)
        self.assertNotIn("DISCOVERY_DETAIL_CMD", gutcheck_dropin)
        self.assertNotIn("DISCOVERY_REMARKS_CMD", gutcheck_dropin)
        self.assertIn("ARYAOS_COT_OUTPUT_URL SENSOR_BEACON", postinst)
        self.assertIn("^SENSOR_BEACON=0$", image_check)
        self.assertIn("SENSOR_BEACON=0", hil_check)
        for service in (
            "lincot",
            "adsbcot",
            "aiscot",
            "aprscot",
            "dronecot-dji",
            "dronecot-dronescout",
            "dronecot-wifi",
            "dronecot-ble",
        ):
            self.assertIn(f"{service}.service", postinst)
        for package, version in (
            ("adsbcot", "9.2.2"),
            ("aiscot", "7.3.2"),
            ("aprscot", "8.3.1"),
            ("dronecot", "2.3.10"),
            ("lincot", "1.3.9"),
            ("sapientcot", "0.1.3"),
        ):
            self.assertIn(f"require_pkg_version {package} {version}", image_check)
            self.assertIn(
                f"require_package_version {package} {version}", package_hil
            )
        for app, label in (
            ("dronecot-dji", "dji"),
            ("dronecot-dronescout", "rid"),
            ("dronecot-wifi", "wifi-rid"),
            ("dronecot-ble", "ble-rid"),
        ):
            self.assertIn(f'"{app}": "{label}"', cot_detail)

    def test_generic_dronecot_is_migrated_to_explicit_dji_service(self):
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        dji_unit = (
            ROOT / "shared_files/aryaos/systemd/dronecot-dji.service"
        ).read_text()
        dji_defaults = (
            ROOT / "shared_files/aryaos/dronecot-dji.default"
        ).read_text()
        hil = (ROOT / "scripts/aryaos-test/tests/01-services.sh").read_text()
        image_check = (ROOT / "scripts/verify-image.sh").read_text()

        self.assertIn("EnvironmentFile=/etc/default/dronecot-dji", dji_unit)
        self.assertIn("ExecStart=/usr/bin/dronecot", dji_unit)
        self.assertNotIn("Alias=dronecot.service", dji_unit)
        self.assertIn("STATUS_APP=dronecot-dji", dji_defaults)
        self.assertIn("dronecot-dji.service", builder)
        self.assertIn("dronecot-dji.default", builder)
        self.assertIn("legacy_dji_config=/etc/default/dronecot", postinst)
        self.assertIn('if [ -n "${2:-}" ]', postinst)
        self.assertIn("systemctl mask dronecot.service", postinst)
        self.assertIn('== "masked"', hil)
        self.assertIn("ambiguous generic dronecot.service is masked", image_check)

    def test_overlay_keeps_network_gps_core_active(self):
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()

        self.assertIn("systemctl enable --now gpscot.service", postinst)
        self.assertIn("systemctl restart aryaos-serial-assign.service", postinst)

    def test_image_requires_in_process_reconnect_for_custom_clients(self):
        image_check = (ROOT / "scripts/verify-image.sh").read_text()
        hil_check = (
            ROOT / "scripts/aryaos-test/tests/05-packages.sh"
        ).read_text()

        for package, version in (
            ("pytak", "7.6.0"),
            ("gpscot", "2.0.1"),
            ("gdlcot", "2.0.1"),
            ("sikw00fcot", "1.0.2"),
        ):
            self.assertIn(
                f"require_pkg_version {package} {version}", image_check
            )
            self.assertIn(
                f"require_package_version {package} {version}", hil_check
            )

    def test_sikw00fcot_site_config_survives_package_upgrades(self):
        dropin = (
            ROOT
            / "shared_files/cotbridge/systemd/sikw00fcot.service.d/aryaos-config.conf"
        ).read_text()
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        verifier = (ROOT / "scripts/verify-image.sh").read_text()
        hil = (ROOT / "scripts/aryaos-test/tests/02-config.sh").read_text()

        self.assertIn("EnvironmentFile=\n", dropin)
        self.assertIn(
            "EnvironmentFile=-/etc/aryaos/aryaos-config.txt", dropin
        )
        self.assertIn("EnvironmentFile=/etc/default/sikw00fcot", dropin)
        self.assertIn("sikw00fcot.service.d/aryaos-config.conf", builder)
        self.assertIn("sikw00fcot.service.d/aryaos-config.conf", verifier)
        self.assertIn("sikw00fcot.service.d/aryaos-config.conf", hil)

    def test_adsbcot_site_config_survives_package_upgrades(self):
        """adsbcot must read the AryaOS site config (SENSOR_BEACON=0 by
        default) through a /etc/systemd/system drop-in, never a sed of the
        dpkg-owned vendor unit — a bench AryaOS box beaconed a sensor marker
        at lat/lon 0,0 ("Null Island") every 30s because that sed silently
        never held (cockpit-adsbcot's apt install reinstalls the vendor unit
        after the sed runs)."""
        dropin = (
            ROOT
            / "shared_files/adsbcot/systemd/adsbcot.service.d/aryaos-config.conf"
        ).read_text()
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        verifier = (ROOT / "scripts/verify-image.sh").read_text()
        hil = (ROOT / "scripts/aryaos-test/tests/02-config.sh").read_text()
        ansible_task = (
            ROOT / "stages/stage-adsbcot/tasks/adsbcot.yml"
        ).read_text()
        stage_run = (
            ROOT / "stages/stage-adsbcot/04-adsbcot/00-run.sh"
        ).read_text()
        stage_chroot = (
            ROOT / "stages/stage-adsbcot/04-adsbcot/01-run-chroot.sh"
        ).read_text()
        pytak_config = (ROOT / "stages/stage-pytak/tasks/config.yml").read_text()
        cotbridge_task = (
            ROOT / "stages/stage-cotbridge/tasks/cotbridge.yml"
        ).read_text()

        # The drop-in itself: site config first, service-local override wins.
        self.assertIn(
            "EnvironmentFile=-/etc/aryaos/aryaos-config.txt", dropin
        )
        self.assertIn("EnvironmentFile=/etc/default/adsbcot", dropin)

        # Wired into every delivery path: the production overlay .deb,
        # pi-gen image build (staged + installed, no chroot sed), the
        # Ansible live-apply role, verify-image.sh, and the bench HIL.
        self.assertIn(
            "adsbcot/systemd/adsbcot.service.d/aryaos-config.conf", builder
        )
        self.assertIn(
            "adsbcot.service.d/aryaos-config.conf",
            "\n".join([builder, verifier, hil, ansible_task]),
        )
        self.assertIn(
            'install -d -m 0755 "${ROOTFS_DIR}/etc/systemd/system/adsbcot.service.d"',
            stage_run,
        )
        self.assertIn(
            "adsbcot/systemd/adsbcot.service.d/aryaos-config.conf", stage_run
        )
        self.assertIn(
            "ansible.builtin.copy", ansible_task
        )
        self.assertIn(
            "adsbcot/systemd/adsbcot.service.d/aryaos-config.conf", ansible_task
        )

        # The fragile approach must be gone everywhere it used to live: a
        # sed/lineinfile of /lib/systemd/system/adsbcot.service, run from
        # three different places (two of which ran before the adsbcot
        # package even existed, in stage-pytak and stage-cotbridge).
        self.assertNotIn(
            'sed --follow-symlinks -i -E -e "/\\[Service\\]/a '
            'EnvironmentFile=/etc/aryaos/aryaos-config.txt" '
            "/lib/systemd/system/adsbcot.service",
            stage_chroot,
        )
        for fragile_source, label in (
            (pytak_config, "stage-pytak config.yml"),
            (cotbridge_task, "stage-cotbridge cotbridge.yml"),
            (ansible_task, "stage-adsbcot adsbcot.yml"),
        ):
            self.assertNotIn(
                "path: /lib/systemd/system/adsbcot.service",
                fragile_source,
                f"{label} still lineinfile-patches the vendor unit directly",
            )

        # verify-image.sh must check the unit is actually wired to read the
        # site config, not merely that the config file itself looks right.
        self.assertIn(
            "require_path /etc/systemd/system/adsbcot.service.d/aryaos-config.conf",
            verifier,
        )
        self.assertIn(
            "adsbcot drop-in inherits AryaOS site config", verifier
        )
        self.assertIn(
            "forbid_grep '^EnvironmentFile=/etc/aryaos/aryaos-config.txt$'",
            verifier,
        )
        self.assertIn(
            "no longer depends on a sed of the dpkg-owned vendor unit",
            verifier,
        )

    def test_cotbridge_stage_leaves_adsbcot_vendor_unit_untouched(self):
        """Run stage-cotbridge's real chroot script against a fake root.

        stage-pytak installs the adsbcot .deb BEFORE stage-cotbridge runs
        (STAGE_LIST order), so the vendor unit exists when this script's
        add_environment_file loop runs. It used to include adsbcot and
        wrote EnvironmentFile=/etc/aryaos/aryaos-config.txt into
        /lib/systemd/system/adsbcot.service, which verify-image.sh's
        forbid_grep rejects (main 73c1f3c5 push build). The PR run never
        builds an image, so only this test catches it before merge.
        """
        import os
        import re
        import subprocess
        import tempfile

        script = (
            ROOT / "stages/stage-cotbridge/00-install/01-run-chroot.sh"
        ).read_text()
        vendor_unit = (
            "[Unit]\nDescription=fixture\n\n[Service]\n"
            "ExecStart=/usr/bin/{svc}\n"
            "EnvironmentFile=/etc/default/{svc}\n"
            "Type=simple\n\n[Install]\nWantedBy=default.target\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            libdir = root / "lib/systemd/system"
            libdir.mkdir(parents=True)
            (root / "etc/systemd/system").mkdir(parents=True)
            src = root / "usr/src/cotbridge/systemd"
            (src / "cotbridge.service.d").mkdir(parents=True)
            (src / "sikw00fcot.service.d").mkdir(parents=True)
            for f in (
                "after-cotbridge.conf",
                "cotbridge.service.d/aryaos-config.conf",
                "sikw00fcot.service.d/aryaos-config.conf",
            ):
                (src / f).write_text("[Unit]\n")
            for svc in ("adsbcot", "aiscot"):
                (libdir / f"{svc}.service").write_text(
                    vendor_unit.format(svc=svc)
                )
            adsbcot_before = (libdir / "adsbcot.service").read_bytes()

            stubs = Path(tmp) / "bin"
            stubs.mkdir()
            for tool in ("systemctl", "usermod"):
                stub = stubs / tool
                stub.write_text("#!/bin/sh\nexit 0\n")
                stub.chmod(0o755)

            rooted = script
            for abs_path in (
                "/lib/systemd/system",
                "/etc/systemd/system",
                "/usr/src/cotbridge",
                "/etc/cotbridge.ini",
            ):
                rooted = rooted.replace(abs_path, f"{root}{abs_path}")
            run_script = Path(tmp) / "stage.sh"
            run_script.write_text(rooted)
            env = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}")
            result = subprocess.run(
                ["bash", str(run_script)],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            # The vendor unit stays byte-identical (verify-image.sh's
            # forbid_grep '^EnvironmentFile=/etc/aryaos/aryaos-config.txt$').
            adsbcot_after = (libdir / "adsbcot.service").read_bytes()
            self.assertEqual(adsbcot_before, adsbcot_after)
            self.assertIsNone(
                re.search(
                    r"^EnvironmentFile=/etc/aryaos/aryaos-config.txt$",
                    adsbcot_after.decode(),
                    re.M,
                )
            )
            # adsbcot still starts after COTBridge.
            self.assertTrue(
                (
                    root
                    / "etc/systemd/system/adsbcot.service.d/after-cotbridge.conf"
                ).is_file()
            )
            # Units without a drop-in keep their image-time wiring.
            aiscot = (libdir / "aiscot.service").read_text().splitlines()
            self.assertIn("EnvironmentFile=/etc/aryaos/aryaos-config.txt", aiscot)
            self.assertLess(
                aiscot.index("EnvironmentFile=/etc/aryaos/aryaos-config.txt"),
                aiscot.index("EnvironmentFile=/etc/default/aiscot"),
            )

    def test_overlay_packages_gateway_health_cli(self):
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        health = (ROOT / "shared_files/aryaos/aryaos-health").read_text()
        sudoers = (
            ROOT / "shared_files/aryaos/aryaos-gutcheck-health.sudoers"
        ).read_text()
        dropin = (
            ROOT
            / "shared_files/aryaos/systemd/gutcheck.service.d/aryaos-health.conf"
        ).read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        verifier = (ROOT / "scripts/verify-image.sh").read_text()

        self.assertIn(
            'aryaos-health" "/usr/local/sbin/aryaos-health"', builder
        )
        self.assertIn("aryaos-gutcheck-health.sudoers", builder)
        self.assertIn("gutcheck.service.d/aryaos-health.conf", builder)
        self.assertIn(
            "gutcheck ALL=(root) NOPASSWD: ARYAOS_GUTCHECK_HEALTH", sudoers
        )
        self.assertNotIn("ALL=(ALL)", sudoers)
        self.assertIn(
            "^Cmnd_Alias ARYAOS_GUTCHECK_HEALTH = "
            "/usr/local/sbin/aryaos-health --json$",
            verifier,
        )
        self.assertIn(
            r"^gutcheck ALL=\(root\) NOPASSWD: "
            r"ARYAOS_GUTCHECK_HEALTH$",
            verifier,
        )
        self.assertNotIn(
            "^gutcheck ALL=(root) NOPASSWD: ARYAOS_GUTCHECK_HEALTH$",
            verifier,
        )
        self.assertIn("/usr/local/sbin/aryaos-health --json", dropin)
        self.assertIn("cotbridge.service gutcheck.service lighttpd.service", postinst)
        self.assertIn('"UnitFileState"', health)
        self.assertIn('not in ("disabled", "unavailable")', health)
        for service in (
            "cotbridge", "gpscot", "lincot", "gutcheck", "adsbcot",
            "aiscot", "acarscot", "aprscot", "gdlcot", "dronecot-dji",
            "dronecot-dronescout", "dronecot-wifi", "dronecot-ble",
            "sikw00fcot", "sapientcot",
        ):
            self.assertIn(f'"{service}"', health)

    def test_overlay_orders_feeders_after_cotbridge(self):
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()

        for service in (
            "adsbcot",
            "aiscot",
            "gpscot",
            "acarscot",
            "dronecot-dronescout",
            "sikw00fcot",
            "lincot",
        ):
            self.assertIn(service, builder)
        self.assertIn(
            'after-cotbridge.conf" "/etc/systemd/system/${svc}.service.d/',
            builder,
        )

    def test_overlay_migrates_site_output_and_adsb_fields(self):
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        helper = (ROOT / "shared_files/aryaos/aryaos-site-output").read_text()
        verifier = (ROOT / "scripts/verify-image.sh").read_text()
        hil = (ROOT / "scripts/aryaos-test/tests/02-config.sh").read_text()

        for key in (
            "ARYAOS_COT_OUTPUT_URL",
            "ARYAOS_ADSB_1090_SOURCE",
            "ARYAOS_ADSB_1090_DEVICE",
            "ARYAOS_UAT_978_DEVICE",
        ):
            self.assertIn(key, postinst)
        self.assertIn("--device-type modesbeast", postinst)
        self.assertIn("usb-Raspberry_Pi_Pico_", postinst)
        self.assertIn("ARYAOS_ADSB_1090_SOURCE=adsbee", postinst)
        self.assertIn('aryaos-site-output" "/usr/local/sbin/aryaos-site-output', builder)
        self.assertIn("aryaos-site-output --migrate", postinst)
        self.assertIn("LEGACY_SECTIONS", helper)
        self.assertIn('cp.set(legacy, "enabled", "false")', helper)
        for check in (verifier, hil):
            self.assertIn("lane:site-output", check)
            self.assertNotIn("lane:local-to-mesh", check)
            self.assertNotIn("lane:local-to-takserver", check)

    def test_lighttpd_private_devices_exposes_only_pi_firmware_commands(self):
        dropin = (
            ROOT
            / "shared_files/aryaos/systemd/lighttpd.service.d/aryaos-netlink.conf"
        ).read_text()

        self.assertIn("BindReadOnlyPaths=-/dev/vcio_gencmd", dropin)
        self.assertIn("DeviceAllow=/dev/vcio_gencmd rw", dropin)
        self.assertNotIn("PrivateDevices=false", dropin)

    def test_cockpit_branding_packages_canonical_aryaos_mark(self):
        css = (ROOT / "shared_files/aryaos/cockpit/branding.css").read_text()
        mark = (ROOT / "docs/brand/logo/mark-aryaos-rev.svg").read_text()
        builder = (ROOT / "scripts/build-aryaos-overlay-deb.sh").read_text()
        postinst = (ROOT / "packaging/aryaos-overlay/postinst").read_text()
        workflow = (ROOT / ".github/workflows/pi-gen.yml").read_text()

        self.assertIn('url("mark-aryaos-rev.svg")', css)
        self.assertIn("#e4610f", css.lower())
        self.assertNotIn('content: "A"', css)
        self.assertIn('viewBox="0 0 78 50"', mark)
        self.assertIn("#E4610F", mark)
        self.assertIn("docs/brand/logo/mark-aryaos-rev.svg", builder)
        self.assertEqual(postinst.count("mark-aryaos-rev.svg"), 5)
        self.assertIn(
            "${{ github.workspace }}/docs/brand:${{ github.workspace }}/docs/brand:ro",
            workflow,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
