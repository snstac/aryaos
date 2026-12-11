#!/usr/bin/env bash
# 06-optional-uas.sh — DroneScout / MQTT / Bluetooth checks (remote on Pi).
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail
# shellcheck source=../lib.sh
source "$(dirname "$0")/../lib.sh"

if command -v docker >/dev/null && systemctl is-active --quiet docker 2>/dev/null; then
	ok "docker active"
	if docker ps --format '{{.Names}}' 2>/dev/null | grep -qi mqtt; then
		ok "mqtt docker container running"
	else
		skip "local MQTT broker container not configured by default"
	fi
else
	warn "docker not active (dronecot UAS stack optional)"
fi

if command -v mosquitto_sub >/dev/null && ss -ltn 2>/dev/null | awk '{print $4}' | grep -Eq '(^|:|\])1883$'; then
	if timeout 3 mosquitto_sub -h localhost -t '#' -C 1 >/dev/null 2>&1; then
		ok "MQTT broker reachable on localhost"
	else
		warn "MQTT localhost not responding (no DroneScout traffic)"
	fi
elif command -v mosquitto_sub >/dev/null; then
	skip "mosquitto_sub installed but no local MQTT listener"
else
	skip "mosquitto_sub not installed; local MQTT broker not configured by default"
fi

if ! capability_enabled ble-rid; then
	skip "Passive BLE Remote ID capability not enabled"
elif ! BT_SHOW="$(LC_ALL=C timeout 5 bluetoothctl show 2>/dev/null)" ||
	! grep -Eq '^[[:space:]]*Powered: yes[[:space:]]*$' <<<"${BT_SHOW}"; then
	fail "Passive BLE Remote ID: no powered Bluetooth controller"
elif ! unit_active dronecot-ble; then
	fail "Passive BLE Remote ID: dronecot-ble inactive"
else
	# Readiness is not evidence of received Remote ID advertisements.
	ok "Passive BLE Remote ID receiver ready"
fi

if test_profile uas; then
	GPSD_CMD="$(ps -eo args | grep -E '^/usr/sbin/gpsd([[:space:]]|$)' | head -n1 || true)"
	if echo "${GPSD_CMD}" | grep -qE '/dev/tty(USB|ACM)[0-9]'; then
		fail "gpsd claims generic USB serial device on UAS profile (${GPSD_CMD})"
	else
		ok "gpsd not claiming generic USB serial devices"
	fi
fi

if unit_loaded dronecot; then
	if unit_active dronecot; then
		ok "dronecot active"
	elif test_profile uas; then
		warn "dronecot not active"
	else
		skip "dronecot inactive outside UAS profile"
	fi
fi

if capability_enabled rid; then
	RID_UNIT=dronecot-dronescout
	RID_CONFIG=/etc/default/dronecot-dronescout
	if unit_active "${RID_UNIT}"; then
		ok "${RID_UNIT} active for rid capability"
	else
		fail "${RID_UNIT} not active for rid capability"
	fi
	RID_FEED="$(sed -n 's/^FEED_URL=//p' "${RID_CONFIG}" 2>/dev/null | tail -n 1)"
	RID_DEVICE="${RID_FEED#serial://}"
	RID_DEVICE="${RID_DEVICE%:*}"
	if [[ -c "${RID_DEVICE}" ]]; then
		ok "DroneScout serial device ${RID_DEVICE} present"
	else
		fail "DroneScout serial device ${RID_DEVICE:-unset} missing"
	fi
	RID_PID="$(systemctl show "${RID_UNIT}.service" -p MainPID --value 2>/dev/null || true)"
	RID_OWNER="$(sudo -n fuser "${RID_DEVICE}" 2>/dev/null | xargs || true)"
	if [[ -n "${RID_PID}" && "${RID_PID}" != 0 && " ${RID_OWNER} " == *" ${RID_PID} "* ]]; then
		ok "DroneCOT owns the configured DroneScout tty"
	else
		fail "DroneCOT PID ${RID_PID:-missing} does not own ${RID_DEVICE:-missing}"
	fi
	RID_LOG="$(journalctl "_PID=${RID_PID}" --no-pager 2>/dev/null || true)"
	# DroneCOT logs the heartbeat once when it establishes the MAVLink session.
	# On a long-running, high-rate receiver that startup line can rotate out of
	# the RAM journal while current RID payloads continue to prove the same live
	# session. Treat either observation as valid transport evidence.
	if grep -qE 'MAVLink heartbeat received|Processing RID data' <<<"${RID_LOG}"; then
		ok "DroneScout MAVLink session observed"
	else
		fail "DroneScout MAVLink session not observed"
	fi
	if grep -q 'Processing RID data' <<<"${RID_LOG}"; then
		ok "DroneScout Remote ID payloads processed"
	else
		warn "DroneScout Remote ID payloads not observed (airspace may be quiet)"
	fi
	RID_RESTARTS="$(systemctl show "${RID_UNIT}.service" -p NRestarts --value 2>/dev/null || true)"
	if [[ "${RID_RESTARTS}" == 0 ]]; then
		ok "${RID_UNIT} has not restarted"
	else
		fail "${RID_UNIT} restart count ${RID_RESTARTS:-unknown}"
	fi
fi

print_summary
