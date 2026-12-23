"""Offline NetworkManager dispatcher fixture; no real services or host writes."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DISPATCHER = ROOT / 'shared_files/aryaos/99-aryaos-dispatcher'
STOCK_SERVICES = 'cotbridge gutcheck adsbcot dronecot-dji dronecot-dronescout dronecot-wifi dronecot-ble'
OLD_STOCK_SERVICES = ('cotbridge gpscot lincot gutcheck adsbcot aiscot aprscot '
                      'gdlcot dronecot-dji dronecot-dronescout dronecot-wifi dronecot-ble sikw00fcot')


class DispatcherRestartTest(unittest.TestCase):
    def test_inventory_migration_preserves_operator_order_and_omissions(self):
        postinst = (ROOT / 'packaging/aryaos-overlay/postinst').read_text()
        block = postinst.split('done\n      new_aos_services=', 1)[1].split('      configured_role=', 1)[0]
        block = 'new_aos_services=' + block
        defaults = ROOT / 'shared_files/aryaos/aryaos-config.txt'
        with tempfile.TemporaryDirectory() as temp:
            complete = Path(temp) / 'complete'
            block = block.replace('/var/lib/aryaos/gutcheck-migration/complete', str(complete))
            config = Path(temp) / 'config'
            for before, after in [(OLD_STOCK_SERVICES, STOCK_SERVICES),
                                  ('custom-a lincot custom-b adsbcot', 'custom-a lincot custom-b adsbcot'),
                                  ('', ''), (None, STOCK_SERVICES)]:
                with self.subTest(before=before):
                    complete.unlink(missing_ok=True)
                    config.write_text('OTHER=unchanged\n' +
                                      (f'AOS_SERVICES="{before}"\n' if before is not None else ''))
                    subprocess.run(['sh', '-ec', 'aryaos_config=$1; aryaos_defaults=$2;\n' + block,
                                    'fixture', str(config), str(defaults)], check=True)
                    if before == OLD_STOCK_SERVICES:
                        self.assertIn(f'AOS_SERVICES="{before}"', config.read_text())
                    complete.touch()
                    for _ in range(2):
                        subprocess.run(['sh', '-ec', 'aryaos_config=$1; aryaos_defaults=$2;\n' + block,
                                        'fixture', str(config), str(defaults)], check=True)
                        self.assertEqual([line for line in config.read_text().splitlines() if line],
                                         ['OTHER=unchanged', f'AOS_SERVICES="{after}"'])

    def test_failed_restart_does_not_skip_later_enabled_services(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = root / 'config'
            config.write_text('AOS_SERVICES="cotbridge lincot ignored adsbcot lincot"\n')
            dispatcher = root / 'dispatcher'
            dispatcher.write_text(DISPATCHER.read_text().replace(
                '/etc/aryaos/aryaos-config.txt', str(config)
            ).replace('/run/aryaos-dispatcher-services-restarted', str(root / 'stamp'))
                .replace('/usr/local/sbin/aryaos-multicast-links', str(root / 'not-present')))
            manager = root / 'systemctl'
            manager.write_text('#!/bin/sh\n'
                               'case "$1:$2" in\n'
                               '  is-enabled:cotbridge|is-enabled:lincot|is-enabled:adsbcot) echo enabled ;;\n'
                               '  is-enabled:*) echo disabled ;;\n'
                               '  restart:*) echo "$2" >> "$CALLS"; [ "$2" != cotbridge ] ;;\n'
                               '  *) exit 99 ;;\n'
                               'esac\n')
            manager.chmod(0o755)
            calls = root / 'calls'
            result = subprocess.run(['bash', str(dispatcher), 'fixture0', 'up'],
                                    env={'PATH': f'{root}{os.pathsep}{os.defpath}', 'CALLS': str(calls)},
                                    text=True, capture_output=True, check=True)
            self.assertEqual(calls.read_text().splitlines(), ['cotbridge', 'lincot', 'adsbcot'])
            self.assertIn('restart failed for cotbridge', result.stderr)
