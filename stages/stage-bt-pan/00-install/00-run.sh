#!/bin/bash -e
# Stage the offline gateway bundle builder for the final image chroot.
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
install -D -m 0755 "${REPO_ROOT}/scripts/bundle-gateway-defaults.sh" \
    "${ROOTFS_DIR}/usr/src/bundle-gateway-defaults.sh"
