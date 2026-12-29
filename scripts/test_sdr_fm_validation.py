#!/usr/bin/env python3
"""Offline tests for the SDR FM helper's frequency and rate validation.

numpy, SoapySDR and scipy are synthetic modules placed in sys.modules for
each call, and stdout is a capture, so no test needs a receiver, opens a
device, starts a stream or writes PCM anywhere.
"""

from __future__ import annotations

import contextlib
import importlib.machinery
import importlib.util
import io
import math
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).parents[1]
HELPER = ROOT / "shared_files/aryaos/aryaos-sdr-fm"
LOADER = importlib.machinery.SourceFileLoader("aryaos_sdr_fm", str(HELPER))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
sdr_fm = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(sdr_fm)

RX = "synthetic-RX"
CS16 = "synthetic-CS16"
LIME = {"driver": "lime", "serial": "SYNTH-0001"}
FREQ = ["--freq", "144.390M"]
SETUP = ["enumerate", "Device", "setSampleRate", "setFrequency", "setGainMode", "setGain"]
STREAM_CALLS = {"setupStream", "activateStream", "readStream", "deactivateStream", "closeStream"}
INSTALL_HINT = "install: apt install python3-numpy python3-scipy python3-soapysdr\n"


class FakeRadio:
    """A synthetic SoapySDR module that records every call in order."""

    def __init__(self, found=(), fail=None, reads=()):
        self.found = list(found)
        self.fail = dict(fail or {})
        self.reads = list(reads)
        self.events = []
        self.stream = types.SimpleNamespace(name="synthetic-stream")
        radio = self

        class Device:
            @staticmethod
            def enumerate(*args):
                radio.call("enumerate", *args)
                return list(radio.found)

            def __init__(self, args):
                radio.call("Device", args)

            def setSampleRate(self, *args):
                radio.call("setSampleRate", *args)

            def setFrequency(self, *args):
                radio.call("setFrequency", *args)

            def setGainMode(self, *args):
                radio.call("setGainMode", *args)

            def setGain(self, *args):
                radio.call("setGain", *args)

            def setAntenna(self, *args):
                radio.call("setAntenna", *args)

            def setupStream(self, *args):
                radio.call("setupStream", *args)
                return radio.stream

            def activateStream(self, *args):
                radio.call("activateStream", *args)

            def readStream(self, stream, buffs, num, timeoutUs=None):
                radio.call("readStream", stream, len(buffs), num, timeoutUs)
                if not radio.reads:
                    raise AssertionError("readStream called after the synthetic reads ran out")
                return types.SimpleNamespace(ret=radio.reads.pop(0))

            def deactivateStream(self, *args):
                radio.call("deactivateStream", *args)

            def closeStream(self, *args):
                radio.call("closeStream", *args)

        self.module = types.ModuleType("SoapySDR")
        self.module.Device = Device
        self.module.SOAPY_SDR_RX = RX
        self.module.SOAPY_SDR_CS16 = CS16

    def call(self, name, *args):
        self.events.append((name,) + args)
        if name in self.fail:
            raise self.fail[name]

    def names(self):
        return [event[0] for event in self.events]

    def last(self, name):
        matches = [event for event in self.events if event[0] == name]
        if not matches:
            raise AssertionError(f"{name} was never called: {self.events!r}")
        return matches[-1]


def fake_numpy():
    np = types.ModuleType("numpy")
    np.pi = math.pi
    np.int16 = "int16"
    np.float32 = "float32"
    np.complex64 = complex
    np.zeros = lambda count, dtype=None: [0] * int(count)
    return np


def fake_scipy(filters):
    scipy = types.ModuleType("scipy")
    signal = types.ModuleType("scipy.signal")

    def firwin(numtaps, cutoff, fs=None):
        filters.append(("firwin", numtaps, cutoff, fs))
        return [0.0] * numtaps

    def lfilter(*args, **kwargs):
        raise AssertionError("no sample may reach a filter")

    signal.firwin = firwin
    signal.butter = lambda order, freq, btype=None, fs=None: ([1.0], [1.0])
    signal.lfilter_zi = lambda b, a: 0.0
    signal.lfilter = lfilter
    scipy.signal = signal
    return scipy, signal


class CaptureStdout(io.StringIO):
    def __init__(self):
        super().__init__()
        self.buffer = io.BytesIO()


class HelperTestCase(unittest.TestCase):
    def run_main(self, argv, radio=None, missing=()):
        self.radio = radio or FakeRadio()
        self.filters = []
        scipy, signal = fake_scipy(self.filters)
        modules = {
            "numpy": fake_numpy(),
            "SoapySDR": self.radio.module,
            "scipy": scipy,
            "scipy.signal": signal,
        }
        for name in missing:
            modules[name] = None
        self.stdout = CaptureStdout()
        stderr = io.StringIO()
        try:
            with mock.patch.dict(sys.modules, modules), mock.patch.object(
                sys, "stdout", self.stdout
            ), contextlib.redirect_stderr(stderr):
                return sdr_fm.main(list(argv))
        finally:
            self.stderr = stderr.getvalue()

    def assert_nothing_written(self):
        self.assertEqual(self.stdout.getvalue(), "")
        self.assertEqual(self.stdout.buffer.getvalue(), b"")

    def assert_refused_before_radio(self):
        self.assertEqual(self.radio.events, [])
        self.assertEqual(self.filters, [])
        self.assert_nothing_written()

    def run_until_gain(self, argv):
        """Run main against one device whose setGain fails, before any stream."""
        radio = FakeRadio(found=[LIME], fail={"setGain": RuntimeError("synthetic gain fault")})
        rc = self.run_main(argv, radio)
        self.assertEqual(rc, 1)
        self.assertEqual(self.stderr, "aryaos-sdr-fm: device setup failed: synthetic gain fault\n")
        self.assertEqual(radio.names(), SETUP)
        self.assertEqual(self.filters, [])
        self.assert_nothing_written()
        return radio


class ParseFreqTests(unittest.TestCase):
    def test_plain_hertz_needs_no_suffix(self):
        for text, expected in [
            ("144390000", 144390000.0),
            ("0.5", 0.5),
            ("1e6", 1e6),
            (1090000000, 1090000000.0),
        ]:
            with self.subTest(text=text):
                value = sdr_fm.parse_freq(text)
                self.assertIsInstance(value, float)
                self.assertEqual(value, expected)

    def test_k_m_g_suffixes_scale_in_either_case(self):
        for text, expected in [
            ("144390k", 144390000.0),
            ("144390K", 144390000.0),
            ("144.390M", 144390000.0),
            ("144.390m", 144390000.0),
            ("433.92M", 433920000.0),
            ("1.09G", 1090000000.0),
            ("1.09g", 1090000000.0),
        ]:
            with self.subTest(text=text):
                self.assertAlmostEqual(sdr_fm.parse_freq(text), expected, delta=1e-3)

    def test_surrounding_whitespace_is_ignored(self):
        for text, expected in [
            ("  162.400M\n", 162400000.0),
            ("\t433.92m ", 433920000.0),
            (" 1090000000 ", 1090000000.0),
            ("162.4 M", 162400000.0),
        ]:
            with self.subTest(text=text):
                self.assertAlmostEqual(sdr_fm.parse_freq(text), expected, delta=1e-3)

    def test_invalid_frequency_raises_value_error(self):
        for text in ["", "   ", "M", "k", "abc", "144.39MHz", "1.5kk", "k144", "12x", "1,5M", None]:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    sdr_fm.parse_freq(text)


class RateValidationTests(HelperTestCase):
    def test_sdr_rate_not_a_multiple_of_audio_rate_is_refused_before_enumeration(self):
        for sdr_rate, audio_rate in [
            ("250000", "48000"),
            ("1000000", "48000"),
            ("240001.5", "48000"),
            ("100000", "22050"),
        ]:
            with self.subTest(sdr_rate=sdr_rate, audio_rate=audio_rate):
                rc = self.run_main(FREQ + ["--sdr-rate", sdr_rate, "--audio-rate", audio_rate], FakeRadio(found=[LIME]))
                self.assertEqual(rc, 2)
                self.assertEqual(
                    self.stderr,
                    f"aryaos-sdr-fm: --sdr-rate {float(sdr_rate):.0f} is not an integer "
                    f"multiple of --audio-rate {audio_rate}\n",
                )
                self.assert_refused_before_radio()

    def test_sdr_rate_below_one_audio_sample_is_refused(self):
        for sdr_rate in ["0.5", "1", "20000"]:
            with self.subTest(sdr_rate=sdr_rate):
                rc = self.run_main(FREQ + ["--sdr-rate", sdr_rate], FakeRadio(found=[LIME]))
                self.assertEqual(rc, 2)
                self.assertIn(f"--sdr-rate {float(sdr_rate):.0f} is not an integer multiple", self.stderr)
                self.assert_refused_before_radio()

    def test_multiple_within_one_hz_is_accepted_and_given_to_the_device(self):
        for sdr_rate, audio_rate in [
            ("240000", "48000"),
            ("240000.5", "48000"),
            ("240001", "48000"),
            ("239999", "48000"),
            ("480000", "48000"),
            ("2400000", "48000"),
            ("220500", "44100"),
        ]:
            with self.subTest(sdr_rate=sdr_rate, audio_rate=audio_rate):
                radio = self.run_until_gain(FREQ + ["--sdr-rate", sdr_rate, "--audio-rate", audio_rate])
                self.assertEqual(radio.last("setSampleRate"), ("setSampleRate", RX, 0, float(sdr_rate)))

    def test_default_sdr_rate_is_smallest_multiple_of_five_or_more_reaching_240k(self):
        for audio_rate, expected in [
            ("48000", 240000),
            ("24000", 240000),
            ("8000", 240000),
            ("22050", 242550),
            ("44100", 264600),
            ("250000", 1250000),
        ]:
            with self.subTest(audio_rate=audio_rate):
                radio = self.run_until_gain(FREQ + ["--audio-rate", audio_rate])
                self.assertEqual(radio.last("setSampleRate"), ("setSampleRate", RX, 0, expected))

    def test_non_integer_audio_rate_is_refused_by_the_parser(self):
        for audio_rate in ["48000.5", "48k", "", "fast"]:
            with self.subTest(audio_rate=audio_rate):
                with self.assertRaises(SystemExit) as raised:
                    self.run_main(FREQ + ["--audio-rate", audio_rate], FakeRadio(found=[LIME]))
                self.assertEqual(raised.exception.code, 2)
                self.assertIn(f"argument --audio-rate: invalid int value: '{audio_rate}'", self.stderr)
                self.assert_refused_before_radio()

    def test_non_numeric_sdr_rate_is_refused_by_the_parser(self):
        for sdr_rate in ["fast", "240k"]:
            with self.subTest(sdr_rate=sdr_rate):
                with self.assertRaises(SystemExit) as raised:
                    self.run_main(FREQ + ["--sdr-rate", sdr_rate], FakeRadio(found=[LIME]))
                self.assertEqual(raised.exception.code, 2)
                self.assertIn(f"argument --sdr-rate: invalid float value: '{sdr_rate}'", self.stderr)
                self.assert_refused_before_radio()

    def test_missing_freq_is_refused_by_the_parser(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_main(["--audio-rate", "48000"], FakeRadio(found=[LIME]))
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("the following arguments are required: --freq", self.stderr)
        self.assert_refused_before_radio()


class FrequencyTests(HelperTestCase):
    def test_invalid_freq_is_refused_before_any_radio_call(self):
        for freq in ["abc", "144.39MHz", "M"]:
            with self.subTest(freq=freq):
                try:
                    rc = self.run_main(["--freq", freq], FakeRadio(found=[LIME]))
                except ValueError:
                    # Legacy helper behavior; a clean CLI error is also valid.
                    pass
                except SystemExit as exc:
                    self.assertEqual(exc.code, 2)
                    self.assertIn("freq", self.stderr.lower())
                    self.assertIn("error", self.stderr.lower())
                    self.assertNotIn("Traceback", self.stderr)
                else:
                    self.assertEqual(rc, 2)
                    self.assertIn("freq", self.stderr.lower())
                    self.assertIn("error", self.stderr.lower())
                    self.assertNotIn("Traceback", self.stderr)
                self.assert_refused_before_radio()

    def test_device_is_tuned_to_the_parsed_frequency(self):
        for freq, expected in [
            ("144.390M", 144390000.0),
            ("1090000k", 1090000000.0),
            (" 162.4m ", 162400000.0),
            ("433920000", 433920000.0),
        ]:
            with self.subTest(freq=freq):
                radio = self.run_until_gain(["--freq", freq])
                name, channel_dir, channel, value = radio.last("setFrequency")
                self.assertEqual((name, channel_dir, channel), ("setFrequency", RX, 0))
                self.assertAlmostEqual(value, expected, delta=1e-3)


class DeviceDiscoveryTests(HelperTestCase):
    def test_no_device_returns_1_without_opening_one(self):
        rc = self.run_main(FREQ, FakeRadio(found=[]))
        self.assertEqual(rc, 1)
        self.assertEqual(self.stderr, "aryaos-sdr-fm: no SoapySDR device found\n")
        self.assertEqual(self.radio.events, [("enumerate",)])
        self.assertEqual(self.filters, [])
        self.assert_nothing_written()

    def test_device_string_is_passed_to_enumeration(self):
        rc = self.run_main(FREQ + ["--device", "driver=lime"], FakeRadio(found=[]))
        self.assertEqual(rc, 1)
        self.assertEqual(self.radio.events, [("enumerate", "driver=lime")])
        self.assert_nothing_written()

    def test_enumeration_error_returns_1_without_opening_a_device(self):
        radio = FakeRadio(found=[LIME], fail={"enumerate": RuntimeError("synthetic bus fault")})
        rc = self.run_main(FREQ, radio)
        self.assertEqual(rc, 1)
        self.assertEqual(self.stderr, "aryaos-sdr-fm: enumeration failed: synthetic bus fault\n")
        self.assertEqual(radio.events, [("enumerate",)])
        self.assertEqual(self.filters, [])
        self.assert_nothing_written()

    def test_first_enumerated_result_is_opened_whole_and_agc_turned_off(self):
        radio = FakeRadio(
            found=[LIME, {"driver": "rtlsdr"}],
            fail={"setGain": RuntimeError("synthetic gain fault")},
        )
        rc = self.run_main(FREQ, radio)
        self.assertEqual(rc, 1)
        self.assertEqual(radio.names(), SETUP)
        self.assertIs(radio.events[1][1], LIME)
        self.assertEqual(radio.events[2], ("setSampleRate", RX, 0, 240000))
        self.assertEqual(radio.events[4], ("setGainMode", RX, 0, False))
        self.assertEqual(radio.events[5], ("setGain", RX, 0, 40.0))
        self.assert_nothing_written()

    def test_device_open_failure_returns_1_before_any_setting(self):
        radio = FakeRadio(found=[LIME], fail={"Device": RuntimeError("synthetic open fault")})
        rc = self.run_main(FREQ, radio)
        self.assertEqual(rc, 1)
        self.assertEqual(self.stderr, "aryaos-sdr-fm: device setup failed: synthetic open fault\n")
        self.assertEqual(radio.names(), ["enumerate", "Device"])
        self.assertEqual(self.filters, [])
        self.assert_nothing_written()

    def test_agc_refusal_is_tolerated_and_gain_and_antenna_are_set(self):
        radio = FakeRadio(
            found=[LIME],
            fail={
                "setGainMode": RuntimeError("synthetic AGC refusal"),
                "setAntenna": RuntimeError("synthetic antenna fault"),
            },
        )
        rc = self.run_main(FREQ + ["--gain", "32.5", "--antenna", "LNAW"], radio)
        self.assertEqual(rc, 1)
        self.assertEqual(self.stderr, "aryaos-sdr-fm: device setup failed: synthetic antenna fault\n")
        self.assertEqual(radio.names(), SETUP + ["setAntenna"])
        self.assertEqual(radio.last("setGain"), ("setGain", RX, 0, 32.5))
        self.assertEqual(radio.last("setAntenna"), ("setAntenna", RX, 0, "LNAW"))
        self.assertTrue(STREAM_CALLS.isdisjoint(radio.names()))
        self.assert_nothing_written()


class MissingDependencyTests(HelperTestCase):
    def test_missing_module_returns_1_before_any_radio_call(self):
        for name in ["numpy", "SoapySDR", "scipy"]:
            with self.subTest(name=name):
                rc = self.run_main(FREQ, FakeRadio(found=[LIME]), missing=[name])
                self.assertEqual(rc, 1)
                self.assertTrue(self.stderr.startswith("aryaos-sdr-fm: missing dependency: "), self.stderr)
                self.assertIn(name, self.stderr.splitlines()[0])
                self.assertTrue(self.stderr.endswith(INSTALL_HINT), self.stderr)
                self.assert_refused_before_radio()


class StreamControlTests(HelperTestCase):
    """Positive controls: valid settings do reach the stream calls that the refusals never make."""

    def test_valid_settings_open_one_stream_and_close_it_when_it_dies(self):
        radio = FakeRadio(found=[LIME], reads=[0, -5, -1])
        rc = self.run_main(FREQ, radio)
        self.assertEqual(rc, 0)
        self.assertEqual(
            radio.names(),
            SETUP
            + ["setupStream", "activateStream", "readStream", "readStream", "readStream"]
            + ["deactivateStream", "closeStream"],
        )
        stream = radio.stream
        self.assertEqual(radio.last("setupStream"), ("setupStream", RX, CS16))
        self.assertEqual(radio.last("activateStream"), ("activateStream", stream))
        self.assertEqual(radio.last("readStream"), ("readStream", stream, 1, 65536, 1000000))
        self.assertEqual(radio.last("deactivateStream"), ("deactivateStream", stream))
        self.assertEqual(radio.last("closeStream"), ("closeStream", stream))
        self.assertEqual(self.filters, [("firwin", 129, 6250.0, 240000)])
        self.assertEqual(
            self.stderr,
            "aryaos-sdr-fm: 144.3900 MHz  sdr=240k  decim=5  audio=48000  gain=40dB\n",
        )
        self.assert_nothing_written()

    def test_audio_rate_and_bandwidth_set_the_channel_filter(self):
        radio = FakeRadio(found=[LIME], reads=[-1])
        argv = FREQ + ["--audio-rate", "24000", "--bandwidth", "50000", "--gain", "30", "--antenna", "LNAW"]
        rc = self.run_main(argv, radio)
        self.assertEqual(rc, 0)
        self.assertEqual(self.filters, [("firwin", 129, 10800.0, 240000)])
        self.assertEqual(
            self.stderr,
            "aryaos-sdr-fm: 144.3900 MHz  sdr=240k  decim=10  audio=24000  gain=30dB  antenna=LNAW\n",
        )
        self.assertEqual(radio.names()[-2:], ["deactivateStream", "closeStream"])
        self.assert_nothing_written()


class IsolatedImportTests(unittest.TestCase):
    def test_import_loads_no_radio_stack_and_prints_nothing(self):
        probe = "\n".join(
            [
                "import importlib.abc, importlib.machinery, importlib.util, sys",
                "class Refuse(importlib.abc.MetaPathFinder):",
                "    def find_spec(self, name, path=None, target=None):",
                "        if name.split('.')[0] in ('numpy', 'SoapySDR', 'scipy'):",
                "            raise SystemExit('unexpected import: ' + name)",
                "        return None",
                "sys.meta_path.insert(0, Refuse())",
                "loader = importlib.machinery.SourceFileLoader('aryaos_sdr_fm_probe', sys.argv[1])",
                "module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))",
                "loader.exec_module(module)",
                "print(module.parse_freq('144390k'))",
            ]
        )
        done = subprocess.run(
            [sys.executable, "-I", "-B", "-c", probe, str(HELPER)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "144390000.0\n")
        self.assertEqual(done.stderr, "")


if __name__ == "__main__":
    unittest.main()
