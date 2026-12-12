#!/bin/bash -e
# AryaOS 01-run-chroot.sh
#
# Copyright Sensors & Signals LLC https://www.snstac.com/
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#


DUMP978_RECEIVER_SERIAL="stx:978:0"
sed --follow-symlinks -i -E -e "s/driver=rtlsdr /driver=rtlsdr,serial=$DUMP978_RECEIVER_SERIAL /" /etc/default/dump978-fa

# Check the vendor CLI and load the RTL factory without opening a receiver.
DUMP978_RC=0
DUMP978_HELP="$(/usr/bin/dump978-fa --help 2>&1)" || DUMP978_RC=$?
# FlightAware exits 64 (EXIT_NO_RESTART) after printing help.
[[ "${DUMP978_RC}" == 64 || "${DUMP978_RC}" == 0 ]] || { echo "dump978-fa --help failed (${DUMP978_RC}): ${DUMP978_HELP}" >&2; exit 1; }
grep -qE '(^|[[:space:]])--sdr([=[:space:]]|$)' <<< "${DUMP978_HELP}" || { echo "dump978-fa missing --sdr" >&2; exit 1; }
SOAPY_INFO="$(SoapySDRUtil --info)"
grep -qE '^Available factories[.]+[[:space:]]+rtlsdr[[:space:]]*$' <<< "${SOAPY_INFO}" || { echo "Expected only the RTL-SDR Soapy factory" >&2; exit 1; }

# readsb: Debian trixie apt package lacks RTL/Soapy; rebuild with portable arm64 flags + SDR backends.
# readsb from the snstac apt repo (3.16.x, built with RTL-SDR/SoapySDR/HackRF —
# see snstac/readsb release workflow). Replaces the vendored 3.14 deb + in-chroot
# wiedehopf source compile. apt-mark hold below keeps Debian's SDR-less readsb
# (e.g. trixie 3.14.1630) from ever replacing it.
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends readsb
READSB_HELP="$(/usr/bin/readsb --help 2>&1)"
echo "${READSB_HELP}" | grep -qE 'RTL-SDR|rtlsdr' || { echo "readsb missing RTL-SDR support" >&2; exit 1; }
echo "${READSB_HELP}" | grep -qiE 'SoapySDR|soapysdr' || { echo "readsb missing SoapySDR support" >&2; exit 1; }
echo "${READSB_HELP}" | grep -qiE 'HackRF|hackrf' || { echo "readsb missing HackRF support" >&2; exit 1; }
/usr/bin/readsb --version >/dev/null 2>&1 || { echo "readsb binary failed to execute" >&2; exit 1; }
install -v -m 644 /usr/src/readsb.service.aryaos /lib/systemd/system/readsb.service
# Prevent apt from replacing the SDR-enabled binary with stock trixie readsb (3.14.1630+; no RTL).
apt-mark hold readsb || true

READSB_RECEIVER_SERIAL="stx:1090:0"
sed --follow-symlinks -i -E -e "s/RECEIVER_OPTIONS.*/RECEIVER_OPTIONS=\"--device-type rtlsdr --device $READSB_RECEIVER_SERIAL --gain -10 --ppm 0\"/" /etc/default/readsb
grep -q '^ADSB_JSON=' /etc/default/readsb 2>/dev/null && \
	sed --follow-symlinks -i -E -e 's|^ADSB_JSON=.*|ADSB_JSON=/run/adsb|' /etc/default/readsb || \
	echo 'ADSB_JSON=/run/adsb' >> /etc/default/readsb

# tar1090
bash /usr/src/tar1090-install.sh

# adsbcot reads the readsb aircraft JSON at /run/adsb/aircraft.json.
sed --follow-symlinks -i -E -e "s/FEED_URL.*/FEED_URL=file:\/\/\/run\/adsb\/aircraft.json/" /etc/default/adsbcot

ARYAOS_PROFILE="${ARYAOS_PROFILE:-rpi}"

# Remove # from the line containing FEED_URL in /etc/default/adsbcot
sed --follow-symlinks -i -E -e "s/^# (FEED_URL.*)/\1/" /etc/default/adsbcot

# AryaOS site config (SENSOR_BEACON=0 by default, etc.) reaches adsbcot via
# the /etc/systemd/system/adsbcot.service.d/aryaos-config.conf drop-in
# installed by 00-run.sh — never by editing the dpkg-owned vendor unit here.
# A sed of /lib/systemd/system/adsbcot.service does not survive the
# cockpit-adsbcot apt install below reinstalling the vendor unit, which is
# exactly why the previous version of this line silently never held.

systemctl daemon-reload || true
if [[ "${ARYAOS_PROFILE}" == "uas" ]]; then
	systemctl disable --now adsbcot.service readsb.service dump978-fa.service 2>/dev/null || true
else
	systemctl enable readsb.service 2>/dev/null || true
fi

# Cockpit module for adsbcot (Polkit rules + /usr/share/cockpit/adsbcot),
# from the snstac apt repo (configured by stage-pytak).
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends cockpit-adsbcot

# FlightAware's bookworm repository is needed only while installing its
# vendored decoder packages above. On trixie, apt/sqv rejects the repository's
# SHA-1 Release signature on every later `apt update`; `trusted=yes` permits the
# packages but does not suppress that verification warning. Disable the source
# once its packages are installed so routine AryaOS updates are both quiet and
# fail closed. ENABLED=no prevents the repository package from regenerating the
# list file during a future dpkg configure pass.
FA_DEFAULT=/etc/default/flightaware-apt-repository
FA_LIST=/etc/apt/sources.list.d/flightaware-apt-repository.list
if [[ -f "${FA_DEFAULT}" ]]; then
	if grep -q '^ENABLED=' "${FA_DEFAULT}"; then
		sed -i 's/^ENABLED=.*/ENABLED=no/' "${FA_DEFAULT}"
	else
		echo 'ENABLED=no' >> "${FA_DEFAULT}"
	fi
fi
if [[ -f "${FA_LIST}" ]]; then
	mv "${FA_LIST}" "${FA_LIST}.disabled"
fi
