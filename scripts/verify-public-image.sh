#!/bin/bash
# Verify a mounted stock image root, never the live host.
set -euo pipefail
root=${1:?mounted image root required}
root=$(realpath -e -- "$root")
[[ $root != / && -d $root ]] || exit 2
export LC_ALL=C
pattern='acars|sapient'

check_absent() {
    local rc=0 label=$1
    shift
    "$@" >/dev/null || rc=$?
    case $rc in
        0) printf 'Unexpected %s in stock image\n' "$label" >&2; return 1 ;;
        1) return 0 ;;
        *) printf 'Could not verify %s in stock image\n' "$label" >&2; return "$rc" ;;
    esac
}

status=$root/var/lib/dpkg/status
[[ -s $status && ! -L $status ]] || { echo 'Missing package inventory' >&2; exit 2; }
grep '^Package: ' "$status" >/dev/null || { echo 'Invalid package inventory' >&2; exit 2; }
check_absent 'package metadata' grep -iE "^Package: .*($pattern)" "$status"
check_absent 'GPSCOT package metadata' grep -iE '^Package: (cockpit-)?gpscot([-.:][a-z0-9+.-]+)?$' "$status"

# Includes dangling unit links, deb payload members already unpacked into the
# root, Python binding directories, and plugin and config filenames.
if ! paths=$(find "$root" -xdev \( -iname '*acars*' -o -iname '*sapient*' -o -iname '*gpscot*' \) -print -quit); then
    echo 'Could not inventory stock image paths' >&2
    exit 2
fi
[[ -z $paths ]] || { echo 'Unexpected path in stock image' >&2; exit 1; }

# Check on-device source, service/config comments, and rendered operator text.
# Do not follow symlinks from the image into the host.
for dir in etc usr/local/sbin usr/local/bin usr/share/aryaos usr/share/cockpit var/www; do
    path=$root/$dir
    [[ ! -L $path ]] || { echo 'Unexpected symlink at stock image scan root' >&2; exit 2; }
    [[ ! -d $path ]] || check_absent 'operator or runtime text' grep -riE -I "$pattern" "$path"
done
