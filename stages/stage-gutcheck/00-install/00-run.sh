#!/bin/bash -e
# Stage GutCheck defaults after the package manifest is installed.
if [[ -z "${SHARED_FILES:-}" || ! -d "${SHARED_FILES}" ]]; then
    SHARED_FILES="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/shared_files"
fi
install -D -m 0644 "${SHARED_FILES}/gutcheck/gutcheck.default" "${ROOTFS_DIR}/usr/src/gutcheck/gutcheck.default"
install -D -m 0644 "${SHARED_FILES}/gutcheck/systemd/gutcheck.service.d/aryaos-position.conf" "${ROOTFS_DIR}/usr/src/gutcheck/aryaos-position.conf"