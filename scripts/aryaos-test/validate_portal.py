#!/usr/bin/env python3
# Validate aryaos-portal-status JSON from lab Pi integration tests.
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import json
import sys
from typing import Any

REQUIRED_TOP = (
    "hostname",
    "fqdn",
    "primary_ip",
    "uptime",
    "gps",
    "radios",
    "tak_gateways",
    "system",
)

EXPECTED_GATEWAY_IDS = (
    "cotbridge",
    "gutcheck",
    "adsbcot",
    "dronecot",
)
EXPECTED_UAS_MEMBER_IDS = {"dronecot-dji", "dronecot-wifi", "dronecot-ble", "dronecot-dronescout"}


def validate(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    ok_lines: list[str] = []

    for key in REQUIRED_TOP:
        if key not in data:
            errors.append(f"missing top-level key: {key}")

    if not data.get("hostname"):
        errors.append("hostname empty")

    system = data.get("system")
    if not isinstance(system, dict) or "ok" not in system:
        errors.append("system.ok missing")
    else:
        ok_lines.append("portal system block present")

    gps = data.get("gps")
    if not isinstance(gps, dict):
        errors.append("gps block missing")
    elif gps.get("ok"):
        ok_lines.append("gps ok")
    else:
        ok_lines.append("gps present (no fix — warn tier on host)")

    radios = data.get("radios")
    if not isinstance(radios, dict) or "devices" not in radios:
        errors.append("radios.devices missing")
    else:
        ok_lines.append(f"radios devices={len(radios.get('devices') or [])}")

    tac = data.get("tak_gateways")
    if not isinstance(tac, dict) or not isinstance(tac.get("items"), list):
        errors.append("tak_gateways.items missing")
    else:
        items = tac["items"]
        ids = set()
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                errors.append("tak_gateways invalid item id")
                continue
            gid = item["id"]
            if gid not in EXPECTED_GATEWAY_IDS:
                errors.append(f"tak_gateways unexpected id: {gid}")
            elif gid in ids:
                errors.append(f"tak_gateways duplicate id: {gid}")
            ids.add(gid)
            units = item.get("units")
            if isinstance(units, list):
                for unit in units:
                    if isinstance(unit, dict) and unit.get("id") in ("aiscot", "sikw00fcot"):
                        errors.append(f"tak_gateways retired member id: {unit['id']}")
        for gid in EXPECTED_GATEWAY_IDS:
            if gid not in ids:
                errors.append(f"tak_gateways missing id: {gid}")
            else:
                ok_lines.append(f"tak_gateways id={gid}")
        uas = next(
            (item for item in items if isinstance(item, dict) and item.get("id") == "dronecot"),
            None,
        )
        if not uas or not isinstance(uas.get("units"), list):
            errors.append("tak_gateways UAS member units missing")
        elif len(uas["units"]) != len(EXPECTED_UAS_MEMBER_IDS) or {
            unit["id"] for unit in uas["units"]
            if isinstance(unit, dict) and isinstance(unit.get("id"), str)
        } != EXPECTED_UAS_MEMBER_IDS:
            errors.append("tak_gateways UAS member ids must be DJI, Wi-Fi, BLE and DroneScout")
        else:
            ok_lines.append("tak_gateways UAS aggregates Remote ID instances")

    return errors, ok_lines


def main() -> int:
    raw = sys.stdin.read() if len(sys.argv) < 2 else open(sys.argv[1], encoding="utf-8").read()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"FAIL invalid JSON: {exc}", file=sys.stderr)
        return 1

    errors, ok_lines = validate(data)
    for line in ok_lines:
        print(f"OK   {line}")
    for err in errors:
        print(f"FAIL {err}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
