#!/usr/bin/env python3
"""Unit tests for the landing portal status CGI."""

import contextlib
import copy
import importlib.machinery
import importlib.util
import io
import json
import socket
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).parents[1] / "shared_files/aryaos/cgi-bin/aryaos-portal-status"
LOADER = importlib.machinery.SourceFileLoader("aryaos_portal_status", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
PORTAL = importlib.util.module_from_spec(SPEC)
with mock.patch.object(sys, "path", [str(Path(__file__).parents[1] / "shared_files/aryaos"), *sys.path]):
    LOADER.exec_module(PORTAL)


class CapabilitiesResponseTestCase(unittest.TestCase):
    def test_relay_radios_do_not_report_sensor_decoders_down(self):
        with mock.patch.object(PORTAL, "read_capabilities", return_value=[]), mock.patch.object(
            PORTAL, "SYSTEMCTL", sys.executable
        ), mock.patch.object(PORTAL, "run", return_value=("inactive", 3, "")):
            devices = []
            PORTAL._gather_sdr_services(devices)
        self.assertFalse(any(dev["state"] == "down" for dev in devices))

    def test_adsbee_air_without_uat_does_not_report_dump978_down(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "aryaos-config.txt"
            config.write_text(
                'ARYAOS_CAPABILITIES="adsb rid"\n'
                'ARYAOS_ADSB_1090_SOURCE="adsbee"\n', encoding="utf-8"
            )
            with mock.patch.object(PORTAL, "SITE_CONFIG", config), mock.patch.object(
                PORTAL, "SYSTEMCTL", sys.executable
            ), mock.patch.object(PORTAL, "run", return_value=("inactive", 3, "")) as run:
                devices = []
                PORTAL._gather_sdr_services(devices)
        self.assertEqual([(dev["label"], dev["state"]) for dev in devices],
                         [("readsb", "down")])
        run.assert_called_once_with([sys.executable, "is-active", "readsb"], timeout=2)

    def test_adsbee_air_with_explicit_uat_still_reports_dump978_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "aryaos-config.txt"
            config.write_text(
                'ARYAOS_CAPABILITIES="adsb uat rid"\n'
                'ARYAOS_ADSB_1090_SOURCE="adsbee"\n', encoding="utf-8"
            )
            with mock.patch.object(PORTAL, "SITE_CONFIG", config), mock.patch.object(
                PORTAL, "SYSTEMCTL", sys.executable
            ), mock.patch.object(PORTAL, "run", return_value=("inactive", 3, "")):
                devices = []
                PORTAL._gather_sdr_services(devices)
        self.assertEqual([(dev["label"], dev["state"]) for dev in devices],
                         [("dump978-fa", "down"), ("readsb", "down")])

    def test_in_role_radio_failure_is_still_reported(self):
        with mock.patch.object(PORTAL, "read_capabilities", return_value=["adsb", "uat"]), mock.patch.object(
            PORTAL, "SYSTEMCTL", sys.executable
        ), mock.patch.object(PORTAL, "run", return_value=("inactive", 3, "")):
            devices = []
            PORTAL._gather_sdr_services(devices)
        self.assertEqual({dev["label"] for dev in devices if dev["state"] == "down"},
                         {"readsb", "dump978-fa"})

    def test_target_only_exposes_public_multicast(self):
        mesh = "udp+wo://239.2.3.1:6969"
        self.assertEqual(self.cgi_response(None, mesh).get("cot_target"), {
            "url": mesh, "label": "ATAK Mesh SA (1-way)",
        })
        tls = self.cgi_response(None, "tls://not-a-real-pass@tak.example:8089")
        self.assertNotIn("cot_target", tls)
        self.assertEqual(tls["cot_target_state"], "not_shown")
        self.assertNotIn("not-a-real-pass", json.dumps(tls))
        disabled = self.cgi_response(None, mesh, enabled=False)
        self.assertNotIn("cot_target", disabled)
        self.assertEqual(disabled["cot_target_state"], "unset")
        self.assertEqual(self.cgi_response(None)["cot_target_state"], "unset")
        self.assertEqual(self.cgi_response(None, mesh)["cot_target_state"], "public")
        with tempfile.TemporaryDirectory() as directory:
            bridge = Path(directory) / "cotbridge.ini"
            bridge.write_text("[lane:site-output]\nenabled=true\n")
            with mock.patch.object(PORTAL, "COTBRIDGE_INI", bridge):
                self.assertEqual(PORTAL.public_cot_target_status(), ("unknown", None))

    def test_output_chip_distinguishes_private_unset_public_and_legacy_status(self):
        """Run the real CGI payload through the shipped portal JS, with no network."""
        import shutil
        if not shutil.which("node"):
            self.skipTest("node unavailable")
        cases = [
            ("tls://not-a-real-pass@tak.example:8089", True, "TARGET NOT SHOWN", "aos-tile--off"),
            ("udp+wo://239.2.3.1:6969", False, "NOT CONFIGURED", "aos-tile--warn"),
            (None, True, "NOT CONFIGURED", "aos-tile--warn"),
            ("udp+wo://239.2.3.1:6969", True, "ATAK Mesh SA (1-way)", "aos-tile--ok"),
        ]
        for target, enabled, label, klass in cases:
            with self.subTest(target=target, enabled=enabled):
                data = self.cgi_response(None, target, enabled=enabled)
                result = self.render_output(data)
                self.assertEqual(result["label"], label)
                self.assertIn(klass, result["classes"])
                self.assertNotIn("not-a-real-pass", json.dumps(result))
                if klass != "aos-tile--ok":
                    self.assertEqual(result["url"], "")
        legacy = self.render_output({})
        self.assertEqual(legacy["label"], "NO PUBLIC TARGET")
        self.assertNotIn("NOT CONFIGURED", legacy["aria"])
        failed = self.render_output(None)
        self.assertIn("aos-tile--pending", failed["classes"])

    def render_output(self, data):
        probe = SCRIPT.parents[3] / "scripts/portal_output_probe.cjs"
        result = subprocess.run(["node", str(probe)], input=json.dumps(data), text=True,
                                capture_output=True, check=True)
        return json.loads(result.stdout)

    def cgi_response(self, config, target=None, enabled=True):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            config_path = Path(directory) / "aryaos-config.txt"
            if config is not None:
                config_path.write_text(config, encoding="utf-8")
            bridge = Path(directory) / "cotbridge.ini"
            if target:
                bridge.write_text(f"[lane:site-output]\nenabled={enabled}\negress_cot_url={target}\n")
            stack.enter_context(mock.patch.object(PORTAL, "COTBRIDGE_INI", bridge, create=True))
            stack.enter_context(mock.patch.object(PORTAL, "SITE_CONFIG", config_path, create=True))
            stack.enter_context(mock.patch.dict(PORTAL.os.environ, {"REQUEST_METHOD": "GET"}))
            for name, value in {
                "gather_gps": {"ok": False}, "gather_radios": {"devices": []},
                "gather_system": {"ok": True},
                "_probe_uptime": "1 hour", "primary_ip": "", "_probe_ipv4_block": "",
            }.items():
                stack.enter_context(mock.patch.object(PORTAL, name, return_value=value))
            stack.enter_context(mock.patch.object(PORTAL.socket, "getfqdn", return_value="example-node.local"))
            stack.enter_context(mock.patch.object(PORTAL.socket, "gethostname", return_value="example-node"))
            stack.enter_context(mock.patch.object(PORTAL, "SYSTEMCTL", sys.executable))
            stack.enter_context(mock.patch.object(PORTAL, "run", side_effect=TakGatewayTestCase.systemctl_run({
                "aiscot": ("loaded", "active", "enabled"),
                "sikw00fcot": ("loaded", "active", "enabled"),
                "dronecot-dronescout": ("loaded", "active", "enabled"),
            })))
            output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            PORTAL.main()
            headers, body = output.getvalue().split("\r\n\r\n", 1)
            self.assertIn("Content-Type: application/json", headers)
            self.assertNotIn("not-a-real-pass", body)
            return json.loads(body)

    def test_only_capability_tokens_are_added_to_status(self):
        data = self.cgi_response(
            'ARYAOS_ROLE="maritime"\nARYAOS_CAPABILITIES=ais\n'
            '#ARYAOS_CAPABILITIES=ais\nUNRELATED_PASSWORD=not-a-real-pass\n'
            'ARYAOS_CAPABILITIES="adsb  rid"\n'
        )
        self.assertEqual(data["capabilities"], ["adsb", "rid"])
        self.assertNotIn("role", data)

    def test_raw_gateway_inventory_excludes_retired_ids_and_labels(self):
        for caps, aircraft in (("adsb rid", ["adsbcot"]), ("uat", ["dump978-fa"]),
                               ("adsb uat", ["adsbcot", "dump978-fa"]), ("", ["adsbcot"])):
            with self.subTest(caps=caps):
                data = self.cgi_response(f'ARYAOS_CAPABILITIES="{caps}"\n')
                self.assertEqual(data["capabilities"], caps.split())
                gateways = data["tak_gateways"]
                self.assertTrue(gateways["ok"], gateways["error"])
                self.assertEqual([item["id"] for item in gateways["items"]],
                                 ["cotbridge", "lincot", "adsbcot", "dronecot"])
                self.assertNotRegex(json.dumps(gateways, ensure_ascii=False),
                                    r"aiscot|sikw00fcot|\bAIS\b|\bSiK\b|(?i:maritime)")
                members = {item["id"]: [unit["id"] for unit in item["units"]]
                           for item in gateways["items"]}
                self.assertEqual(members, {
                    "cotbridge": ["cotbridge"], "lincot": ["lincot"], "adsbcot": aircraft,
                    "dronecot": ["dronecot-dji", "dronecot-wifi", "dronecot-ble", "dronecot-dronescout"],
                })

    def test_hil_validator_accepts_air_and_rejects_retired_gateway_rows(self):
        path = Path(__file__).parent / "aryaos-test" / "validate_portal.py"
        spec = importlib.util.spec_from_file_location("validate_portal", path)
        assert spec is not None and spec.loader is not None
        validator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(validator)
        air = self.cgi_response('ARYAOS_CAPABILITIES="adsb rid"\n')
        air["tak_gateways"]["items"] = [item for item in air["tak_gateways"]["items"]
                                        if item["id"] not in {"aiscot", "sikw00fcot"}]
        self.assertEqual(validator.validate(air)[0], [])
        for retired in ("aiscot", "sikw00fcot"):
            for placement in ("item", "member"):
                with self.subTest(retired=retired, placement=placement):
                    polluted = copy.deepcopy(air)
                    items = polluted["tak_gateways"]["items"]
                    rows = items if placement == "item" else items[0]["units"]
                    rows.append({"id": retired})
                    self.assertTrue(validator.validate(polluted)[0])
        for member_id in ("dronecot-dji", "dronecot-wifi", "dronecot-ble", "dronecot-dronescout"):
            with self.subTest(missing_member=member_id):
                incomplete = copy.deepcopy(air)
                uas = incomplete["tak_gateways"]["items"][-1]
                uas["units"] = [unit for unit in uas["units"] if unit["id"] != member_id]
                self.assertTrue(validator.validate(incomplete)[0])

    def test_empty_missing_or_unknown_capabilities_return_empty_list(self):
        for config in (None, '#ARYAOS_CAPABILITIES=adsb\n', 'ARYAOS_CAPABILITIES=""\n',
                       'ARYAOS_CAPABILITIES="adsb not-a-real-pass"\n'):
            with self.subTest(config=config):
                self.assertEqual(self.cgi_response(config)["capabilities"], [])


class FakeSocket:
    def __init__(self, chunks):
        self.chunks = iter(chunks)
        self.sent = b""
        self.timeouts = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def sendall(self, payload):
        self.sent += payload

    def settimeout(self, timeout):
        self.timeouts.append(timeout)

    def recv(self, _size):
        result = next(self.chunks)
        if isinstance(result, Exception):
            raise result
        return result


class PowerInputTestCase(unittest.TestCase):
    def test_voltage_uses_existing_unprivileged_firmware_command(self):
        with mock.patch.object(PORTAL, "run", return_value=("EXT5V_V volt(24)=5.17V", 0, "")) as run:
            self.assertEqual(PORTAL._input_voltage_v(), 5.17)
            run.assert_called_once_with([PORTAL.VCGENCMD, "pmic_read_adc", "EXT5V_V"], timeout=1)

    def test_voltage_unavailable_on_error_or_missing_channel(self):
        for result in [("", -1, "denied"), ("VDD_CORE_V volt(7)=0.81V", 0, ""),
                       ("EXT5V_V volt(24)=5.17mV", 0, ""), ("EXT5V_V volt(24)=0V", 0, "")]:
            with self.subTest(result=result), mock.patch.object(PORTAL, "run", return_value=result):
                self.assertIsNone(PORTAL._input_voltage_v())

    def test_gather_system_includes_voltage_independently_of_throttle(self):
        with (mock.patch.object(PORTAL, "_input_voltage_v", return_value=5.17, create=True),
              mock.patch.object(PORTAL, "_parse_throttled", return_value=(None, "unreadable")),
              mock.patch.object(PORTAL, "_cpu_temp_c", return_value=42),
              mock.patch.object(PORTAL, "_read_loadavg", return_value={}),
              mock.patch.object(PORTAL, "_read_meminfo", return_value={})):
            system = PORTAL.gather_system()
        self.assertIsNone(system["throttle"])
        self.assertEqual(system.get("input_voltage_v"), 5.17)


class GpsdReadTestCase(unittest.TestCase):
    def test_stops_at_requested_report_count(self):
        fake = FakeSocket([b'{"class":"VERSION"}\n{"class":"TPV","mode":1}\n'])
        with mock.patch.object(PORTAL.socket, "create_connection", return_value=fake):
            stdout, code, error = PORTAL.read_gpsd(max_lines=2, timeout=1)

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            stdout.splitlines(),
            ['{"class":"VERSION"}', '{"class":"TPV","mode":1}'],
        )
        self.assertEqual(fake.sent, b'?WATCH={"enable":true,"json":true};\n')
        self.assertTrue(fake.timeouts)

    def test_returns_partial_reports_on_timeout(self):
        fake = FakeSocket([b'{"class":"VERSION"}\n', socket.timeout()])
        with mock.patch.object(PORTAL.socket, "create_connection", return_value=fake):
            stdout, code, error = PORTAL.read_gpsd(max_lines=40, timeout=1)

        self.assertEqual(stdout, '{"class":"VERSION"}')
        self.assertEqual(code, -1)
        self.assertEqual(error, "gpsd timed out (using partial capture)")

    def test_reports_connection_failure(self):
        with mock.patch.object(
            PORTAL.socket,
            "create_connection",
            side_effect=ConnectionRefusedError("gpsd unavailable"),
        ):
            stdout, code, error = PORTAL.read_gpsd(timeout=1)

        self.assertEqual(stdout, "")
        self.assertEqual(code, -1)
        self.assertEqual(error, "gpsd unavailable")

    def test_returns_as_soon_as_complete_snapshot_arrives(self):
        fake = FakeSocket(
            [
                b'{"class":"VERSION"}\n'
                b'{"class":"TPV","mode":3,"lat":1,"lon":2}\n'
                b'{"class":"SKY","uSat":8}\n'
            ]
        )
        with mock.patch.object(PORTAL.socket, "create_connection", return_value=fake):
            stdout, code, error = PORTAL.read_gpsd(
                max_lines=40,
                timeout=3,
                stop_when=PORTAL._gps_snapshot_ready,
            )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertIn('"class":"TPV"', stdout)
        self.assertIn('"class":"SKY"', stdout)

    def test_valid_fix_waits_past_initial_empty_sky(self):
        fake = FakeSocket(
            [
                b'{"class":"TPV","mode":3,"lat":1,"lon":2}\n'
                b'{"class":"SKY","uSat":0}\n',
                b'{"class":"SKY","uSat":8}\n',
            ]
        )
        with mock.patch.object(PORTAL.socket, "create_connection", return_value=fake):
            stdout, code, error = PORTAL.read_gpsd(
                max_lines=40,
                timeout=3,
                stop_when=PORTAL._gps_snapshot_ready,
            )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertIn('"uSat":8', stdout)

    def test_gather_gps_uses_compact_sky_counters(self):
        snapshot = (
            '{"class":"TPV","mode":3,"lat":1,"lon":2}\n'
            '{"class":"SKY","nSat":12,"uSat":8}\n'
        )
        with mock.patch.object(PORTAL, "read_gpsd", return_value=(snapshot, 0, "")):
            gps = PORTAL.gather_gps()

        self.assertEqual(gps["satellites_visible"], 12)
        self.assertEqual(gps["satellites_used"], 8)


class RadioInventoryTestCase(unittest.TestCase):
    def test_limesdr_mini_has_model_and_frequency_range(self):
        with tempfile.TemporaryDirectory() as root:
            device = Path(root) / "2-1"
            device.mkdir()
            values = {
                "idVendor": "0403\n",
                "idProduct": "601f\n",
                "manufacturer": "Lime Micro\n",
                "product": "LimeSDR Mini\n",
                "serial": "1DBB4189078E3F\n",
            }
            for name, value in values.items():
                (device / name).write_text(value, encoding="utf-8")

            radios = []
            with mock.patch.object(PORTAL, "SYS_USB", root):
                PORTAL._gather_usb_sdr(radios)

        self.assertEqual(len(radios), 1)
        self.assertEqual(radios[0]["kind"], "usb_sdr")
        self.assertEqual(radios[0]["label"], "LimeSDR Mini")
        self.assertEqual(
            radios[0]["frequency_range_mhz"], {"min": 10, "max": 3500}
        )

    def test_generic_ft601_is_not_misidentified_as_limesdr(self):
        with tempfile.TemporaryDirectory() as root:
            device = Path(root) / "2-1"
            device.mkdir()
            values = {
                "idVendor": "0403\n",
                "idProduct": "601f\n",
                "manufacturer": "FTDI\n",
                "product": "FT601 USB bridge\n",
            }
            for name, value in values.items():
                (device / name).write_text(value, encoding="utf-8")

            radios = []
            with mock.patch.object(PORTAL, "SYS_USB", root):
                PORTAL._gather_usb_sdr(radios)

        self.assertEqual(radios, [])


class TakGatewayTestCase(unittest.TestCase):
    @staticmethod
    def systemctl_run(states):
        def fake_run(argv, timeout=8):
            del timeout
            unit = Path(argv[2]).stem
            entry = states.get(unit, ("not-found", "inactive", "disabled", "success"))
            load, active, enabled = entry[0], entry[1], entry[2]
            result = entry[3] if len(entry) > 3 else "success"
            return (
                f"LoadState={load}\nActiveState={active}\n"
                f"UnitFileState={enabled}\nResult={result}",
                0,
                "",
            )

        return fake_run

    def test_uas_is_up_when_dronescout_instance_is_active(self):
        states = {
            "dronecot-dji": ("loaded", "inactive", "disabled", "success"),
            "dronecot-dronescout": ("loaded", "active", "enabled", "success"),
        }
        with mock.patch.object(PORTAL, "run", side_effect=self.systemctl_run(states)):
            item = PORTAL._gateway_item(
                "dronecot",
                "UAS / Remote ID→TAK",
                "UAS",
                ("dronecot-dji", "dronecot-wifi", "dronecot-ble", "dronecot-dronescout"),
            )

        self.assertEqual(item["state"], "up")
        self.assertEqual(item["active_state"], "active")
        self.assertEqual(item["unit_file_state"], "enabled")
        self.assertIn("dronecot-dronescout active=active", item["title"])

    def test_uas_is_degraded_when_one_enabled_instance_failed(self):
        states = {
            "dronecot-wifi": ("loaded", "failed", "enabled", "exit-code"),
            "dronecot-dronescout": ("loaded", "active", "enabled", "success"),
        }
        with mock.patch.object(PORTAL, "run", side_effect=self.systemctl_run(states)):
            item = PORTAL._gateway_item(
                "dronecot",
                "UAS / Remote ID→TAK",
                "UAS",
                ("dronecot-wifi", "dronecot-dronescout"),
            )

        self.assertEqual(item["state"], "degraded")
        self.assertEqual(item["active_state"], "degraded")

    def test_uat_only_aircraft_state_uses_the_978_decoder(self):
        states = {
            "adsbcot": ("loaded", "failed", "enabled", "exit-code"),
            "dump978-fa": ("loaded", "active", "enabled", "success"),
        }
        with mock.patch.object(PORTAL, "read_capabilities", return_value=["uat"]), mock.patch.object(
            PORTAL, "run", side_effect=self.systemctl_run(states)
        ):
            items = PORTAL.gather_tac_gateways()["items"]
        aircraft = next(item for item in items if item["id"] == "adsbcot")
        self.assertEqual(aircraft["state"], "up")
        self.assertEqual(aircraft["label_short"], "UAT")
        self.assertEqual([unit["id"] for unit in aircraft["units"]], ["dump978-fa"])

    def test_mixed_aircraft_reports_decoder_and_gateway_states_separately(self):
        states = {
            "adsbcot": ("loaded", "inactive", "disabled", "success"),
            "dump978-fa": ("loaded", "active", "enabled", "success"),
        }
        with mock.patch.object(PORTAL, "read_capabilities", return_value=["adsb", "uat"]), mock.patch.object(
            PORTAL, "run", side_effect=self.systemctl_run(states)
        ):
            items = PORTAL.gather_tac_gateways()["items"]
        aircraft = next(item for item in items if item["id"] == "adsbcot")
        self.assertEqual(aircraft["label_short"], "ADS-B / UAT")
        self.assertEqual(aircraft["state"], "degraded")
        self.assertEqual({u["id"]: u["state"] for u in aircraft["units"]},
                         {"adsbcot": "disabled", "dump978-fa": "up"})


class HardwareAbsentExecConditionTestCase(unittest.TestCase):
    """Bench HIL finding (PR #302): with `air` now including `dji`, a box
    without an AntSDR has dronecot-dji enabled + cleanly inactive via its
    ExecCondition guard (Result=exec-condition, the same thing
    aryaos-health reports as state="unavailable" -- "required hardware is
    not present", never a fault). The portal CGI used to report that as
    "down" (the same bucket as a real crash), making the aggregate UAS tile
    read DEGRADED on every air box without an AntSDR attached."""

    def test_exec_condition_skip_maps_to_unavailable_not_down(self):
        self.assertEqual(
            PORTAL._tac_gateway_state("loaded", "inactive", "enabled", "exec-condition"),
            "unavailable",
        )

    def test_real_failure_still_maps_to_down(self):
        """A genuinely crashed enabled unit (no ExecCondition result) must
        still read as a fault, not get swept into "unavailable" too."""
        self.assertEqual(
            PORTAL._tac_gateway_state("loaded", "inactive", "enabled", "success"),
            "down",
        )
        self.assertEqual(
            PORTAL._tac_gateway_state("loaded", "failed", "enabled", "exit-code"),
            "down",
        )

    def test_gateway_unit_passes_result_through(self):
        states = {"dronecot-dji": ("loaded", "inactive", "enabled", "exec-condition")}
        with mock.patch.object(
            PORTAL, "run", side_effect=TakGatewayTestCase.systemctl_run(states)
        ):
            unit = PORTAL._gateway_unit("dronecot-dji")

        self.assertEqual(unit["state"], "unavailable")

    def test_dji_unavailable_alongside_dronescout_up_is_active_not_degraded(self):
        """The exact HIL scenario: dronescout up, dji unavailable (no
        AntSDR), wifi/ble disabled (not in the current capability set). The
        aggregate "dronecot" item must read up (-> ACTIVE on the tile), not
        degraded."""
        states = {
            "dronecot-dji": ("loaded", "inactive", "enabled", "exec-condition"),
            "dronecot-dronescout": ("loaded", "active", "enabled", "success"),
            "dronecot-wifi": ("not-found", "inactive", "disabled", "success"),
            "dronecot-ble": ("not-found", "inactive", "disabled", "success"),
        }
        with mock.patch.object(
            PORTAL, "run", side_effect=TakGatewayTestCase.systemctl_run(states)
        ):
            item = PORTAL._gateway_item(
                "dronecot",
                "UAS / Remote ID→TAK",
                "UAS",
                ("dronecot-dji", "dronecot-wifi", "dronecot-ble", "dronecot-dronescout"),
            )

        self.assertEqual(item["state"], "up")

    def test_all_members_unavailable_reports_unavailable_not_absent(self):
        """When every member is hardware-absent (no AntSDR AND no
        DroneScout receiver at all), the aggregate must say "unavailable",
        distinct from "absent" (which means the unit isn't installed)."""
        states = {
            "dronecot-dji": ("loaded", "inactive", "enabled", "exec-condition"),
            "dronecot-dronescout": ("loaded", "inactive", "enabled", "exec-condition"),
        }
        with mock.patch.object(
            PORTAL, "run", side_effect=TakGatewayTestCase.systemctl_run(states)
        ):
            item = PORTAL._gateway_item(
                "dronecot", "UAS / Remote ID→TAK", "UAS",
                ("dronecot-dji", "dronecot-dronescout"),
            )

        self.assertEqual(item["state"], "unavailable")


class PortalMarkupTestCase(unittest.TestCase):
    def test_https_root_prefers_v2_dashboard(self):
        config = (
            Path(__file__).parents[1]
            / "shared_files/aryaos/95-aryaos-cockpit-https.conf"
        ).read_text(encoding="utf-8")

        self.assertIn(
            'index-file.names = ( "index-v2.html", "index.html" )', config
        )

    def test_sensor_strip_has_sdr_chip(self):
        root = Path(__file__).parents[1] / "shared_files/aryaos/html"
        html = (root / "index.html").read_text(encoding="utf-8")
        javascript = (root / "js/portal-landing.js").read_text(encoding="utf-8")

        self.assertIn('id="aos-tak-chip-sdr"', html)
        self.assertIn("function fillSdrChip(radios)", javascript)


if __name__ == "__main__":
    unittest.main(verbosity=2)
