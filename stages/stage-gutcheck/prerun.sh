#!/bin/bash -e
# The next stage needs only its predecessor's rootfs in trim-work CI.
if [[ "${ARYAOS_CI_TRIM_WORK:-0}" == "1" && -n "${WORK_DIR:-}" ]]; then
    for d in "${WORK_DIR}"/*/rootfs; do
        [[ -d "$d" ]] || continue
        [[ "$d" -ef "${ROOTFS_DIR}" || "$d" -ef "${PREV_ROOTFS_DIR}" ]] && continue
        echo "trim-work: removing stale $d"
        rm -rf "$d"
    done
fi
if [ ! -f "${ROOTFS_DIR}/etc/os-release" ]; then
    copy_previous
fi
if [[ -z "${SHARED_FILES:-}" || ! -d "${SHARED_FILES}" ]]; then
    if [[ -d /aryaos/shared_files ]]; then
        SHARED_FILES=/aryaos/shared_files
    else
        SHARED_FILES="$(cd "$(dirname "$0")/../.." && pwd)/shared_files"
    fi
fi
export SHARED_FILES