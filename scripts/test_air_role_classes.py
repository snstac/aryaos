"""Public CLI and receive-only discovery regression cases."""
import itertools
import importlib.util
import unittest
from unittest import mock

from scripts.test_role import _role_list, _role_caps
from scripts import test_capability_scan_io as serial_tests

scanner = serial_tests.scanner


def heartbeat(component=236, kind=34, autopilot=8, sequence=0):
    # Synthetic MAVLink 2 heartbeat with an invented source-system value.
    from pymavlink.dialects.v20 import all as mavlink
    writer = mavlink.MAVLink(None, srcSystem=42, srcComponent=component)
    writer.seq = sequence
    return mavlink.MAVLink_heartbeat_message(kind, autopilot, 0, 0, 4, 3).pack(writer)


class AirRoleClasses(unittest.TestCase):
    def test_all_air_capability_subsets_ignore_stale_role(self):
        keys = ('rid', 'uat', 'ble-rid', 'adsb', 'dji', 'wifi-rid')
        for mask in itertools.product((False, True), repeat=len(keys)):
            caps = ' '.join(k for k, present in zip(keys, mask) if present)
            manned = mask[1] or mask[3]
            unmanned = mask[0] or mask[2] or mask[4] or mask[5]
            expected = { (True, True): 'air', (True, False): 'air-manned',
                         (False, True): 'air-unmanned', (False, False): 'relay'}[manned, unmanned]
            with self.subTest(caps=caps):
                payload = _role_list(f'ARYAOS_ROLE="maritime"\nARYAOS_CAPABILITIES="{caps}"\n')
                self.assertEqual(payload['current'], expected)
                self.assertEqual(payload['capabilities'], caps)

    def test_canonical_presets_and_aliases(self):
        payload = _role_list('ARYAOS_CAPABILITIES="ds101"\n')
        self.assertEqual(payload['current'], 'air-unmanned')
        for canonical, alias in [('air-manned', 'manned'), ('air-unmanned', 'unmanned')]:
            self.assertIn(canonical, payload['roles'])
            self.assertEqual(_role_caps(canonical), _role_caps(alias))
        self.assertEqual(payload['roles']['air-manned']['capabilities'], _role_caps('air-manned'))

    def test_air_class_and_exact_preset_are_independent_of_saved_order(self):
        for preset, operating_class in (("multi", "air"), ("cuas", "air-unmanned"),
                                        ("air-manned", "air-manned"), ("maritime", "maritime")):
            caps = _role_caps(preset).split()
            for order in {tuple(caps), tuple(reversed(caps))}:
                saved = " ".join(order)
                with self.subTest(caps=saved):
                    payload = _role_list(f'ARYAOS_ROLE="relay"\nARYAOS_CAPABILITIES="{saved}"\n')
                    self.assertEqual(payload['current'], operating_class)
                    self.assertEqual(payload.get('current_preset'), preset)
                    self.assertEqual(payload['capabilities'], saved)

    def test_custom_sets_can_have_a_class_without_a_preset(self):
        for caps, operating_class in (("rid ais sik", "air-unmanned"), ("uat", "air-manned"),
                                      ("uat adsb", "air-manned"), ("adsb rid", "air"),
                                      ("uat wifi-rid", "air"), ("sik", "")):
            with self.subTest(caps=caps):
                payload = _role_list(f'ARYAOS_ROLE="multi"\nARYAOS_CAPABILITIES="{caps}"\n')
                self.assertEqual(payload['current'], operating_class)
                self.assertEqual(payload.get('current_preset'), '')

    def test_legacy_role_fallback_uses_only_recognized_presets(self):
        payload = _role_list('ARYAOS_ROLE="cuas"\n')
        self.assertEqual(payload['current'], 'air-unmanned')
        self.assertEqual(payload.get('current_preset'), 'cuas')
        self.assertEqual(payload['capabilities'], _role_caps('cuas'))
        payload = _role_list('ARYAOS_ROLE=unrecognized\n')
        self.assertEqual(payload['current'], '')
        self.assertEqual(payload.get('current_preset'), '')

    def test_uat_alone_has_no_1090_units(self):
        payload = _role_list('ARYAOS_CAPABILITIES="uat"\n')
        self.assertEqual(payload['caps']['uat']['units'], ['dump978-fa'])


@unittest.skipUnless(importlib.util.find_spec('pymavlink'), 'requires device dependency pymavlink')
class DroneScoutPresence(unittest.TestCase):
    def _result(self, data, native=True):
        scan = serial_tests.ProtocolDetectionTestCase()._scan
        with mock.patch.object(scanner, '_read_serial', return_value={'status': 'data', 'bytes': data}):
            return scan(native=native)['capabilities']['rid']

    def test_native_odid_heartbeat_without_tracks_is_present(self):
        self.assertTrue(self._result(heartbeat() + b'\r\n')['available'])

    def test_firmware_expansion_inside_native_heartbeat_is_reversed(self):
        data = heartbeat(sequence=10).replace(b'\n', b'\r\n')
        self.assertTrue(self._result(data)['available'])
        self.assertFalse(self._result(data, native=False)['available'])

    def test_other_heartbeats_do_not_identify_a_receiver(self):
        for data in (heartbeat(component=1), heartbeat(kind=2), heartbeat(autopilot=3)):
            with self.subTest(data=data):
                self.assertFalse(self._result(data)['available'])

    def test_bad_crc_stays_ambiguous(self):
        data = heartbeat()
        self.assertFalse(self._result(data[:-1] + bytes([data[-1] ^ 1]))['available'])

    def test_generic_bridge_does_not_qualify_on_heartbeat(self):
        self.assertFalse(self._result(heartbeat(), native=False)['available'])
