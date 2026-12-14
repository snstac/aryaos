#!/bin/bash -e
if [[ ! -f /etc/default/gutcheck ]]; then
    install -D -m 0640 -g gutcheck /usr/src/gutcheck/gutcheck.default /etc/default/gutcheck
fi
install -D -m 0644 /usr/src/gutcheck/aryaos-position.conf /etc/systemd/system/gutcheck.service.d/aryaos-position.conf
systemctl daemon-reload || true
systemctl disable --now lincot.service 2>/dev/null || true
systemctl mask lincot.service 2>/dev/null || true
systemctl enable gutcheck.service 2>/dev/null || true