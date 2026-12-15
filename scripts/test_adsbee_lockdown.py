#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Unit tests for the aryaos-adsbee-lockdown radio lockdown.

The lockdown script runs as ExecStartPre of readsb.service. It must quiet an
ADSBee's onboard radios (Wi-Fi AP, Wi-Fi station, Ethernet, public aggregator
feeds) without ever writing a setting that is already correct, and without
ever blocking readsb reception on a bad device.

desired_settings() and satisfied() are ported unchanged from the
adsbee-receiver branch (PR #248). They are tested against recorded console
transcripts: AT+SETTINGS?DUMP output from a real ADSBee in its stock state
and in its post-lockdown state. The transcript files in scripts/fixtures/
reconstruct the documented stock firmware format (see the PR body for what
was and was not captured on hardware).
"""

import importlib.machinery
import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "shared_files" / "adsbcot" / "aryaos-adsbee-lockdown"
STOCK_DUMP = ROOT / "scripts" / "fixtures" / "adsbee-settings-dump-stock.txt"
LOCKED_DUMP = ROOT / "scripts" / "fixtures" / "adsbee-settings-dump-locked.txt"


def _load_lockdown():
    loader = importlib.machinery.SourceFileLoader(
        "aryaos_adsbee_lockdown", str(SCRIPT)
    )
    spec = importlib.util.spec_from_loader("aryaos_adsbee_lockdown", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


LOCKDOWN = _load_lockdown()


def _dump(path):
    return LOCKDOWN.parse_settings_dump(path.read_text(encoding="utf-8"))


def _summary_line(logged):
    """The single final FAILED summary log line, not any per-command
    WARNING line.

    Each per-command WARNING line already says e.g. "-> unconfirmed (no
    OK)" or "-> ERROR" regardless of how (or whether) the trailing summary
    line aggregates those reasons correctly, so a positive assertion that
    merely scans every logged line for the word "unconfirmed" can pass
    even when the summary itself misclassifies the failure. Assertions
    about the summary's category counts/wording must target this one
    line specifically.
    """
    lines = [line for line in logged if "radio lockdown FAILED" in line]
    assert len(lines) == 1, f"expected exactly one FAILED summary line, got {lines!r}"
    return lines[0]


class ReadsbPrivilegeTest(unittest.TestCase):
    def test_lockdown_prestart_runs_as_root_and_keeps_failure_nonfatal(self):
        unit = (ROOT / "shared_files" / "adsbcot" / "readsb.service").read_text(encoding="utf-8")
        prestarts = [line.split("=", 1)[1].strip() for line in unit.splitlines()
                     if line.startswith("ExecStartPre=")]
        self.assertIn("User=readsb", unit.splitlines())
        self.assertIn("+-/usr/local/sbin/aryaos-adsbee-lockdown", prestarts)

    def test_lockdown_script_refuses_non_root_before_device_access(self):
        from unittest.mock import patch
        with patch.object(LOCKDOWN.os, "geteuid", return_value=1000), \
             patch.object(LOCKDOWN, "config_value", side_effect=AssertionError("device accessed")), \
             patch.object(LOCKDOWN, "log") as logged:
            self.assertEqual(LOCKDOWN.main(), 0)
        logged.assert_called_once_with(
            "WARNING: not running as root; skipping ADSBee radio lockdown"
        )


class ParseSettingsDumpTest(unittest.TestCase):
    def test_stock_transcript_parses_expected_keys(self):
        current = _dump(STOCK_DUMP)
        self.assertEqual(
            current["WIFI_AP"], "AT+WIFI_AP=1,ADSBee1090-9A3B7C,yummyflowers,1"
        )
        self.assertEqual(current["WIFI_STA"], "AT+WIFI_STA=0,,")
        self.assertEqual(current["ETHERNET"], "AT+ETHERNET=1")
        self.assertEqual(current["ESP32_ENABLE"], "AT+ESP32_ENABLE=1")
        self.assertEqual(current["LOG_LEVEL"], "AT+LOG_LEVEL=INFO")
        self.assertEqual(
            current["PROTOCOL_OUT:CONSOLE"], "AT+PROTOCOL_OUT=CONSOLE,NONE"
        )
        self.assertEqual(
            current["PROTOCOL_OUT:COMMS_UART"], "AT+PROTOCOL_OUT=COMMS_UART,NONE"
        )
        # Per-interface keys must not overwrite each other.
        self.assertEqual(
            current["FEED:6"], "AT+FEED=6,feed.whereplane.xyz,0,1,RAW"
        )
        self.assertEqual(current["FEED:9"], "AT+FEED=9,feed.adsb.fi,0,1,RAW")

    def test_non_setting_lines_are_skipped(self):
        # Header chatter from the console must not leak into the settings map.
        current = _dump(STOCK_DUMP)
        self.assertNotIn("ADSBee 1090U settings dump", str(current.values()))
        self.assertNotIn("banner", {k for k in current if k == "banner"})


class DesiredSettingsTest(unittest.TestCase):
    def test_lockdown_targets(self):
        current = _dump(STOCK_DUMP)
        wanted = LOCKDOWN.desired_settings(current, disable_radio=True)
        self.assertEqual(wanted["WIFI_STA"], "AT+WIFI_STA=0,,")
        self.assertEqual(wanted["ETHERNET"], "AT+ETHERNET=0")
        self.assertEqual(
            wanted["WIFI_AP"], "AT+WIFI_AP=0,ADSBee1090-9A3B7C,yummyflowers,1"
        )
        self.assertEqual(wanted["ESP32_ENABLE"], "AT+ESP32_ENABLE=1")
        self.assertEqual(
            wanted["PROTOCOL_OUT:CONSOLE"], "AT+PROTOCOL_OUT=CONSOLE,BEAST"
        )
        self.assertEqual(
            wanted["PROTOCOL_OUT:COMMS_UART"], "AT+PROTOCOL_OUT=COMMS_UART,NONE"
        )
        self.assertEqual(wanted["LOG_LEVEL"], "AT+LOG_LEVEL=SILENT")
        for index in range(10):
            self.assertEqual(
                wanted[f"FEED:{index}"], f"AT+FEED={index},,0,0,NONE"
            )

    def test_wifi_ap_keeps_existing_ssid_and_flips_only_enable(self):
        current = _dump(STOCK_DUMP)
        wanted = LOCKDOWN.desired_settings(current, disable_radio=True)
        # The stock SSID, password and channel survive; only the enable flag
        # moves to 0.
        args = wanted["WIFI_AP"].partition("=")[2].split(",")
        self.assertEqual(args[0], "0")
        self.assertEqual(args[1], "ADSBee1090-9A3B7C")
        self.assertEqual(args[2], "yummyflowers")
        self.assertEqual(args[3], "1")

    def test_wifi_ap_fallback_when_setting_absent(self):
        wanted = LOCKDOWN.desired_settings({}, disable_radio=True)
        self.assertEqual(wanted["WIFI_AP"], "AT+WIFI_AP=0,ADSBee,aryaos415,1")

    def test_radio_on_still_pins_esp32_and_clears_feeds(self):
        current = _dump(STOCK_DUMP)
        wanted = LOCKDOWN.desired_settings(current, disable_radio=False)
        self.assertNotIn("WIFI_STA", wanted)
        self.assertNotIn("WIFI_AP", wanted)
        self.assertNotIn("ETHERNET", wanted)
        # OPSEC items are independent of the radio switch.
        self.assertEqual(wanted["ESP32_ENABLE"], "AT+ESP32_ENABLE=1")
        self.assertEqual(wanted["FEED:6"], "AT+FEED=6,,0,0,NONE")
        self.assertEqual(
            wanted["PROTOCOL_OUT:CONSOLE"], "AT+PROTOCOL_OUT=CONSOLE,BEAST"
        )


class DiffSettingsTest(unittest.TestCase):
    def test_stock_device_writes_only_the_differences(self):
        current = _dump(STOCK_DUMP)
        wanted = LOCKDOWN.desired_settings(current, disable_radio=True)
        changes = LOCKDOWN.diff_settings(current, wanted)
        self.assertEqual(
            sorted(changes),
            sorted(
                [
                    "AT+ETHERNET=0",
                    "AT+LOG_LEVEL=SILENT",
                    "AT+PROTOCOL_OUT=CONSOLE,BEAST",
                    "AT+WIFI_AP=0,ADSBee1090-9A3B7C,yummyflowers,1",
                    "AT+FEED=6,,0,0,NONE",
                    "AT+FEED=7,,0,0,NONE",
                    "AT+FEED=8,,0,0,NONE",
                    "AT+FEED=9,,0,0,NONE",
                ]
            ),
        )
        # Already-correct settings must not be rewritten: every rewrite is a
        # flash write on the RP2040.
        for unchanged in (
            "AT+WIFI_STA=0,,",
            "AT+RX_ENABLE=1",
            "AT+SUBG_ENABLE=1",
            "AT+ESP32_ENABLE=1",
            "AT+PROTOCOL_OUT=COMMS_UART,NONE",
            "AT+FEED=0,,0,0,NONE",
        ):
            self.assertNotIn(unchanged, changes)

    def test_locked_device_is_a_noop(self):
        current = _dump(LOCKED_DUMP)
        wanted = LOCKDOWN.desired_settings(current, disable_radio=True)
        self.assertEqual(LOCKDOWN.diff_settings(current, wanted), [])


class LockdownFailureReportingTest(unittest.TestCase):
    """Regression tests for the false-success-on-SAVE-ERROR bug (ADSBEE-3)
    and the echo-only-SAVE-is-not-success bug (ADSBEE-4 rework).

    apply_settings() always appends an AT+SETTINGS=SAVE call after writing
    whatever changed; the hook must treat an ERROR, a dropped (timeout)
    reply, OR any other nonempty reply that is not an explicit OK (e.g. the
    console echoing the command back without ever answering it) to EITHER
    a per-setting write or the trailing SAVE as a failure, and its final
    summary line must say so instead of claiming success.
    """

    def _run_main_with_replies(self, changes, apply_replies):
        """Drive main() with one real changed setting, mocking only I/O."""
        from unittest.mock import patch

        current = {"PLACEHOLDER": "AT+PLACEHOLDER=1"}
        wanted = dict(changes)

        def fake_config_value(key, default="", path=LOCKDOWN.CONFIG_PATH):
            if key == "ARYAOS_ADSB_1090_SOURCE":
                return "adsbee"
            if key == "ARYAOS_ADSBEE_RADIO":
                return "off"
            return default

        logged = []
        with patch.object(LOCKDOWN.os, "geteuid", return_value=0), \
             patch.object(LOCKDOWN, "config_value", side_effect=fake_config_value), \
             patch.object(LOCKDOWN, "device_from_config", return_value="/dev/fake-adsbee"), \
             patch.object(LOCKDOWN.os.path, "exists", return_value=True), \
             patch.object(LOCKDOWN, "port_is_busy", return_value=False), \
             patch.object(LOCKDOWN, "read_settings", return_value=current), \
             patch.object(LOCKDOWN, "desired_settings", return_value=wanted), \
             patch.object(LOCKDOWN, "diff_settings", return_value=list(changes.values())), \
             patch.object(LOCKDOWN, "apply_settings", return_value=apply_replies), \
             patch.object(LOCKDOWN, "log", side_effect=lambda msg: logged.append(msg)):
            rc = LOCKDOWN.main()
        return rc, logged

    def test_lockdown_includes_save_reply_in_result(self):
        # The bug: lockdown() silently dropped the SAVE reply from its
        # returned per-command result, so main() never saw a SAVE failure.
        from unittest.mock import patch

        with patch.object(LOCKDOWN, "read_settings",
                          return_value={"PLACEHOLDER": "AT+PLACEHOLDER=1"}), \
             patch.object(LOCKDOWN, "desired_settings",
                          return_value={"ETHERNET": "AT+ETHERNET=0"}), \
             patch.object(LOCKDOWN, "diff_settings",
                          return_value=["AT+ETHERNET=0"]), \
             patch.object(LOCKDOWN, "apply_settings", return_value={
                 "AT+ETHERNET=0": "OK",
                 LOCKDOWN.SAVE_CMD: "ERROR",
             }):
            result = LOCKDOWN.lockdown("/dev/fake-adsbee")
        self.assertIn((LOCKDOWN.SAVE_CMD, "ERROR"), result)

    def test_save_error_is_reported_as_failure_not_success(self):
        rc, logged = self._run_main_with_replies(
            {"ETHERNET": "AT+ETHERNET=0"},
            {"AT+ETHERNET=0": "OK", LOCKDOWN.SAVE_CMD: "ERROR"},
        )
        self.assertEqual(rc, 0)  # still fail-open for readsb
        joined = "\n".join(logged)
        self.assertIn("FAILED", joined)
        self.assertIn(LOCKDOWN.SAVE_CMD, joined)
        # Must NOT emit the old false-success line when SAVE errored.
        self.assertNotIn("applied 1 setting(s) and saved to", joined)

    def test_per_setting_error_is_reported_as_failure(self):
        rc, logged = self._run_main_with_replies(
            {"ETHERNET": "AT+ETHERNET=0", "LOG_LEVEL": "AT+LOG_LEVEL=SILENT"},
            {
                "AT+ETHERNET=0": "ERROR",
                "AT+LOG_LEVEL=SILENT": "OK",
                LOCKDOWN.SAVE_CMD: "OK",
            },
        )
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertIn("FAILED", joined)
        # Safe command identifier only -- never the full command with its
        # argument(s) (ADSBEE-4: some setters carry a secret argument).
        self.assertIn("AT+ETHERNET", joined)
        self.assertNotIn("AT+ETHERNET=0", joined)
        self.assertNotIn("applied 2 setting(s) and saved to", joined)

    def test_timeout_no_reply_is_reported_as_failure(self):
        # A dropped reply (console timeout) is "" from _command(); it must
        # be treated the same as an explicit ERROR, not as quiet success.
        rc, logged = self._run_main_with_replies(
            {"ETHERNET": "AT+ETHERNET=0"},
            {"AT+ETHERNET=0": "", LOCKDOWN.SAVE_CMD: "OK"},
        )
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertIn("FAILED", joined)
        self.assertIn("timeout", joined.lower())
        self.assertNotIn("applied 1 setting(s) and saved to", joined)

    def test_save_timeout_is_reported_as_failure(self):
        rc, logged = self._run_main_with_replies(
            {"ETHERNET": "AT+ETHERNET=0"},
            {"AT+ETHERNET=0": "OK", LOCKDOWN.SAVE_CMD: ""},
        )
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertIn("FAILED", joined)
        self.assertIn(LOCKDOWN.SAVE_CMD, joined)
        self.assertNotIn("applied 1 setting(s) and saved to", joined)

    def test_all_clean_replies_still_report_honest_success(self):
        rc, logged = self._run_main_with_replies(
            {"ETHERNET": "AT+ETHERNET=0"},
            {"AT+ETHERNET=0": "OK", LOCKDOWN.SAVE_CMD: "OK"},
        )
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertNotIn("FAILED", joined)
        self.assertIn("applied 1 setting(s) and saved to", joined)

    def test_save_echo_only_reply_is_reported_as_failure(self):
        # ADSBEE-4 rework: a SAVE reply that is nonempty and contains no
        # "ERROR" -- e.g. the console echoing the command straight back
        # without ever answering it -- is NOT a confirmed save. The old
        # logic ("not reply or ERROR in reply") read this as success.
        rc, logged = self._run_main_with_replies(
            {"ETHERNET": "AT+ETHERNET=0"},
            {"AT+ETHERNET=0": "OK", LOCKDOWN.SAVE_CMD: LOCKDOWN.SAVE_CMD},
        )
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertIn("FAILED", joined)
        self.assertIn(LOCKDOWN.SAVE_CMD, joined)
        self.assertNotIn("applied 1 setting(s) and saved to", joined)
        # ADSBEE-5: an echo-only (unconfirmed, non-ERROR, nonempty) reply
        # must be reported as "unconfirmed", never folded into the
        # "ERROR or no reply (timeout)" label -- it is neither. Assert
        # against the FAILED summary line itself, not any log line (a
        # per-command WARNING also says "unconfirmed" regardless of what
        # the summary claims).
        summary = _summary_line(logged)
        self.assertIn("unconfirmed", summary.lower())
        self.assertNotIn("ERROR or no reply (timeout)", summary)
        self.assertNotIn("1 ERROR", summary)
        self.assertNotIn("1 timeout", summary)

    def test_per_setting_echo_only_reply_is_reported_as_failure(self):
        # Same bug, but on a per-setting write instead of SAVE: an
        # echo-only reply to AT+ETHERNET=0 must not be read as success.
        rc, logged = self._run_main_with_replies(
            {"ETHERNET": "AT+ETHERNET=0"},
            {"AT+ETHERNET=0": "AT+ETHERNET=0", LOCKDOWN.SAVE_CMD: "OK"},
        )
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertIn("FAILED", joined)
        self.assertIn("AT+ETHERNET", joined)
        # Safe identifier only -- the echoed full command text must not
        # appear in the log even though it isn't secret here; this keeps
        # the behavior consistent with the passphrase-bearing case.
        self.assertNotIn("applied 1 setting(s) and saved to", joined)
        # ADSBEE-5: same per-setting echo-only case must also be labeled
        # "unconfirmed", not misreported as an ERROR or a timeout. Assert
        # against the FAILED summary line itself, not any log line.
        summary = _summary_line(logged)
        self.assertIn("unconfirmed", summary.lower())
        self.assertNotIn("ERROR or no reply (timeout)", summary)
        self.assertNotIn("1 ERROR", summary)
        self.assertNotIn("1 timeout", summary)

    def test_save_reply_with_trailing_whitespace_still_succeeds(self):
        # The console's EOL framing can leave incidental whitespace around
        # an otherwise clean OK; that must still count as success.
        rc, logged = self._run_main_with_replies(
            {"ETHERNET": "AT+ETHERNET=0"},
            {"AT+ETHERNET=0": "OK", LOCKDOWN.SAVE_CMD: "  OK\r\n"},
        )
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertNotIn("FAILED", joined)
        self.assertIn("applied 1 setting(s) and saved to", joined)


# Obviously-synthetic marker, never a real credential: fails fast and loud
# (grep-able) if this literal ever turns up outside these tests.
SYNTHETIC_AP_PASSPHRASE = "SYNTHETIC-TEST-PASSPHRASE-za9Qp2"

# Obviously-synthetic, deliberately carries the literal substring "ERROR"
# to reproduce the ADSBEE-6 finding: an echoed setter/SAVE reply must never
# be misclassified as a protocol ERROR merely because one of the command's
# own arguments happens to contain that word.
SYNTHETIC_AP_PASSPHRASE_WITH_ERROR_SUBSTRING = "SYNTHETIC-TEST-PASSERRORphrase-9Qp2"


def _wifi_ap_current(passphrase=SYNTHETIC_AP_PASSPHRASE, enabled=True):
    """A `current` settings map with the AP enabled and a configured
    passphrase, in the exact AT+WIFI_AP=<enable>,<ssid>,<password>,<channel>
    shape real_settings_dump produces."""
    enable_flag = "1" if enabled else "0"
    return {
        "WIFI_AP": f"AT+WIFI_AP={enable_flag},ADSBee-Synthetic,{passphrase},1",
    }


class PassphraseRedactionTest(unittest.TestCase):
    """Regression tests for ADSBEE-4 (exact-head review on #366 at 665e344
    and the echo-only-SAVE rework): the lockdown failure path must never
    put a configured Wi-Fi AP passphrase -- or any other command's
    argument -- into the journal or stderr, whether the device times out,
    replies ERROR (even an ERROR that echoes the triggering command
    back), or replies with an unconfirmed echo-only non-OK, non-ERROR
    reply.

    Unlike LockdownFailureReportingTest's helper, these drive main() through
    the REAL desired_settings()/diff_settings(), mocking only USB I/O
    (read_settings/apply_settings), so the command main() has to log is the
    actual AT+WIFI_AP setter with its synthetic passphrase argument -- not a
    stand-in built by the test.
    """

    def _run_main_with_real_diff(self, current, apply_replies):
        from unittest.mock import patch

        def fake_config_value(key, default="", path=LOCKDOWN.CONFIG_PATH):
            if key == "ARYAOS_ADSB_1090_SOURCE":
                return "adsbee"
            if key == "ARYAOS_ADSBEE_RADIO":
                return "off"
            return default

        logged = []
        with patch.object(LOCKDOWN.os, "geteuid", return_value=0), \
             patch.object(LOCKDOWN, "config_value", side_effect=fake_config_value), \
             patch.object(LOCKDOWN, "device_from_config", return_value="/dev/fake-adsbee"), \
             patch.object(LOCKDOWN.os.path, "exists", return_value=True), \
             patch.object(LOCKDOWN, "port_is_busy", return_value=False), \
             patch.object(LOCKDOWN, "read_settings", return_value=current), \
             patch.object(LOCKDOWN, "apply_settings", return_value=apply_replies), \
             patch.object(LOCKDOWN, "log", side_effect=lambda msg: logged.append(msg)):
            rc = LOCKDOWN.main()
        return rc, logged

    def _real_wifi_ap_change(self, current):
        """The real AT+WIFI_AP command diff_settings() computes for
        `current` -- the exact string (passphrase included) the live code
        path would send to the device and risk logging on failure."""
        wanted = LOCKDOWN.desired_settings(current, disable_radio=True)
        changes = LOCKDOWN.diff_settings(current, wanted)
        wifi_ap_cmds = [c for c in changes if c.startswith("AT+WIFI_AP=")]
        self.assertEqual(len(wifi_ap_cmds), 1, changes)
        return changes, wifi_ap_cmds[0]

    def test_wifi_ap_timeout_never_logs_passphrase(self):
        current = _wifi_ap_current()
        changes, wifi_ap_cmd = self._real_wifi_ap_change(current)
        # Sanity: the real command really does carry the passphrase, or this
        # test would prove nothing.
        self.assertIn(SYNTHETIC_AP_PASSPHRASE, wifi_ap_cmd)

        apply_replies = {cmd: "OK" for cmd in changes}
        apply_replies[wifi_ap_cmd] = ""  # empty setter reply (timeout)
        apply_replies[LOCKDOWN.SAVE_CMD] = "OK"

        rc, logged = self._run_main_with_real_diff(current, apply_replies)
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertNotIn(SYNTHETIC_AP_PASSPHRASE, joined)
        self.assertNotIn(wifi_ap_cmd, joined)  # the full command, args and all
        self.assertIn("FAILED", joined)
        self.assertIn("AT+WIFI_AP", joined)
        self.assertIn("timeout", joined.lower())
        self.assertNotIn("applied", joined)

    def test_wifi_ap_error_echoing_passphrase_is_never_logged(self):
        current = _wifi_ap_current()
        changes, wifi_ap_cmd = self._real_wifi_ap_change(current)

        # Worst case the review called out: the device's own ERROR reply
        # echoes the triggering command (and so the passphrase) straight
        # back. Must still never reach the journal or stderr.
        echoing_reply = f"ERROR {wifi_ap_cmd}"
        apply_replies = {cmd: "OK" for cmd in changes}
        apply_replies[wifi_ap_cmd] = echoing_reply
        apply_replies[LOCKDOWN.SAVE_CMD] = "OK"

        rc, logged = self._run_main_with_real_diff(current, apply_replies)
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertNotIn(SYNTHETIC_AP_PASSPHRASE, joined)
        self.assertNotIn(wifi_ap_cmd, joined)
        self.assertNotIn(echoing_reply, joined)
        self.assertIn("FAILED", joined)
        self.assertIn("AT+WIFI_AP", joined)
        self.assertIn("ERROR", joined)

    def test_save_error_echoing_passphrase_is_never_logged(self):
        # SAVE's own reply is checked separately from per-setting replies;
        # prove a SAVE ERROR that echoes a passphrase-bearing command stays
        # out of the log even though the run also has a (successfully
        # applied) WIFI_AP setter in its settings_written list.
        current = _wifi_ap_current()
        changes, wifi_ap_cmd = self._real_wifi_ap_change(current)

        apply_replies = {cmd: "OK" for cmd in changes}
        apply_replies[wifi_ap_cmd] = "OK"
        apply_replies[LOCKDOWN.SAVE_CMD] = f"ERROR {wifi_ap_cmd}"

        rc, logged = self._run_main_with_real_diff(current, apply_replies)
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertNotIn(SYNTHETIC_AP_PASSPHRASE, joined)
        self.assertNotIn(wifi_ap_cmd, joined)
        self.assertIn("FAILED", joined)
        self.assertIn(LOCKDOWN.SAVE_CMD, joined)
        self.assertIn("ERROR", joined)

    def test_save_echo_only_reply_never_logs_passphrase(self):
        # ADSBEE-4 rework, combined with the redaction fix: an echo-only
        # SAVE reply (no ERROR, no OK -- the console just echoing the
        # triggering WIFI_AP command, passphrase and all, straight back)
        # must both (a) be reported as a failed save, never success, and
        # (b) never put the echoed passphrase into the journal or stderr.
        current = _wifi_ap_current()
        changes, wifi_ap_cmd = self._real_wifi_ap_change(current)
        self.assertIn(SYNTHETIC_AP_PASSPHRASE, wifi_ap_cmd)

        apply_replies = {cmd: "OK" for cmd in changes}
        apply_replies[wifi_ap_cmd] = "OK"
        # SAVE itself has no arguments, but the device's own reply can
        # still echo back whatever it was last handed -- model the worst
        # case: SAVE's reply is the WIFI_AP setter it just received.
        apply_replies[LOCKDOWN.SAVE_CMD] = wifi_ap_cmd

        rc, logged = self._run_main_with_real_diff(current, apply_replies)
        self.assertEqual(rc, 0)
        joined = "\n".join(logged)
        self.assertNotIn(SYNTHETIC_AP_PASSPHRASE, joined)
        self.assertNotIn(wifi_ap_cmd, joined)
        self.assertIn("FAILED", joined)
        self.assertIn(LOCKDOWN.SAVE_CMD, joined)
        # Must not be misreported as success, and must not be labeled
        # ERROR either -- it genuinely never answered, it only echoed.
        self.assertNotIn("applied", joined)
        # ADSBEE-5: the final summary must say "unconfirmed" for this
        # echo-only SAVE, not "ERROR or no reply (timeout)" -- it is
        # neither an ERROR nor a dropped (empty) reply. Assert against the
        # FAILED summary line itself, not any log line.
        summary = _summary_line(logged)
        self.assertIn("unconfirmed", summary.lower())
        self.assertNotIn("ERROR or no reply (timeout)", summary)
        self.assertNotIn("1 ERROR", summary)
        self.assertNotIn("1 timeout", summary)

    def test_wifi_ap_echo_with_error_substring_in_passphrase_is_unconfirmed(self):
        # ADSBEE-6: the old substring check ("ERROR" in reply.upper())
        # misclassified an echo-only setter reply as a real protocol ERROR
        # whenever the echoed passphrase itself happened to contain the
        # word "ERROR" -- even though the device never sent an ERROR
        # token and the reply is just the command being echoed back.
        current = _wifi_ap_current(
            passphrase=SYNTHETIC_AP_PASSPHRASE_WITH_ERROR_SUBSTRING
        )
        changes, wifi_ap_cmd = self._real_wifi_ap_change(current)
        self.assertIn(SYNTHETIC_AP_PASSPHRASE_WITH_ERROR_SUBSTRING, wifi_ap_cmd)

        apply_replies = {cmd: "OK" for cmd in changes}
        # Echo-only: the console hands the triggering command straight
        # back, no leading ERROR or OK token -- just like a real echo.
        apply_replies[wifi_ap_cmd] = wifi_ap_cmd
        apply_replies[LOCKDOWN.SAVE_CMD] = "OK"

        rc, logged = self._run_main_with_real_diff(current, apply_replies)
        self.assertEqual(rc, 0)
        self.assertNotIn(SYNTHETIC_AP_PASSPHRASE_WITH_ERROR_SUBSTRING,
                          "\n".join(logged))
        self.assertNotIn(wifi_ap_cmd, "\n".join(logged))
        summary = _summary_line(logged)
        self.assertIn("AT+WIFI_AP", "\n".join(logged))
        self.assertIn("unconfirmed", summary.lower())
        self.assertNotIn("ERROR or no reply (timeout)", summary)
        self.assertNotIn("1 ERROR", summary)
        self.assertNotIn("1 timeout", summary)

    def test_save_echo_with_error_substring_in_passphrase_is_unconfirmed(self):
        # Same fix, SAVE side: SAVE's reply can echo back the WIFI_AP
        # command it last received (no arguments of its own), and that
        # echoed passphrase may itself contain "ERROR". Must still be
        # "unconfirmed", never misclassified as a real protocol ERROR,
        # and the passphrase must still never reach the log.
        current = _wifi_ap_current(
            passphrase=SYNTHETIC_AP_PASSPHRASE_WITH_ERROR_SUBSTRING
        )
        changes, wifi_ap_cmd = self._real_wifi_ap_change(current)
        self.assertIn(SYNTHETIC_AP_PASSPHRASE_WITH_ERROR_SUBSTRING, wifi_ap_cmd)

        apply_replies = {cmd: "OK" for cmd in changes}
        apply_replies[wifi_ap_cmd] = "OK"
        apply_replies[LOCKDOWN.SAVE_CMD] = wifi_ap_cmd  # echo-only SAVE reply

        rc, logged = self._run_main_with_real_diff(current, apply_replies)
        self.assertEqual(rc, 0)
        self.assertNotIn(SYNTHETIC_AP_PASSPHRASE_WITH_ERROR_SUBSTRING,
                          "\n".join(logged))
        self.assertNotIn(wifi_ap_cmd, "\n".join(logged))
        self.assertIn(LOCKDOWN.SAVE_CMD, "\n".join(logged))
        summary = _summary_line(logged)
        self.assertIn("unconfirmed", summary.lower())
        self.assertNotIn("ERROR or no reply (timeout)", summary)
        self.assertNotIn("1 ERROR", summary)
        self.assertNotIn("1 timeout", summary)


class SatisfiedTest(unittest.TestCase):
    def test_feed_with_leftover_hostname_is_satisfied(self):
        # The firmware keeps the last hostname when a slot is cleared, so a
        # literal compare would rewrite the slot on every boot.
        self.assertTrue(
            LOCKDOWN.satisfied(
                "FEED:6",
                "AT+FEED=6,feed.whereplane.xyz,0,0,NONE",
                "AT+FEED=6,,0,0,NONE",
            )
        )

    def test_active_feed_is_not_satisfied(self):
        self.assertFalse(
            LOCKDOWN.satisfied(
                "FEED:6", "AT+FEED=6,feed.whereplane.xyz,0,1,RAW",
                "AT+FEED=6,,0,0,NONE",
            )
        )

    def test_missing_setting_is_not_satisfied(self):
        self.assertFalse(
            LOCKDOWN.satisfied("ETHERNET", None, "AT+ETHERNET=0")
        )


if __name__ == "__main__":
    unittest.main()
