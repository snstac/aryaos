#!/usr/bin/env bash
# 05-packages.sh — image package / artifact checks (remote on Pi).
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail
# shellcheck source=../lib.sh
source "$(dirname "$0")/../lib.sh"

require_package_version() {
	local package="$1" minimum="$2" version
	version="$(dpkg-query -W -f='${Version}' "${package}" 2>/dev/null || true)"
	if [[ -n "${version}" ]] && dpkg --compare-versions "${version}" ge "${minimum}"; then
		ok "${package} ${version} >= ${minimum}"
	else
		fail "${package} ${version:-missing} is older than ${minimum}"
	fi
}

require_cockpit_root_scroll() {
	local plugin="$1" css="/usr/share/cockpit/${plugin}/index.css"
	if [[ -r "${css}" ]]; then
		if tr -d '\r\n' < "${css}" | grep -E '#app[[:space:]]*\{[^}]*overflow-y:[[:space:]]*auto' >/dev/null; then
			ok "cockpit-${plugin} provides its Cockpit root scroller"
		else
			fail "cockpit-${plugin} CSS does not provide #app overflow-y:auto"
		fi
	elif [[ -r "${css}.gz" ]]; then
		if gzip -cd "${css}.gz" | tr -d '\r\n' | grep -E '#app[[:space:]]*\{[^}]*overflow-y:[[:space:]]*auto' >/dev/null; then
			ok "cockpit-${plugin} provides its Cockpit root scroller"
		else
			fail "cockpit-${plugin} compressed CSS does not provide #app overflow-y:auto"
		fi
	else
		fail "cockpit-${plugin} index.css is missing"
	fi
}

require_cockpit_stylesheets() {
	local plugin="$1" html="/usr/share/cockpit/${plugin}/index.html"
	if [[ ! -r "${html}" ]]; then
		fail "cockpit-${plugin} index.html is missing"
		return
	fi
	if grep -Fq 'href="index.css"' "${html}" && \
	   grep -Fq 'href="../../static/branding.css"' "${html}"; then
		ok "cockpit-${plugin} loads plugin CSS and shared AryaOS branding"
	else
		fail "cockpit-${plugin} does not load plugin CSS and shared AryaOS branding"
	fi
}

if command -v dhbridge >/dev/null || dpkg -s dhbridge >/dev/null 2>&1; then
	warn "dhbridge present (private package; expected absent on public images)"
else
	ok "dhbridge absent (private package)"
fi

require_package_version aryaos-overlay 2.4.0
require_package_version cotbridge 1.1.0

if [[ -d /var/www/html/calfire_airbases ]]; then
	warn "calfire_airbases tiles still present (removal not on this image)"
else
	ok "calfire_airbases tiles absent"
fi

if [[ -f /etc/aryaos-release || -f /etc/aryaos-version ]]; then
	ok "aryaos release/version files present"
else
	warn "aryaos release metadata missing"
fi

# Cockpit pins the document body and expects each page to supply its own scroll
# container. These versions include the common #app root scroller, preventing
# expanded Debug Logs and Advanced Details cards from being clipped.
require_package_version adsbcot 9.2.2
require_package_version lincot 1.3.9
require_package_version pytak 7.6.0
require_package_version dronecot 2.3.10
require_package_version cockpit-adsbcot 1.2.3
require_package_version cockpit-cotbridge 1.2.2
require_package_version cockpit-dronecot 1.3.0
require_package_version cockpit-lincot 1.1.3
require_package_version cockpit-aryaos 2.3.1-1
if grep -q 'class="aos-launcher"' /usr/share/cockpit/aryaos/index.html \
	&& grep -q '\.aos-launch-tile::before' /usr/share/cockpit/aryaos/aryaos.css; then
	ok "Cockpit AryaOS provides the v2-style workflow launcher"
else
	fail "Cockpit AryaOS v2-style workflow launcher missing"
fi
require_package_version dump978-fa 0

for plugin in adsbcot cotbridge dronecot lincot; do
	require_cockpit_root_scroll "${plugin}"
	require_cockpit_stylesheets "${plugin}"
done

for page in dji dronescout wifi ble; do
	if [[ -r "/usr/share/cockpit/dronecot/${page}.html" ]] \
		&& grep -q "\"path\": \"${page}\\.html\"" /usr/share/cockpit/dronecot/manifest.json; then
		ok "Cockpit lists DroneCOT ${page}"
	else
		fail "Cockpit DroneCOT ${page} page is missing"
	fi
done
# Stock profile only: an upgrade can retain separately installed software.
if test_profile air; then
	for pkg in docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin; do
		if [[ "$(dpkg-query -W -f='${db:Status-Status}' "${pkg}" 2>/dev/null || true)" == installed ]]; then
			ok "${pkg} installed"
		else
			fail "${pkg} must be installed on stock Air"
		fi
	done
	for pkg in gpscot cockpit-gpscot aiscot ais-catcher aprscot direwolf sikw00fcot gdlcot gutcheck cockpit-aiscot cockpit-aiscatcher cockpit-aprscot cockpit-spyserver; do
		if [[ "$(dpkg-query -W -f='${db:Status-Status}' "${pkg}" 2>/dev/null || true)" == installed ]]; then
			fail "unexpected package installed on stock Air"
		fi
	done
fi

print_summary
