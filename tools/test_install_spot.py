"""Checks of the slot store command sequence in install-spot.py (run: python tools/test_install_spot.py)."""
import hashlib
import importlib.util
import os
import ssl
import sys
import unittest
from unittest import mock

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
spec = importlib.util.spec_from_file_location('install_spot', os.path.join(here, 'install-spot.py'))
spot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spot)
import techo5lib  # noqa: E402
import techo5lib as lib  # noqa: E402


class SlotStoreCommands(unittest.TestCase):
    def test_wifi_stack_is_stopped(self):
        for name in ('wpa_supplicant', 'udhcpc', 'dropbear', 'ntpd'):
            self.assertIn(name, spot.STOP_WIFI)
        self.assertIn('rmmod amzn_bcmdhd', spot.STOP_WIFI)
        self.assertTrue(spot.STOP_WIFI.endswith('true'))  # tolerant of "not running"
        self.assertIn(os.path.basename(spot.WIFI_MODULE).replace('-', '_')[:-3], spot.STOP_WIFI)

    def test_unmount_reports_both_ways(self):
        self.assertIn('umount /android', spot.UNMOUNT_ANDROID)
        self.assertIn('STILL-MOUNTED', spot.UNMOUNT_ANDROID)
        self.assertIn('echo UNMOUNTED', spot.UNMOUNT_ANDROID)

    def test_mkstore_syncs_before_ok(self):
        self.assertLess(spot.MKSTORE.index('mkstore'), spot.MKSTORE.index('sync'))
        self.assertLess(spot.MKSTORE.index('sync'), spot.MKSTORE.index('MKSTORE-OK'))

    def test_evidence_commands(self):
        # The restart evidence is techo5lib's, shared with the Show's installer.
        self.assertIn('console-ramoops*', techo5lib.EVIDENCE)
        self.assertIn('tail -100 /data/techo5-linux/rescue.log', techo5lib.EVIDENCE)
        self.assertIs(spot.collect_evidence, techo5lib.collect_evidence)

    def test_mdev_conf_is_in_boot_images(self):
        with open(os.path.join(here, 'linux', 'rootfs', 'etc', 'mdev.conf'), encoding='utf-8') as f:
            rules = {line.split()[0]: line.split()[1:] for line in f if line.strip() and not line.startswith('#')}
        for dev in ('null', 'zero', 'full', 'random', 'urandom', 'tty', 'ptmx'):
            self.assertEqual(rules.get(dev), ['0:0', '666'], dev)
        for builder in (os.path.join(here, 'install-spot.py'), os.path.join(here, 'linux', 'build-image.sh')):
            with open(builder, encoding='utf-8') as f:
                self.assertIn('mdev.conf', f.read(), builder)


class Followups(unittest.TestCase):
    def test_lineage_kernel(self):
        self.assertIsNone(spot.lineage_kernel_problem('4.9.337-lineage\n','vermagic=4.9.337 SMP'))
        self.assertIsNone(spot.lineage_kernel_problem('4.9.337', ''))  # module unreadable: not held against it
        self.assertIn('4.9.113', spot.lineage_kernel_problem('4.9.113', ''))
        self.assertIsNone(spot.lineage_kernel_problem('', ''))  # nothing read: the console checks later
        self.assertIsNone(spot.lineage_kernel_problem('error: closed', ''))
        self.assertIn('4.14.1', spot.lineage_kernel_problem('4.9.337', 'vermagic=4.14.1 SMP'))

    def test_first_boot_state(self):
        f = spot.first_boot_state
        self.assertEqual(f('slot=a- daemon=123-'), 'running')
        self.assertEqual(f('slot=- daemon=-'), 'rescue')
        self.assertEqual(f('slot=a- daemon=-'), 'bad')
        self.assertEqual(f('slot=b- daemon=9-'), 'bad')
        self.assertEqual(f(None), 'gone')
        self.assertEqual(f(''), 'gone')

    def test_first_boot_probably_up(self):
        up = spot.first_boot_probably_up
        self.assertTrue(up(True, None))                   # slot a seen, then the console went quiet
        self.assertFalse(up(True, 'slot=a- daemon=-'))    # still answering: the daemon never started
        self.assertFalse(up(True, 'slot=- daemon=-'))     # back in rescue
        self.assertFalse(up(False, None))                 # slot a never seen


class GiftInstall(unittest.TestCase):
    def run_main(self, *argv):
        old = sys.argv
        sys.argv = ['install-spot.py'] + list(argv)
        try:
            spot.main()
        except techo5lib.Fail as e:
            return str(e)
        finally:
            sys.argv = old

    def test_cannot_be_combined_with_name_wifi_or_key(self):
        for extra in (['--name', 'Kitchen'], ['--wifi', 'Net'], ['--wifi-passphrase-file', 'p.txt'],
                      ['--key-file', 'k.key']):
            err = self.run_main('--for-someone-else', *extra)
            self.assertIn('--for-someone-else', err or '', extra)
            self.assertIn(extra[0], err, extra)

    def test_gift_writes_only_the_marker(self):
        files = dict(spot.provision_files(True, None, None, None, None))
        self.assertEqual(sorted(files), ['../../techo5-linux/wpa_supplicant.conf', 'firstrun'])
        self.assertEqual(files['firstrun'], '')
        # a configuration with no network, so LineageOS's saved ones are not imported at the first boot
        self.assertNotIn('network={', files['../../techo5-linux/wpa_supplicant.conf'])
        self.assertIn('ctrl_interface', files['../../techo5-linux/wpa_supplicant.conf'])

    def test_gift_still_takes_an_ssh_key(self):
        self.assertEqual(spot.provision_files(True, None, None, 'ssh-ed25519 AAAA', None),
                         [('firstrun', ''), ('../../techo5-linux/wpa_supplicant.conf', spot.EMPTY_WIFI_CONF),
                          ('ssh/authorized_keys', 'ssh-ed25519 AAAA\n')])

    def test_usual_install_writes_name_and_key_and_no_marker(self):
        files = spot.provision_files(False, 'Kitchen', 'KEY', None, None)
        self.assertEqual(files, [('name', 'Kitchen'), ('psk', 'KEY')])

    def test_gift_clears_an_earlier_name_key_and_network(self):
        with open(os.path.join(here, 'install-spot.py'), encoding='utf-8') as f:
            src = f.read()
        self.assertIn("rm -f /data/misc/techo5/name /data/misc/techo5/psk /data/techo5-linux/wifi.conf", src)

    def test_gift_needs_no_wifi_from_twrp(self):
        # without --for-someone-else, TWRP says --wifi is needed; with it, the check is skipped
        with open(os.path.join(here, 'install-spot.py'), encoding='utf-8') as f:
            self.assertIn("if not a.wifi and not gift:", f.read())


class BootLogo(unittest.TestCase):
    def setUp(self):
        with open(spot.LOGO_FILE, 'rb') as f:
            self.logo = f.read()
        self.stock_slot = bytes(spot.LOGO_SLOT)  # stands in for Amazon's slot

    def expdb(self, slot):
        return bytes(spot.LOGO_OFFSET) + slot + bytes(100)

    def test_shipped_slot_is_known(self):
        self.assertEqual(len(self.logo), spot.LOGO_SLOT)
        self.assertEqual(spot.hashlib.sha256(self.logo).hexdigest(), spot.LOGO_SHA)

    def test_amazons_slot_is_replaced(self):
        old = spot.LOGO_STOCK_SHA
        spot.LOGO_STOCK_SHA = spot.hashlib.sha256(self.stock_slot).hexdigest()
        try:
            self.assertEqual(spot.logo_plan(self.expdb(self.stock_slot), self.logo)[0], 'write')
        finally:
            spot.LOGO_STOCK_SHA = old

    def test_already_there(self):
        self.assertEqual(spot.logo_plan(self.expdb(self.logo), self.logo)[0], 'there')

    def test_unknown_slot_keeps_amazons(self):
        self.assertEqual(spot.logo_plan(self.expdb(b'\1' * spot.LOGO_SLOT), self.logo)[0], 'keep')

    def test_wrong_logo_file_keeps_amazons(self):
        self.assertEqual(spot.logo_plan(self.expdb(self.stock_slot), self.logo[:-1] + b'\1')[0], 'keep')


class TrustedRoots(unittest.TestCase):
    """GitHub's certificate passes beside an expired copy of its root (techo5-dot#215)."""

    # SHA-256 of ISRG Root X1 and X2, from letsencrypt.org/certificates.
    ROOTS = {'96bcec06264976f37460779acf28c5a7cfe8a3c0aae11a8ffcee05c0bddf08c6',
             '69729b8e15a86efc177a57afb7171dfc64add28c2fca8cf1507e34453ccb1470'}

    def test_downloads_trust_the_good_roots_and_still_check(self):
        with mock.patch.object(lib.ssl, 'create_default_context', lambda: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            context = lib._trust()  # a computer with no certificates of its own
        self.assertEqual({hashlib.sha256(c).hexdigest() for c in context.get_ca_certs(binary_form=True)}, self.ROOTS)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)

    def test_a_download_uses_them(self):
        with mock.patch.object(lib.urllib.request, 'urlopen') as urlopen:
            lib._open('https://example.com/x')
        self.assertEqual(urlopen.call_args.kwargs['context'].verify_mode, ssl.CERT_REQUIRED)
        self.assertGreaterEqual(len(urlopen.call_args.kwargs['context'].get_ca_certs()), 2)


if __name__ == '__main__':
    unittest.main()
