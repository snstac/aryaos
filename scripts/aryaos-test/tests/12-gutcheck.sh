#!/usr/bin/env bash
# 12-gutcheck.sh — read-only own-position cutover checks on the isolated bench.
# CoT payload verification uses a separately authorized local-only receipt.
set -euo pipefail
source "$(dirname "$0")/../lib.sh"

if dpkg-query -W -f='${Status}' gutcheck 2>/dev/null | grep -qx 'install ok installed'; then
    ok "GutCheck installed"
else
    fail "GutCheck package not installed"
fi
if dpkg-query -W -f='${Status}' lincot 2>/dev/null | grep -qx 'install ok installed'; then
    if systemctl is-enabled lincot.service 2>/dev/null | grep -qx masked &&
       ! systemctl is-active --quiet lincot.service; then
        ok "retired LINCOT is masked and stopped"
    else
        fail "LINCOT can still emit a second position marker"
    fi
else
    ok "retired LINCOT package absent"
fi
if systemctl is-active --quiet gutcheck.service; then
    ok "GutCheck service active"
else
    fail "GutCheck service inactive"
fi
if [[ -f /etc/default/gutcheck ]] &&
   grep -Eq '^POSITION_COT_URL="?udp\+wo://127\.0\.0\.1:28087"?$' /etc/default/gutcheck &&
   grep -Eq '^DISCOVERY_ENABLED="?0"?$' /etc/default/gutcheck; then
    ok "position lane local-only and discovery off"
else
    fail "GutCheck position lane or discovery defaults unexpected"
fi
if systemctl cat gutcheck.service 2>/dev/null | grep -q '^Conflicts=lincot.service$'; then
    ok "service-manager ownership excludes LINCOT"
else
    fail "GutCheck has no LINCOT conflict guard"
fi
if [[ -r /etc/machine-id ]]; then
    uid="$(tr -d '\n' </etc/machine-id)"
    if grep -Eq "^COT_UID=\"?${uid}\"?$" /etc/default/gutcheck; then
        ok "position UID matches prior machine identity"
    else
        warn "UID differs from machine identity; verify retained explicit UID"
    fi
fi
skip "No marker or UI URL is inferred from service state; capture locally in a separate approved HIL step"
