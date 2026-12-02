#!/usr/bin/env bash
# 02-config.sh — config file parity checks (remote on Pi).
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail
# shellcheck source=../lib.sh
source "$(dirname "$0")/../lib.sh"

if grep -q 'COT_URL=udp+wo://127.0.0.1:28087' /etc/aryaos/aryaos-config.txt 2>/dev/null; then
	ok "feeder COT_URL → cotbridge ingress"
else
	fail "COT_URL not udp+wo://127.0.0.1:28087 in aryaos-config.txt"
fi

if grep -qx 'SENSOR_BEACON=0' /etc/aryaos/aryaos-config.txt 2>/dev/null; then
	ok "sensor gateways suppress duplicate receiver markers"
else
	fail "SENSOR_BEACON must be 0 in aryaos-config.txt"
fi

if grep -q 'ARYAOS_ADSB_JSON_DIR=/run/adsb' /etc/aryaos/aryaos-config.txt 2>/dev/null; then
	ok "ARYAOS_ADSB_JSON_DIR=/run/adsb"
else
	warn "ARYAOS_ADSB_JSON_DIR not set in aryaos-config.txt"
fi

if [[ -f /etc/cotbridge.ini ]]; then
	if grep -q '127.0.0.1:28087' /etc/cotbridge.ini; then
		ok "cotbridge.ini ingress 127.0.0.1:28087"
	else
		fail "cotbridge.ini missing ingress 127.0.0.1:28087"
	fi
	aryaos_output="$(sed -n 's/^ARYAOS_COT_OUTPUT_URL=//p' /etc/aryaos/aryaos-config.txt 2>/dev/null \
		| tail -n 1 | sed 's/^["'"'"']//; s/["'"'"']$//')"
	cotbridge_output="$(python3 - <<'PY' 2>/dev/null || true
import configparser

config = configparser.RawConfigParser()
config.read("/etc/cotbridge.ini")
print(config.get("lane:site-output", "egress_cot_url", fallback=""))
PY
)"
	if [[ -n "${aryaos_output}" && "${cotbridge_output}" == "${aryaos_output}" ]]; then
		ok "cotbridge site output matches aryaos-config (${cotbridge_output})"
	else
		fail "cotbridge site output (${cotbridge_output:-missing}) does not match aryaos-config (${aryaos_output:-missing})"
	fi
else
	skip "cotbridge.ini not present"
fi

if [[ -f /etc/default/adsbcot ]]; then
	if grep -q 'FEED_URL=file:///run/adsb/aircraft.json' /etc/default/adsbcot; then
		ok "adsbcot FEED_URL unified path"
	else
		fail "adsbcot FEED_URL not file:///run/adsb/aircraft.json"
	fi
else
	fail "/etc/default/adsbcot missing"
fi

ADSBCOT_ENV_DROPIN=/etc/systemd/system/adsbcot.service.d/aryaos-config.conf
if [[ -f /lib/systemd/system/adsbcot.service ]]; then
	if [[ -f "${ADSBCOT_ENV_DROPIN}" ]] &&
		grep -qx 'EnvironmentFile=-/etc/aryaos/aryaos-config.txt' "${ADSBCOT_ENV_DROPIN}" &&
		grep -qx 'EnvironmentFile=/etc/default/adsbcot' "${ADSBCOT_ENV_DROPIN}"; then
		ok "adsbcot keeps site config (SENSOR_BEACON=0) across package upgrades"
	else
		fail "adsbcot service missing upgrade-safe AryaOS config inheritance"
	fi
	if grep -qx 'EnvironmentFile=/etc/aryaos/aryaos-config.txt' /lib/systemd/system/adsbcot.service 2>/dev/null; then
		fail "adsbcot vendor unit still sed-patched directly — will be lost on next adsbcot upgrade"
	fi
else
	fail "adsbcot service missing"
fi

if [[ -f /etc/default/readsb ]]; then
	if grep -q 'device-type rtlsdr' /etc/default/readsb; then
		ok "readsb device-type rtlsdr"
	elif grep -q 'device-type modesbeast' /etc/default/readsb \
			&& grep -Eq "^ARYAOS_ADSB_1090_SOURCE=(adsbee|\"adsbee\"|'adsbee')$" /etc/aryaos/aryaos-config.txt 2>/dev/null; then
		adsbee_port="$(sed -n -E 's|.*--beast-serial ([^ ]+).*|\1|p' /etc/default/readsb | head -1)"
		if [[ -n "${adsbee_port}" && -c "${adsbee_port}" ]]; then
			ok "readsb modesbeast input uses detected ADSBee (${adsbee_port})"
		else
			fail "readsb ADSBee source has no readable Beast serial device"
		fi
	else
		warn "readsb uses a non-RTL receiver without a verified ADSBee marker (Soapy/HackRF lab?)"
	fi
else
	warn "/etc/default/readsb missing"
fi

hn="$(hostname -s 2>/dev/null || hostname)"
if [[ "$hn" =~ ^aryaos-[0-9a-f]{4}$ ]]; then
	ok "hostname personalized ($hn)"
elif [[ "$hn" == aryaos ]]; then
	warn "hostname still factory 'aryaos' (run aryaos-firstboot or reflash)"
else
	warn "hostname unexpected: $hn"
fi

if grep -qE '^DEVICE_SUFFIX=[0-9a-f]{4}$' /etc/aryaos/aryaos-config.txt 2>/dev/null; then
	ok "DEVICE_SUFFIX set in aryaos-config.txt"
elif grep -q '^DEVICE_SUFFIX=""' /etc/aryaos/aryaos-config.txt 2>/dev/null; then
	warn "DEVICE_SUFFIX empty (aryaos-firstboot not run?)"
else
	warn "DEVICE_SUFFIX missing or invalid in aryaos-config.txt"
fi

aos_services="$(sed -n 's/^AOS_SERVICES=["'"'"']\?\([^"'"'"']*\)["'"'"']\?$/\1/p' /etc/aryaos/aryaos-config.txt 2>/dev/null | tail -n 1)"
service_in_inventory() {
	case " ${aos_services} " in
		*" $1 "*) return 0 ;;
		*) return 1 ;;
	esac
}

local_service_present=0
for service in readsb dump1090-fa dump978-fa gpsd nodered tar1090; do
	service_in_inventory "${service}" && local_service_present=1
done
if [[ "${local_service_present}" == 1 ]]; then
	fail "local decoder/system service included in AOS_SERVICES"
else
	ok "local decoder/system services excluded from network restart list"
fi

for gateway in cotbridge gpscot lincot gutcheck adsbcot aiscot acarscot aprscot gdlcot \
	dronecot-dji dronecot-dronescout dronecot-wifi dronecot-ble sikw00fcot sapientcot; do
	if service_in_inventory "${gateway}"; then
		ok "${gateway} included in network gateway inventory"
	else
		fail "${gateway} missing from AOS_SERVICES"
	fi
done
if service_in_inventory adsbxcot || service_in_inventory spotcot; then
	fail "stale unguaranteed gateway included in AOS_SERVICES"
else
	ok "stale unguaranteed gateways excluded from AOS_SERVICES"
fi

if grep -qx 'etc/default/gutcheck' /usr/local/sbin/aryaos-config-backup 2>/dev/null; then
	ok "Gutcheck settings included in full config backups"
else
	fail "Gutcheck settings missing from full config backups"
fi

if grep -qx 'etc/default/acarsdec' /usr/local/sbin/aryaos-config-backup 2>/dev/null; then
	ok "ACARS decoder settings included in config backups"
else
	fail "ACARS decoder settings missing from config backups"
fi

if [[ -f /etc/default/lincot ]]; then
	if grep -q '^ENABLED=1' /etc/default/lincot && grep -q 'gpspipe' /etc/default/lincot; then
		ok "lincot enabled with gpspipe"
	else
		warn "lincot defaults not fully enabled"
	fi
	if grep -q '^REMARKS_EXTRA_CMD=/usr/local/sbin/aryaos-lincot-remarks' /etc/default/lincot &&
		[[ -x /usr/local/sbin/aryaos-lincot-remarks ]]; then
		ok "lincot host environment remarks helper configured"
	else
		fail "lincot host environment remarks helper not configured"
	fi
	if id -nG lincot 2>/dev/null | grep -qw video; then
		ok "lincot can read Raspberry Pi firmware telemetry"
	else
		fail "lincot missing video group for Raspberry Pi firmware telemetry"
	fi
	REMARKS="$(sudo -u lincot /usr/local/sbin/aryaos-lincot-remarks 2>/dev/null || true)"
	if grep -q 'Throttle: Can.t open device file' <<<"${REMARKS}"; then
		fail "lincot remarks leak vcgencmd permission error"
	else
		ok "lincot remarks suppress vcgencmd permission errors"
	fi
	if grep -Eq 'Throttle: (ok|current:|history:).*\(0x[0-9a-fA-F]+\)' <<<"${REMARKS}"; then
		ok "lincot remarks decode throttle status"
	elif grep -q '^Throttle: 0x' <<<"${REMARKS}"; then
		fail "lincot remarks show raw throttle code only"
	else
		skip "lincot throttle status unavailable"
	fi
else
	skip "lincot defaults not present"
fi

SIK_ENV_DROPIN=/etc/systemd/system/sikw00fcot.service.d/aryaos-config.conf
if [[ -f /lib/systemd/system/sikw00fcot.service ]]; then
	if [[ -f "${SIK_ENV_DROPIN}" ]] &&
		grep -qx 'EnvironmentFile=' "${SIK_ENV_DROPIN}" &&
		grep -qx 'EnvironmentFile=-/etc/aryaos/aryaos-config.txt' "${SIK_ENV_DROPIN}" &&
		grep -qx 'EnvironmentFile=/etc/default/sikw00fcot' "${SIK_ENV_DROPIN}"; then
		ok "sikw00fcot keeps site config across package upgrades"
	else
		fail "sikw00fcot service missing upgrade-safe AryaOS config inheritance"
	fi
	if [[ -f /etc/systemd/system/sikw00fcot.service.d/after-cotbridge.conf ]]; then
		ok "sikw00fcot starts after cotbridge"
	else
		fail "sikw00fcot missing after-cotbridge drop-in"
	fi
else
	fail "sikw00fcot service missing"
fi

ipv4ll_status="$(/usr/local/sbin/aryaos-ipv4ll status --json 2>/dev/null || true)"
if [[ -x /usr/local/sbin/aryaos-ipv4ll ]] &&
	grep -q '"enabled": true' <<<"${ipv4ll_status}" &&
	grep -q '"networkmanager_default": true' <<<"${ipv4ll_status}" &&
	grep -q '"pending_profiles": \[\]' <<<"${ipv4ll_status}"; then
	ok "IPv4LL MANET fallback enabled and Ethernet profiles migrated"
else
	fail "IPv4LL MANET fallback helper/config missing, disabled, or pending migration"
fi

if [[ -x /usr/local/sbin/aryaos-multicast-links ]] &&
	/usr/local/sbin/aryaos-multicast-links --json --no-write 2>/dev/null | grep -q '"addresses"'; then
	ok "multicast interface resolver reports addresses"
else
	fail "multicast interface resolver unavailable"
fi

if systemctl is-enabled --quiet aryaos-multicast-links.service 2>/dev/null; then
	ok "multicast interface resolver enabled"
else
	fail "multicast interface resolver not enabled"
fi

print_summary
