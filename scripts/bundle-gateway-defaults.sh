#!/usr/bin/env bash
# Run in the final pi-gen chroot, after all sensor packages are installed.
# Bundle the exact installed packages' conffiles, not customized build-stage /etc.
set -euo pipefail

bundle="${ARYAOS_GATEWAY_BUNDLE_DIR:-/usr/share/aryaos/defaults/gateway}"
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT
mkdir -p "${tmp}/bundle"
for pkg in adsbcot dronecot gutcheck cotbridge; do
    version="$(dpkg-query -W -f='${Version}' "${pkg}")"
    [[ -n "${version}" ]] || { echo "missing gateway package: ${pkg}" >&2; exit 1; }
    mkdir "${tmp}/${pkg}"
    if [[ -n "${ARYAOS_GATEWAY_PACKAGE_DIR:-}" ]]; then
        cp "${ARYAOS_GATEWAY_PACKAGE_DIR}/${pkg}.deb" "${tmp}/${pkg}/${pkg}.deb"
    else
        ( cd "${tmp}/${pkg}" && apt-get download "${pkg}=${version}" )
    fi
    shopt -s nullglob
    debs=("${tmp}/${pkg}/"*.deb)
    shopt -u nullglob
    [[ ${#debs[@]} == 1 ]] || { echo "expected one downloaded package: ${pkg}" >&2; exit 1; }
    deb="${debs[0]}"
    [[ "$(dpkg-deb -f "${deb}" Package)" == "${pkg}" \
       && "$(dpkg-deb -f "${deb}" Version)" == "${version}" ]] || {
        echo "downloaded gateway package identity mismatch: ${pkg}" >&2; exit 1;
    }
    mkdir "${tmp}/${pkg}/control" "${tmp}/${pkg}/data"
    dpkg-deb -e "${deb}" "${tmp}/${pkg}/control"
    grep -qxF "/etc/default/${pkg}" "${tmp}/${pkg}/control/conffiles" || {
        echo "missing packaged conffile: ${pkg}" >&2; exit 1;
    }
    dpkg-deb -x "${deb}" "${tmp}/${pkg}/data"
    source_file="${tmp}/${pkg}/data/etc/default/${pkg}"
    [[ -f "${source_file}" ]] || { echo "missing packaged bytes: ${pkg}" >&2; exit 1; }
    packaged_md5="$(dpkg-query -W -f='${Conffiles}' "${pkg}" \
        | awk -v path="/etc/default/${pkg}" '$1 == path {print $2}')"
    actual_md5="$(md5sum "${source_file}" | awk '{print $1}')"
    [[ -n "${packaged_md5}" && "${actual_md5}" == "${packaged_md5}" ]] || {
        echo "installed package conffile checksum mismatch: ${pkg}" >&2; exit 1;
    }
    install -m 0644 "${source_file}" "${tmp}/bundle/${pkg}"
    printf '%s %s\n' "${pkg}" "${version}" >> "${tmp}/bundle/versions"
done
install -d -m 0755 "${bundle}"
for pkg in adsbcot dronecot gutcheck cotbridge; do
    install -m 0644 "${tmp}/bundle/${pkg}" "${bundle}/${pkg}"
done
install -m 0644 "${tmp}/bundle/versions" "${bundle}/versions"
echo 'bundled four installed gateway conffiles'
