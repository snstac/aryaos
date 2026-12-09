#!/bin/bash -e
# 00-run.sh
#
# Establishes base configuration for AryaOS on the build machine.
#
# Copyright Sensors & Signals LLC https://www.snstac.com/
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

# pi-gen config exports SHARED_FILES (see repo config / config.docker), but some
# invocations do not propagate it into stage scripts. Without it,
# "${SHARED_FILES}/aryaos/..." becomes "/aryaos/..." and installs fail.
if [[ -z "${SHARED_FILES:-}" || ! -d "${SHARED_FILES}" ]]; then
	if [[ -d "/aryaos/shared_files" ]]; then
		SHARED_FILES="/aryaos/shared_files"
	else
		SHARED_FILES="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/shared_files"
	fi
fi
export SHARED_FILES

## AryaOS overlay Debian package: keep the appliance-owned files installable via dpkg
## as well as by the legacy pi-gen copy path below.
install -d -m 0755 "${ROOTFS_DIR}/usr/src"
REPO_ROOT="$(cd "${SHARED_FILES}/.." && pwd)"
if [[ -x "${REPO_ROOT}/scripts/build-aryaos-overlay-deb.sh" ]]; then
	ARYAOS_DEB_OUT_DIR="${ROOTFS_DIR}/usr/src" "${REPO_ROOT}/scripts/build-aryaos-overlay-deb.sh"
	OVERLAY_DEB="$(find "${ROOTFS_DIR}/usr/src" -maxdepth 1 -name 'aryaos-overlay_*_all.deb' | sort | tail -n1)"
	if [[ -n "${OVERLAY_DEB}" ]]; then
		cp -f "${OVERLAY_DEB}" "${ROOTFS_DIR}/usr/src/aryaos-overlay.deb"
	fi
fi


# Common

## Copy the AryaOS banner files to /etc/
install -v -m 0644 "${SHARED_FILES}/aryaos/motd" "${ROOTFS_DIR}/etc/motd"
install -v -m 0644 "${SHARED_FILES}/aryaos/issue" "${ROOTFS_DIR}/etc/issue"
install -v -m 0644 "${SHARED_FILES}/aryaos/issue.net" "${ROOTFS_DIR}/etc/issue.net"
# OpenSSH banner text needs CRLF so Windows returns to column zero before its
# password prompt. Source remains normal LF for repository tooling.
sed -i 's/\r$//; s/$/\r/' "${ROOTFS_DIR}/etc/issue.net"
install -v -m 0644 "${SHARED_FILES}/aryaos/aryaos-release" "${ROOTFS_DIR}/etc/aryaos-release"
install -v -m 0644 "${SHARED_FILES}/aryaos/aryaos-version" "${ROOTFS_DIR}/etc/aryaos-version"
install -v -m 0644 "${SHARED_FILES}/aryaos/README-aryaos.txt" "${ROOTFS_DIR}/"

## Copy the AryaOS sudoers file to /etc/sudoers.d/aryaos
install -v -m 0400 "${SHARED_FILES}/aryaos/aryaos.sudoers" "${ROOTFS_DIR}/etc/sudoers.d/aryaos"
## Copy the AryaOS configuration file to /etc/aryaos/
mkdir -p "${ROOTFS_DIR}/etc/aryaos/"
install -v -m 0644 "${SHARED_FILES}/aryaos/aryaos-config.txt" "${ROOTFS_DIR}/etc/aryaos/"
install -d -m 0755 "${ROOTFS_DIR}/usr/local/sbin"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-import-tak-dp" "${ROOTFS_DIR}/usr/local/sbin/aryaos-import-tak-dp"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-tak-dp-importd" "${ROOTFS_DIR}/usr/local/sbin/aryaos-tak-dp-importd"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-tak-dp-import" "${ROOTFS_DIR}/usr/local/sbin/aryaos-tak-dp-import"
install -D -v -m 0644 "${SHARED_FILES}/aryaos/aryaos_cot_target.py" "${ROOTFS_DIR}/usr/lib/python3/dist-packages/aryaos_cot_target.py"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-site-output" "${ROOTFS_DIR}/usr/local/sbin/aryaos-site-output"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-health" "${ROOTFS_DIR}/usr/local/sbin/aryaos-health"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-time-bootstrap" "${ROOTFS_DIR}/usr/local/sbin/aryaos-time-bootstrap"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-web-tls-init" "${ROOTFS_DIR}/usr/local/sbin/aryaos-web-tls-init"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-lincot-remarks" "${ROOTFS_DIR}/usr/local/sbin/aryaos-lincot-remarks"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-cot-detail" "${ROOTFS_DIR}/usr/local/sbin/aryaos-cot-detail"
install -d -m 0755 "${ROOTFS_DIR}/etc/systemd/system"
for unit in aryaos-ipv4ll-apply.service aryaos-time-floor.service aryaos-time-bootstrap.service aryaos-time-ready.target aryaos-time-refresh.service aryaos-time-refresh.path aryaos-time-refresh.timer aryaos-web-tls-init.service; do
	install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/${unit}" \
		"${ROOTFS_DIR}/etc/systemd/system/${unit}"
done
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-tak-dp-importd.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-tak-dp-importd.service"

## Raspberry Pi: raise USB host current where firmware supports it (multi-SDR loads)
ARYAOS_USB_FRAG="${SHARED_FILES}/aryaos/boot/firmware/aryaos-usb-power.fragment"
if [[ -f "${ARYAOS_USB_FRAG}" ]]; then
	ARYAOS_USB_MARKER="# --- AryaOS: USB peripheral power ---"
	for cfg in "${ROOTFS_DIR}/boot/firmware/config.txt" "${ROOTFS_DIR}/boot/config.txt"; do
		if [[ ! -f "${cfg}" ]]; then
			continue
		fi
		if grep -qF "${ARYAOS_USB_MARKER}" "${cfg}" 2>/dev/null; then
			break
		fi
		cat "${ARYAOS_USB_FRAG}" >>"${cfg}"
		echo "Appended AryaOS USB power settings to ${cfg}"
		break
	done
fi

## Get throttled status on Raspberry Pi
install -v -m 0755 "${SHARED_FILES}/aryaos/get_throttled.sh" "${ROOTFS_DIR}/usr/local/sbin/"


# Hardening (release and lab builds alike; lab differs only in access, not posture)

## sshd: tightened defaults, password auth stays on (published default password
## is force-expired at first login — see aryaos-firstboot.sh).
install -d -m 0755 "${ROOTFS_DIR}/etc/ssh/sshd_config.d"
install -v -m 0644 "${SHARED_FILES}/aryaos/sshd/50-aryaos.conf" "${ROOTFS_DIR}/etc/ssh/sshd_config.d/50-aryaos.conf"

## Kernel/network sysctl hardening
install -v -m 0644 "${SHARED_FILES}/aryaos/sysctl/90-aryaos-hardening.conf" "${ROOTFS_DIR}/etc/sysctl.d/90-aryaos-hardening.conf"

## fail2ban: SSH brute-force protection (systemd backend)
install -d -m 0755 "${ROOTFS_DIR}/etc/fail2ban/jail.d"
install -v -m 0644 "${SHARED_FILES}/aryaos/fail2ban/aryaos.local" "${ROOTFS_DIR}/etc/fail2ban/jail.d/aryaos.local"

## unattended-upgrades: Debian security fixes auto-applied; snstac stack manual
install -d -m 0755 "${ROOTFS_DIR}/etc/apt/apt.conf.d"
install -v -m 0644 "${SHARED_FILES}/aryaos/apt/20auto-upgrades" "${ROOTFS_DIR}/etc/apt/apt.conf.d/20auto-upgrades"
install -v -m 0644 "${SHARED_FILES}/aryaos/apt/52unattended-upgrades-aryaos" "${ROOTFS_DIR}/etc/apt/apt.conf.d/52unattended-upgrades-aryaos"

## firewalld: explicit inbound allowlist (Cockpit Networking -> Firewall manages it)
install -d -m 0755 "${ROOTFS_DIR}/etc/firewalld/services" "${ROOTFS_DIR}/etc/firewalld/zones"
for svc_xml in "${SHARED_FILES}/aryaos/firewalld/services/"*.xml; do
	install -v -m 0644 "${svc_xml}" "${ROOTFS_DIR}/etc/firewalld/services/"
done
for zone_xml in "${SHARED_FILES}/aryaos/firewalld/zones/"*.xml; do
	install -v -m 0644 "${zone_xml}" "${ROOTFS_DIR}/etc/firewalld/zones/"
done
# chrony drop-in: GPS-disciplined NTP + serve time to the local networks.
install -v -D -m 0644 "${SHARED_FILES}/aryaos/chrony/aryaos.conf" "${ROOTFS_DIR}/etc/chrony/conf.d/aryaos.conf"

# GNSS pulse-per-second discipline. The packaged drop-in above gives chrony
# gpsd's NMEA time (SHM), good to about a millisecond; the PPS edge is what
# takes a node from "synced" to usable for time-difference work between boxes.
# It cannot be a static config line because the PPS device number is not stable
# — on a Pi 5 with a USB GPS, /dev/pps0 is the Ethernet PHY clock (ptp0) and the
# GPS pulse is /dev/pps1 (acm0) — so a helper picks it by name at boot.
install -v -D -m 0755 "${SHARED_FILES}/aryaos/aryaos-time-pps" \
	"${ROOTFS_DIR}/usr/local/sbin/aryaos-time-pps"
install -v -D -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-time-pps.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-time-pps.service"
install -v -D -m 0644 \
	"${SHARED_FILES}/aryaos/systemd/bluetooth.service.d/aryaos-directory-mode.conf" \
	"${ROOTFS_DIR}/etc/systemd/system/bluetooth.service.d/aryaos-directory-mode.conf"
install -v -D -m 0644 \
	"${SHARED_FILES}/aryaos/modules-load.d/lighttpd-mod-openssl.conf" \
	"${ROOTFS_DIR}/etc/modules-load.d/lighttpd-mod-openssl.conf"
install -v -D -m 0644 \
	"${SHARED_FILES}/aryaos/systemd/gdlcot.service.d/aryaos-multicast.conf" \
	"${ROOTFS_DIR}/etc/systemd/system/gdlcot.service.d/aryaos-multicast.conf"
install -v -D -m 0644 \
	"${SHARED_FILES}/aryaos/systemd/NetworkManager-wait-online.service.d/aryaos.conf" \
	"${ROOTFS_DIR}/etc/systemd/system/NetworkManager-wait-online.service.d/aryaos.conf"
install -v -D -m 0644 \
	"${SHARED_FILES}/cotbridge/systemd/sikw00fcot.service.d/aryaos-config.conf" \
	"${ROOTFS_DIR}/etc/systemd/system/sikw00fcot.service.d/aryaos-config.conf"
# Re-trigger the helper when a PPS device appears: a USB GPS enumerates
# asynchronously, so a boot-time-only run loses the race.
install -v -D -m 0644 "${SHARED_FILES}/aryaos/udev/99-aryaos-pps.rules" \
	"${ROOTFS_DIR}/etc/udev/rules.d/99-aryaos-pps.rules"
# Re-run aryaos-serial-assign when a USB-serial port is added after boot: it
# only probes /dev/serial/by-id at boot, and Debian's own gpsd udev rule for
# the CP2102N (10c4:ea60) ships commented out, so a GNSS puck hot-plugged
# later never reached gpsd without a manual restart.
install -v -D -m 0755 "${SHARED_FILES}/aryaos/aryaos-serial-hotplug" \
	"${ROOTFS_DIR}/usr/local/sbin/aryaos-serial-hotplug"
install -v -D -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-serial-hotplug.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-serial-hotplug.service"
install -v -D -m 0644 "${SHARED_FILES}/aryaos/udev/99-aryaos-serial-hotplug.rules" \
	"${ROOTFS_DIR}/etc/udev/rules.d/99-aryaos-serial-hotplug.rules"

# Stop hopeless sensor units from crash-looping forever (and from hiding the
# fact, since a unit that restarts endlessly never enters `failed`).
for _u in readsb dump1090-fa dump978-fa adsbcot gdlcot ais-catcher aiscot \
	dronecot dronecot-wifi dronecot-ble dronecot-dronescout sikw00fcot sapientcot; do
	install -v -D -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-startlimit.conf" \
		"${ROOTFS_DIR}/etc/systemd/system/${_u}.service.d/aryaos-startlimit.conf"
done

## One-click updates: helper + oneshot unit (driven by Cockpit -> AryaOS Site)
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-update" "${ROOTFS_DIR}/usr/local/sbin/aryaos-update"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-update.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-update.service"

## Field support helpers (driven by Cockpit -> AryaOS Site)
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-support-bundle" "${ROOTFS_DIR}/usr/local/sbin/aryaos-support-bundle"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-set-nodered-password" "${ROOTFS_DIR}/usr/local/sbin/aryaos-set-nodered-password"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-sdr" "${ROOTFS_DIR}/usr/local/sbin/aryaos-sdr"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-role" "${ROOTFS_DIR}/usr/local/sbin/aryaos-role"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-capability-scan" "${ROOTFS_DIR}/usr/local/sbin/aryaos-capability-scan"

## Lifecycle helpers: backup/restore, factory reset, zeroize (Cockpit-driven)
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-config-backup" "${ROOTFS_DIR}/usr/local/sbin/aryaos-config-backup"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-factory-reset" "${ROOTFS_DIR}/usr/local/sbin/aryaos-factory-reset"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-zeroize" "${ROOTFS_DIR}/usr/local/sbin/aryaos-zeroize"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-state" "${ROOTFS_DIR}/usr/local/sbin/aryaos-state"
install -v -d -m 0755 "${ROOTFS_DIR}/usr/share/aryaos/state"
install -v -m 0644 "${SHARED_FILES}/aryaos/state/schema.json" "${ROOTFS_DIR}/usr/share/aryaos/state/schema.json"
install -v -m 0644 "${SHARED_FILES}/aryaos/state/safe-mode.json" "${ROOTFS_DIR}/usr/share/aryaos/state/safe-mode.json"
install -v -m 0644 "${SHARED_FILES}/aryaos/state/emcon.json" "${ROOTFS_DIR}/usr/share/aryaos/state/emcon.json"
install -v -m 0644 "${SHARED_FILES}/aryaos/state/zeroize.json" "${ROOTFS_DIR}/usr/share/aryaos/state/zeroize.json"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-factory-reset.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-factory-reset.service"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-zeroize.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-zeroize.service"

## Spectrum survey: band-occupancy measurement with any SoapySDR receiver.
# Not a decoder and not a service -- an operator-invoked instrument. It answers
# "which bands are busy here" on a box whose SDR has no applicable decoder, or
# where the decoders have nothing in range to hear. Installed in sbin next to
# the other aryaos-* tools; no unit, nothing enabled.
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-spectrum-survey" \
	"${ROOTFS_DIR}/usr/local/sbin/aryaos-spectrum-survey"

## ACARS decoder unit. acarsdec's own package ships only the binary -- upstream
# has no service -- so the unit and its defaults come from here, mirroring the
# readsb/adsbcot split where the decoder and the CoT gateway are separate units.
# Installed disabled; the `acars` capability turns both on together.
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/acarsdec.service" \
	"${ROOTFS_DIR}/etc/systemd/system/acarsdec.service"
install -v -m 0644 "${SHARED_FILES}/aryaos/acarsdec.default" \
	"${ROOTFS_DIR}/etc/default/acarsdec"

## NBFM demodulator: the missing front end for every audio-domain decoder on a
# non-RTL radio. direwolf (APRS) and multimon-ng (POCSAG/FLEX/AFSK) consume PCM,
# and the usual source is rtl_fm, which only speaks to RTL dongles. Debian
# packages no SoapySDR equivalent, so this is it. Operator-invoked, no unit.
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-sdr-fm" \
	"${ROOTFS_DIR}/usr/local/sbin/aryaos-sdr-fm"

## Radios: WiFi hotspot control + EMCON/radio-silence (Cockpit-driven)
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-radio" "${ROOTFS_DIR}/usr/local/sbin/aryaos-radio"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-radio-silence.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-radio-silence.service"
# EMCON gate: comitup/bt-pan/bt-ready must not start (and un-block the radios)
# while /etc/aryaos/emcon exists.
for svc in comitup aryaos-bt-pan aryaos-bt-ready; do
	install -v -D -m 0644 "${SHARED_FILES}/aryaos/systemd/${svc}.service.d/emcon.conf" \
		"${ROOTFS_DIR}/etc/systemd/system/${svc}.service.d/emcon.conf"
done

## Fail-safe: brownout / crash-loop "safe mode". If the box reboots repeatedly
## without staying up (weak PSU / PoE brown-out under load), it powers off USB
## peripherals and withholds the sensor services so it boots clean and stays
## reachable for an admin. Cockpit-driven exit; auto-latches via crash-guard.
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-safe-mode" "${ROOTFS_DIR}/usr/local/sbin/aryaos-safe-mode"
install -v -d -m 0755 "${ROOTFS_DIR}/var/lib/aryaos"
for unit in aryaos-crash-guard.service aryaos-safe-mode.service aryaos-boot-stable.service aryaos-boot-stable.timer; do
	install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/${unit}" \
		"${ROOTFS_DIR}/etc/systemd/system/${unit}"
done
# Safe-mode gate: sensor/SDR services must not start while /etc/aryaos/safe-mode
# exists (kept in sync with aryaos-safe-mode MANAGED_UNITS / aryaos-role).
for svc in readsb dump1090-fa dump978-fa adsbcot gdlcot ais-catcher aiscot aprscot acarsdec acarscot dronecot-dji dronecot-wifi dronecot-ble dronecot-dronescout sikw00fcot sapientcot; do
	install -v -D -m 0644 "${SHARED_FILES}/aryaos/systemd/safe-mode.conf" \
		"${ROOTFS_DIR}/etc/systemd/system/${svc}.service.d/safe-mode.conf"
done

## Serial assignment: identify GPS vs AIS/dAISy by their serial protocol and wire
## gpsd/ais-catcher to the right by-id device at boot (robust to adapter/enum
## changes) — the serial analogue of aryaos-sdr's EEPROM-serial pinning.
# Operator handle on locally recorded CoT tracks (cotbridge recorder): how much
# is stored, over what period, and purge on demand. Recordings are also cleared
# by aryaos-factory-reset and aryaos-zeroize.
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-tracks" "${ROOTFS_DIR}/usr/local/sbin/aryaos-tracks"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-tracks-query" "${ROOTFS_DIR}/usr/local/sbin/aryaos-tracks-query"

install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-serial-assign" "${ROOTFS_DIR}/usr/local/sbin/aryaos-serial-assign"
install -v -D -m 0755 "${SHARED_FILES}/aryaos/aryaos-serial-classify" \
	"${ROOTFS_DIR}/usr/local/libexec/aryaos/aryaos-serial-classify"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-serial-assign.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-serial-assign.service"

## Network SDR sharing (on-demand via `aryaos-sdr share`; NOT enabled by default,
## firewall NOT opened — see the network-SDR docs). rtl_tcp per-dongle template +
## SoapyRemote (all SoapySDR devices); firewalld service defs auto-install above.
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-rtltcp@.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-rtltcp@.service"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-soapyremote.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-soapyremote.service"
## SDR re-tasking (aryaos-sdr task): RTL-mode AIS unit + boot re-apply of
## persisted per-dongle jobs (/etc/aryaos/sdr-tasks).
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/ais-catcher-rtl@.service" \
	"${ROOTFS_DIR}/etc/systemd/system/ais-catcher-rtl@.service"
# Generic AIS decoder for any SDR (RTL/Airspy/HackRF/Lime) via aryaos-sdr task ais.
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-ais-sdr.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-ais-sdr.service"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-sdr-tasks.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-sdr-tasks.service"

## APRS over RF (aryaos-sdr task <index> aprs): rtl_fm + Dire Wolf decode 144.39
## MHz to a KISS TNC, which aprscot reads and forwards to cotbridge as CoT. The
## direwolf + aprscot packages are installed in stage-aiscot (apt). Off by default
## (task-driven). aprscot.default points aprscot at the local KISS TNC (offline,
## not APRS-IS). aprscot's own service/config come from its deb; the KISS drop-in
## and COT_URL inheritance are wired in stage-aiscot.
install -v -m 0644 "${SHARED_FILES}/aryaos/direwolf.conf" "${ROOTFS_DIR}/etc/aryaos/direwolf.conf"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-direwolf@.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-direwolf@.service"
# Stage the aprscot KISS drop-in into the rootfs; stage-aiscot (chroot, where
# shared_files is not mounted) copies it over /etc/default/aprscot AFTER the
# aprscot deb lands (so it wins over the deb's APRS-IS default).
install -v -D -m 0644 "${SHARED_FILES}/aryaos/aprscot.default" \
	"${ROOTFS_DIR}/usr/share/aryaos/aprscot.default"

## SAPIENT C-UAS (sapientcot): SAPIENT (BSI Flex 335) DetectionReports -> CoT.
## sapientcot + its sapient-msg python dep are installed in stage-aiscot (apt +
## pip). Stage the config into the rootfs; the chroot copies it over
## /etc/default/sapientcot after the deb lands (same pattern as aprscot.default).
install -v -D -m 0644 "${SHARED_FILES}/aryaos/sapientcot.default" \
	"${ROOTFS_DIR}/usr/share/aryaos/sapientcot.default"

## SpyServer (Airspy) network sharing (aryaos-sdr share <n> spyserver). Runtime
## (config template, per-dongle wrapper, unit) always ships; the proprietary
## spyserver binary is fetched at build (not in apt) and is best-effort — a
## no-binary image simply reports the mode unavailable (unit ConditionPathExists).
install -v -D -m 0644 "${SHARED_FILES}/aryaos/spyserver.config.tmpl" \
	"${ROOTFS_DIR}/usr/share/aryaos/spyserver.config.tmpl"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-spyserver-run" \
	"${ROOTFS_DIR}/usr/local/sbin/aryaos-spyserver-run"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/aryaos-spyserver@.service" \
	"${ROOTFS_DIR}/etc/systemd/system/aryaos-spyserver@.service"
# Proprietary binary: aarch64 only. Non-fatal on fetch failure (offline builder,
# airspy.com down) — the share mode is then unavailable, not a broken build.
SPYSERVER_URL="${ARYAOS_SPYSERVER_URL:-https://airspy.com/downloads/spyserver-arm64.tgz}"
SPYSERVER_TMP="$(mktemp -d)"
if curl -fsSL -m 120 "${SPYSERVER_URL}" -o "${SPYSERVER_TMP}/ss.tgz" 2>/dev/null \
	&& tar xzf "${SPYSERVER_TMP}/ss.tgz" -C "${SPYSERVER_TMP}" spyserver 2>/dev/null; then
	install -v -m 0755 "${SPYSERVER_TMP}/spyserver" "${ROOTFS_DIR}/usr/bin/spyserver"
	echo "AryaOS: installed SpyServer binary from ${SPYSERVER_URL}"
else
	echo "AryaOS: WARNING — could not fetch SpyServer (${SPYSERVER_URL}); 'aryaos-sdr share N spyserver' will be unavailable on this image." >&2
fi
rm -rf "${SPYSERVER_TMP}"

## Media longevity: zram swap (compressed RAM swap instead of a swapfile) +
## the packaged cotbridge.ini default (source of truth for factory reset).
install -v -m 0644 "${SHARED_FILES}/aryaos/zram-generator.conf" "${ROOTFS_DIR}/etc/systemd/zram-generator.conf"
install -v -D -m 0644 "${SHARED_FILES}/aryaos/rpi-swap-aryaos.conf" \
	"${ROOTFS_DIR}/etc/rpi/swap.conf.d/90-aryaos.conf"
install -v -D -m 0644 "${SHARED_FILES}/cotbridge/cotbridge.ini" "${ROOTFS_DIR}/usr/share/aryaos/defaults/cotbridge.ini"

## gpsd: USB GNSS defaults (see shared_files/aryaos/gpsd.default)
install -v -m 0644 "${SHARED_FILES}/aryaos/gpsd.default" "${ROOTFS_DIR}/etc/default/gpsd"

## Stamp the build commit so the box can fetch its own release image for an
## offline backup (aryaos-image-download matches the release tag by this SHA).
## The release tag is generated post-build, but it embeds this short SHA.
# ARYAOS_BUILD_SHA is passed into the pi-gen Docker container by the workflow
# via `docker-opts: -e ARYAOS_BUILD_SHA=...` (GITHUB_ENV does NOT cross into the
# container). Fall back to git only for local (non-container) builds.
BUILD_SHA="${ARYAOS_BUILD_SHA:-$(git -C "$(dirname "${SHARED_FILES}")" rev-parse HEAD 2>/dev/null || echo unknown)}"
install -v -d -m 0755 "${ROOTFS_DIR}/etc/aryaos"
printf '%s %s\n' "${BUILD_SHA}" "${ARYAOS_BUILD_REF:-${GITHUB_REF_NAME:-main}}" > "${ROOTFS_DIR}/etc/aryaos/image-commit"

## Helper: pull down this box's own image (.img.xz) for an offline backup copy.
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-image-download" "${ROOTFS_DIR}/usr/local/sbin/aryaos-image-download"


# UUID

## First-boot DEVICE_SUFFIX and hostname (aryaos-xxxx)
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-device-suffix.sh" "${ROOTFS_DIR}/usr/local/sbin/"
install -v -m 0755 "${SHARED_FILES}/aryaos/aryaos-firstboot.sh" "${ROOTFS_DIR}/usr/local/sbin/"
install -v -m 0644 "${SHARED_FILES}/aryaos/aryaos-firstboot.service" "${ROOTFS_DIR}/etc/systemd/system/"


# Portal

mkdir -p "${ROOTFS_DIR}/var/www/"

rsync -va "${SHARED_FILES}/aryaos/html/" "${ROOTFS_DIR}/var/www/html/"
chmod 0655 "${ROOTFS_DIR}/var/www/html"


## Portal status CGI (JSON) for the landing page — no Node-RED
install -d -m 0755 "${ROOTFS_DIR}/usr/lib/cgi-bin"
install -v -m 0755 "${SHARED_FILES}/aryaos/cgi-bin/aryaos-portal-status" "${ROOTFS_DIR}/usr/lib/cgi-bin/aryaos-portal-status"
# aryaos-tak-dp-upload CGI intentionally NOT installed — mutating TAK import moved
# to the authenticated Cockpit backend aryaos-tak-dp-import (see /usr/local/sbin).
install -v -m 0755 "${SHARED_FILES}/aryaos/cgi-bin/aryaos-neighbors" "${ROOTFS_DIR}/usr/lib/cgi-bin/aryaos-neighbors"

## Lab access (ARYAOS_LAB_ACCESS=1 only): trust aryaos-dev-lab.pub for user pi and
## grant pi passwordless sudo. Release builds (default) get neither — see
## shared_files/aryaos/ssh/README.md and docs/build.md.
if [[ "${ARYAOS_LAB_ACCESS:-0}" == "1" ]]; then
	install -v -m 0400 "${SHARED_FILES}/aryaos/aryaos-lab.sudoers" "${ROOTFS_DIR}/etc/sudoers.d/aryaos-lab"
fi

LAB_PUB="${SHARED_FILES}/aryaos/ssh/aryaos-dev-lab.pub"
if [[ "${ARYAOS_LAB_ACCESS:-0}" == "1" && -f "${LAB_PUB}" ]]; then
	install -d -m 0700 "${ROOTFS_DIR}/home/pi/.ssh"
	AK="${ROOTFS_DIR}/home/pi/.ssh/authorized_keys"
	touch "${AK}"
	PUB_LINE="$(tr -d '\r' < "${LAB_PUB}" | head -n1)"
	if ! grep -qF "${PUB_LINE}" "${AK}" 2>/dev/null; then
		{
			echo ""
			echo "# aryaos-dev-lab (see shared_files/aryaos/ssh/README.md)"
			cat "${LAB_PUB}"
			echo ""
		} >> "${AK}"
	fi
	chmod 0600 "${AK}"
	# Raspberry Pi OS: user pi is typically UID/GID 1000
	chown -R 1000:1000 "${ROOTFS_DIR}/home/pi/.ssh"
fi


# Recorder

## Copy Recorder configuration files to lighttpd conf-available
install -v -m 0644 "${SHARED_FILES}/aryaos/99-aryaos-recorder.conf" "${ROOTFS_DIR}/etc/lighttpd/conf-available/"

## Symlink Recorder configuration files to lighttpd conf-enabled
ln -sf /etc/lighttpd/conf-available/99-aryaos-recorder.conf "${ROOTFS_DIR}/etc/lighttpd/conf-enabled/99-aryaos-recorder.conf"
## FIXME Deprecated hard-copy of 99-aryaos-recorder.conf
## install -v -m 755 "${SHARED_FILES}/aryaos/99-aryaos-recorder.conf" "${ROOTFS_DIR}/etc/lighttpd/conf-enabled/"


# Cockpit behind HTTPS (lighttpd terminates TLS; cockpit-ws loopback HTTP only)

mkdir -p "${ROOTFS_DIR}/etc/cockpit"
install -v -m 0644 "${SHARED_FILES}/aryaos/cockpit.conf" "${ROOTFS_DIR}/etc/cockpit/cockpit.conf"

mkdir -p "${ROOTFS_DIR}/etc/systemd/system/cockpit.socket.d"
install -v -m 0644 "${SHARED_FILES}/aryaos/cockpit.socket-listen.conf" "${ROOTFS_DIR}/etc/systemd/system/cockpit.socket.d/listen.conf"

install -v -m 0644 "${SHARED_FILES}/aryaos/95-aryaos-cockpit-https.conf" "${ROOTFS_DIR}/etc/lighttpd/conf-available/"
ln -sf /etc/lighttpd/conf-available/95-aryaos-cockpit-https.conf "${ROOTFS_DIR}/etc/lighttpd/conf-enabled/95-aryaos-cockpit-https.conf"

for m in openssl proxy redirect cgi deflate; do
	if [[ -f "${ROOTFS_DIR}/etc/lighttpd/conf-available/10-${m}.conf" ]]; then
		ln -sf "/etc/lighttpd/conf-available/10-${m}.conf" "${ROOTFS_DIR}/etc/lighttpd/conf-enabled/10-${m}.conf"
	fi
done

shopt -s nullglob
setenv_found=0
for f in "${ROOTFS_DIR}/etc/lighttpd/conf-available/"*-setenv.conf; do
	setenv_found=1
	bn="$(basename "${f}")"
	ln -sf "/etc/lighttpd/conf-available/${bn}" "${ROOTFS_DIR}/etc/lighttpd/conf-enabled/${bn}"
done
shopt -u nullglob
if [[ "${setenv_found}" -eq 0 ]]; then
	install -v -m 0644 "${SHARED_FILES}/aryaos/94-aryaos-setenv-module.conf" "${ROOTFS_DIR}/etc/lighttpd/conf-available/"
	ln -sf /etc/lighttpd/conf-available/94-aryaos-setenv-module.conf "${ROOTFS_DIR}/etc/lighttpd/conf-enabled/94-aryaos-setenv-module.conf"
fi

install -d -m 0755 "${ROOTFS_DIR}/etc/lighttpd/ssl"
if [[ -r "${ROOTFS_DIR}/etc/ssl/certs/ssl-cert-snakeoil.pem" && -r "${ROOTFS_DIR}/etc/ssl/private/ssl-cert-snakeoil.key" ]]; then
	umask 077
	cat "${ROOTFS_DIR}/etc/ssl/certs/ssl-cert-snakeoil.pem" "${ROOTFS_DIR}/etc/ssl/private/ssl-cert-snakeoil.key" \
		> "${ROOTFS_DIR}/etc/lighttpd/ssl/snakeoil-combined.pem.tmp"
	mv -f "${ROOTFS_DIR}/etc/lighttpd/ssl/snakeoil-combined.pem.tmp" "${ROOTFS_DIR}/etc/lighttpd/ssl/snakeoil-combined.pem"
	chmod 0640 "${ROOTFS_DIR}/etc/lighttpd/ssl/snakeoil-combined.pem"
	# Use GID from the image's /etc/group: host-side chgrp ssl-cert often fails (host has no ssl-cert).
	if ssl_cert_gid="$(awk -F: '$1 == "ssl-cert" {print $3; exit}' "${ROOTFS_DIR}/etc/group")" && [[ -n "${ssl_cert_gid}" ]]; then
		chown "root:${ssl_cert_gid}" "${ROOTFS_DIR}/etc/lighttpd/ssl/snakeoil-combined.pem" || true
	fi
fi


## systemd: allow AF_NETLINK in lighttpd (portal CGI runs "ip" / iproute2 netlink)
install -d -m 0755 "${ROOTFS_DIR}/etc/systemd/system/lighttpd.service.d"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/lighttpd.service.d/aryaos-netlink.conf" \
	"${ROOTFS_DIR}/etc/systemd/system/lighttpd.service.d/aryaos-netlink.conf"

## systemd: gpsd control socket group-readable (portal CGI runs gpspipe as www-data)
install -d -m 0755 "${ROOTFS_DIR}/etc/systemd/system/gpsd.socket.d"
install -v -m 0644 "${SHARED_FILES}/aryaos/systemd/gpsd.socket.d/socket-group.conf" \
	"${ROOTFS_DIR}/etc/systemd/system/gpsd.socket.d/socket-group.conf"


# WiFi

install -d -m 0755 "${ROOTFS_DIR}/etc/NetworkManager/system-connections"
install -v -m 0600 \
	"${SHARED_FILES}/aryaos/NetworkManager/system-connections/aryaos-antsdr.nmconnection" \
	"${ROOTFS_DIR}/etc/NetworkManager/system-connections/aryaos-antsdr.nmconnection"
install -v -m 755 "${SHARED_FILES}/aryaos/99-aryaos-dispatcher" "${ROOTFS_DIR}/etc/NetworkManager/dispatcher.d/"
install -v -m 644 "${SHARED_FILES}/aryaos/comitup.conf" "${ROOTFS_DIR}/etc/"
install -v -m 755 "${SHARED_FILES}/aryaos/run_comitup.sh" "${ROOTFS_DIR}/usr/local/sbin/"
install -v -m 755 "${SHARED_FILES}/aryaos/comitup-callback.sh" "${ROOTFS_DIR}/usr/local/sbin/"
install -v -m 644 "${SHARED_FILES}/aryaos/comitup.service" "${ROOTFS_DIR}/lib/systemd/system/"
install -v -m 644 "${SHARED_FILES}/aryaos/comitup.json" "${ROOTFS_DIR}/var/lib/comitup/"
install -v -m 755 "${SHARED_FILES}/aryaos/wifi-nuke.py" "${ROOTFS_DIR}/usr/local/sbin/"
# Comitup and Bluetooth PAN each run a dnsmasq. Pin Comitup's DHCP socket to
# wlan0 while allowing that interface to appear after the daemon starts.
for dns_conf in dns-hotspot.conf dns-connected.conf; do
	conf_path="${ROOTFS_DIR}/usr/share/comitup/dns/${dns_conf}"
	[[ -f "${conf_path}" ]] || continue
	sed --follow-symlinks -i '/^bind-interfaces$/d' "${conf_path}"
	grep -qxF 'bind-dynamic' "${conf_path}" || printf '\nbind-dynamic\n' >> "${conf_path}"
done
## FIXME Deprecated replace old NetworkManager Python module. https://github.com/snstac/aryaos/issues/54 
install -v -m 644 "${SHARED_FILES}/aryaos/NetworkManager.py" "${ROOTFS_DIR}/usr/lib/python3/dist-packages/NetworkManager.py"

## Remove the string ;http://blank.org/ from the connect.html file.
sed --follow-symlinks -i -E -e "s/;http:\/\/blank.org\///" "${ROOTFS_DIR}/usr/share/comitup/web/templates/connect.html"

## Replace default comitup port 80 with 9080
sed --follow-symlinks -i -E -e "s/port=80/port=9080/" "${ROOTFS_DIR}/usr/share/comitup/web/comitupweb.py"
## TODO Add support for main branch of comitup, which uses a different syntax for port configuration.
## sed --follow-symlinks -i -E -e "s/SERVER_PORT = 80/SERVER_PORT = ${COMITUP_WEB_PORT}/" /usr/share/comitup/web/comitupweb.py


# lincot
install -v -m 755 "${SHARED_FILES}/aryaos/get_position.sh" "${ROOTFS_DIR}/usr/local/bin/"
