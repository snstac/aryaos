#!/bin/bash
# Ensure the built-in Bluetooth adapter is usable before dependent services start.

set -euo pipefail

ADAPTER="${BT_ADAPTER:-hci0}"
RFKILL="${RFKILL:-/usr/sbin/rfkill}"
BLUETOOTHCTL="${BLUETOOTHCTL:-/usr/bin/bluetoothctl}"
HCICONFIG="${HCICONFIG:-/usr/bin/hciconfig}"

log() {
	echo "aryaos-bt-ready: $*"
}

if [[ -x "${RFKILL}" ]]; then
	"${RFKILL}" unblock bluetooth || true
fi

systemctl start bluetooth.service

for _ in $(seq 1 20); do
	if [[ -d "/sys/class/bluetooth/${ADAPTER}" ]]; then
		break
	fi
	sleep 0.5
done

if [[ ! -d "/sys/class/bluetooth/${ADAPTER}" ]]; then
	log "${ADAPTER} did not appear"
	exit 1
fi

if [[ -x "${HCICONFIG}" ]]; then
	"${HCICONFIG}" "${ADAPTER}" up || true
fi

if [[ -x "${BLUETOOTHCTL}" ]]; then
	for _ in $(seq 1 20); do
		if timeout 5 "${BLUETOOTHCTL}" power on; then
			exit 0
		fi
		sleep 0.5
	done
	log "could not power on ${ADAPTER}"
	exit 1
fi
