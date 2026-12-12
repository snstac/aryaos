#!/usr/bin/env bash
# Check fresh stock inventory; do not run this gate against an upgraded device.
set -euo pipefail
root=$(realpath -e -- "${1:?mounted image root required}")
[[ $root != / && -d $root ]] || exit 2
export LC_ALL=C
status=$root/var/lib/dpkg/status
if [[ ! -s $status || -L $status ]] || ! grep -q '^Package: ' "$status"; then
    echo 'Missing or invalid package inventory' >&2
    exit 2
fi

# Package records, including unpacked packages; do not confuse a package
# description or a compatibility string in the overlay with shipped software.
components='aiscot|ais-catcher|aiscatcher|aprscot|direwolf|sikw00fcot|gdlcot|gdl90|gutcheck|spyserver|gpscot'
rc=0
grep -qiE "^Package: (cockpit-)?(${components})([-.:][a-z0-9+.-]+)?$" "$status" || rc=$?
case $rc in
    0) echo 'Unexpected package in stock Air image' >&2; exit 1 ;;
    1) ;;
    *) echo 'Could not read stock Air package inventory' >&2; exit 2 ;;
esac

# Scan all image members, including orphaned files and dangling symlinks.
if ! hits=$(find "$root" -xdev -regextype posix-extended -iregex \
    ".*/[^/]*(${components}|aryaos-ais-sdr|bt-pan)[^/]*" -print -quit); then
    echo 'Could not inventory stock Air image paths' >&2
    exit 2
fi
if [[ -n $hits ]]; then
    echo 'Unexpected path in stock Air image' >&2
    exit 1
fi

# The package can be installed while its Cockpit JS still names a retired
# service. Check the installed assets after the image's overlay patch runs.
cockpit=$root/usr/share/cockpit/aryaos
if [[ ! -d $cockpit || -L $cockpit || ! -f $cockpit/aryaos.js ]]; then
    echo 'Missing Cockpit Air assets' >&2
    exit 2
fi
rc=0
grep -riq 'gpscot' "$cockpit" || rc=$?
case $rc in
    0) echo 'Unexpected Cockpit Air asset content' >&2; exit 1 ;;
    1) ;;
    *) echo 'Could not read Cockpit Air assets' >&2; exit 2 ;;
esac

# Only the fresh-image HIL test can measure active state after boot.
for package in docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin; do
    installed=$(dpkg-query --admindir="$root/var/lib/dpkg" -W -f='${db:Status-Status}' "$package" 2>/dev/null) || installed=
    if [[ $installed != installed ]]; then
        printf '%s must be installed in stock Air image\n' "$package" >&2
        exit 1
    fi
done
for unit in docker.service docker.socket containerd.service; do
    if [[ $(systemctl --root="$root" is-enabled "$unit" 2>/dev/null || true) != disabled ]]; then
        printf '%s must be installed and disabled in stock Air image\n' "$unit" >&2
        exit 1
    fi
done
