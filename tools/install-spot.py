#!/usr/bin/env python3
"""Install TECHO5 on an Echo Spot (rook) running LineageOS 18.1, or straight from TWRP, in one command.

    python3 tools/backup-spot.py --serial <serial> --include-system      (from TWRP, first)
    python3 tools/install-spot.py
    python3 tools/install-spot.py --serial <serial> --name Kitchen --build-only
    python3 tools/install-spot.py --serial <serial> --name Kitchen --force
    python3 tools/install-spot.py --serial <serial> --for-someone-else
    python3 tools/install-spot.py --lineage-zip lineage-18.1-...-rook.zip --wifi MyNetwork

From TWRP (--lineage-zip), a unit fresh from its unlock never has to start LineageOS: the installer backs
the unit up (backup-spot.py), formats userdata, installs the LineageOS zip from TWRP only for the drivers
on its system partition and the boot image it builds from, and goes on from there. The Spot has no Wi-Fi
page of its own, so --wifi is needed from TWRP.

--for-someone-else is for a Spot you are giving away. It asks for no Wi-Fi network, name or key, writes none,
and marks the Spot to start its own setup when it is next powered on; the new owner's Home Assistant can then
add it with nothing typed. It cannot be used with --name, --wifi, --wifi-passphrase-file or --key-file.

Run with nothing, it finds the unit (asking which, when there are several), asks for a name, and asks
once before anything is erased. Every question has a switch, for running it from a script.

Windows, Linux and macOS alike; needs Python 3, adb and fastboot. Nothing is compiled: the release's root
filesystem, Bluetooth kernel and rescue bundle are downloaded and checked, and this unit's boot image is
built from them and its own LineageOS boot image. Each step is checked before the next:

  1. checks    adb sees the unit as rook with root; its partition backups are on this computer
  2. release   the root filesystem, the Bluetooth kernel and the rescue bundle, checked against the
               release's signed manifest; this unit's LineageOS boot image kept in backups/<serial>/;
               the boot image built
  3. provision name, Home Assistant key and an SSH key (--ssh-key) onto userdata, and the root
               filesystem, each checked by md5
  4. flash     the boot image, from the bootloader's fastboot
  5. store     over the USB serial console: this unit's own vendor tree (Wi-Fi and Bluetooth drivers,
               firmware) is kept, LineageOS's system partition becomes the slot store (THIS ERASES
               LINEAGEOS), the root filesystem goes into slot a, and the bootloader picture becomes
               TECHO5's (only over Amazon's own picture, and only if the partition still matches its
               backup; --amazon-logo keeps Amazon's)
  6. watch     the first boot from slot a to a running daemon; the slot is marked good

The Home Assistant key is kept in backups/<serial>/home-assistant.key (api.psk on a unit installed
before that name) and reused, so Home Assistant keeps the device. Undo: fastboot flash boot backups/<serial>/boot-lineage-18.1.img and restore system from TWRP
or the backups; the bootloader picture: backups/<serial>/expdb.img back to expdb (--amazon-logo skips it).
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from techo5lib import (CONSOLE_TECHO5, Adb, Fail, Console, Fastboot, Release, alpine, ask_name, ask_wifi, check_gift, wifi_conf,  # noqa: E402
                       check_serial_access, collect_evidence, confirm, console_hint, default_dir, fail,
                       head_is_android, md5, need, new_api_key, note, pick_unit, repo_root, run_main, step,
                       tar_extract_all, valid_api_key, wait_for, write_private)

REPO = 'HuskerMinion/techo5-spot'
WIFI_MODULE = 'vendor/lib/modules/amzn-bcmdhd.ko'
# The bootloader picture's slot in the kaeru copy of LK (expdb), found on the first unit
# (docs/hardware.md, "Boot logo"): 480x480, 12096 bytes at this offset.
LOGO_OFFSET = 431416
LOGO_SLOT = 12096
# TECHO5's picture for that slot, as both of our Spots have booted with it since 2026-09-16 (made with
# tools/linux/patch-lk-logo.py --bundle 431416 --size 480x480 --in-place --colors 24 from
# logo/spot-boot-480.png), and the slot as Amazon's kaeru holds it. Only Amazon's slot is ever replaced.
LOGO_FILE = os.path.join(repo_root(), 'logo', 'spot-boot-slot.bin')
LOGO_SHA = '378a948623a32e3af864ad45f78856bfb05b0a0fd44d92165c857e38d7a5a0c9'
LOGO_STOCK_SHA = '0c3e9b43292f1d85fbc0f5b480e5613401c045f48df91671b096301a77afa588'


def logo_plan(expdb, logo):
    """What the logo step does with this unit's saved expdb: ('write', why), ('there', why) or
    ('keep', why), the bytes of TECHO5's slot checked first."""
    if len(logo) != LOGO_SLOT or hashlib.sha256(logo).hexdigest() != LOGO_SHA:
        return 'keep', "kept Amazon's boot logo: %s is not the one this installer knows" % LOGO_FILE
    slot = hashlib.sha256(expdb[LOGO_OFFSET:LOGO_OFFSET + LOGO_SLOT]).hexdigest()
    if slot == LOGO_SHA:
        return 'there', 'the TECHO5 boot logo is already there'
    if slot != LOGO_STOCK_SHA:
        return 'keep', "kept Amazon's boot logo: this unit's bootloader (kaeru, in expdb) does not hold the picture it was made for"
    return 'write', 'the TECHO5 boot logo goes into expdb'

# What the first rescue boot (mode android) started for Wi-Fi, from tools/linux/init and techo5-lib.sh
# (t5_wifi_up, t5_dropbear, the clock): stopped before the system partition is unmounted and erased, so
# nothing is still using the vendor tree or writing to the disk when mkstore runs. Each is tolerant of
# "not running". The module is the one WIFI_MODULE names, as the kernel spells it (- becomes _).
# Theory, not proven (techo5-spot#11, techo5#313): the Spot restarting here has to do with that stack.
STOP_WIFI = ('killall wpa_supplicant udhcpc dropbear ntpd 2>/dev/null; sleep 1; '
             'killall -9 wpa_supplicant udhcpc dropbear ntpd 2>/dev/null; '
             'ip link set wlan0 down 2>/dev/null; '
             'grep -q "^amzn_bcmdhd " /proc/modules && rmmod amzn_bcmdhd 2>/dev/null; true')
UNMOUNT_ANDROID = ('killall techo5 fbprobe 2>/dev/null; sleep 2; sync; umount /android 2>/dev/null; '
                   'mountpoint -q /android && echo STILL-MOUNTED || echo UNMOUNTED')
MKSTORE = ('slotctl mkstore /dev/mmcblk0p11 --i-know-this-erases-it >/tmp/mkstore.log 2>&1 && sync && echo MKSTORE-OK; '
           'tail -3 /tmp/mkstore.log')


def build_boot_image(rescue, lineage_boot, alpine_tgz, kernel, out):
    """This unit's boot image: its LineageOS boot image's header (and kernel, without --kernel), and the
    rescue initramfs on Alpine's base, from the release's rescue bundle."""
    j = os.path.join
    mk = [sys.executable, j(rescue, 'host', 'mkimage.py'), '--kernel-image', lineage_boot, '--rootfs', alpine_tgz,
          '--init', j(repo_root(), 'tools', 'linux', 'init'),
          '--copy', j(repo_root(), 'tools', 'linux', 'rootfs', 'etc', 'mdev.conf') + '=/etc/mdev.conf',
          '--add', j(rescue, 'busybox.static') + '=/bin/busybox.static']
    if kernel:
        mk += ['--kernel', kernel]
    for t in ('fbprobe', 'audioprobe', 'rebootto'):
        mk += ['--add', j(rescue, 'bin', t) + '=/usr/local/bin/' + t]
    mk += ['--script', j(rescue, 'scripts', 'slotctl') + '=/usr/local/sbin/slotctl',
           '--script', j(rescue, 'scripts', 'techo5-lib.sh') + '=/lib/techo5-lib.sh']
    for apk in sorted(os.listdir(j(rescue, 'apks'))):
        if apk.endswith('.apk'):
            mk += ['--apk', j(rescue, 'apks', apk)]
    mk += ['--compress', 'xz', '--cmdline-append', 'techo5=linux', '-o', out]
    if subprocess.run(mk).returncode != 0:
        fail('building the boot image failed')


def default_key_file(backup):
    """backups/<serial>/home-assistant.key, as on the Dot; a unit installed while it was api.psk keeps
    that file, so a later run reuses the key Home Assistant already has."""
    new = os.path.join(backup, 'home-assistant.key')
    old = os.path.join(backup, 'api.psk')
    return old if os.path.exists(old) and not os.path.exists(new) else new


def lineage_board(zip_path):
    """The board a LineageOS zip is built for, from its metadata's pre-device line."""
    try:
        with zipfile.ZipFile(zip_path) as z:
            meta = z.read('META-INF/com/android/metadata').decode('utf-8', 'replace')
    except (OSError, KeyError, zipfile.BadZipFile) as e:
        fail('%s is not a LineageOS zip: %s' % (zip_path, e))
    m = re.search(r'^pre-device=(\S+)', meta, re.M)
    if not m:
        fail('%s names no device in its metadata' % zip_path)
    return m.group(1)


def spot_wifi_conf(lines):
    """A wpa_supplicant configuration from wifi_conf's two lines (the name and WPA's key, both as hex):
    the same form the boot script writes from Android's saved networks."""
    kv = dict(line.split('=', 1) for line in lines.strip().split('\n'))
    return 'ctrl_interface=/run/wpa\nupdate_config=0\nnetwork={\n\tssid=%s\n\tscan_ssid=1\n\tpsk=%s\n}\n' % (kv['ssid'], kv['psk'])


GOOD_LINEAGE = ('the LineageOS 18.1 build the getting started guide links (kernel 4.9.337); other builds carry '
                'a Wi-Fi driver this kernel cannot load')


def lineage_kernel_problem(uname, vermagic):
    """Why this LineageOS build cannot be used, or None when it can. uname is `uname -r` over adb and
    vermagic what the Wi-Fi module names (empty when it could not be read, which is not held against it)."""
    uname = (uname or '').strip()
    # Only a kernel version that is read and is another one refuses: adb answering oddly once is not a
    # reason to stop an install the rescue console checks again later.
    if re.match(r'\d+\.\d+\.\d+', uname) and not uname.startswith('4.9.337'):
        return 'LineageOS here runs kernel %s, not 4.9.337: use %s' % (uname.split()[0], GOOD_LINEAGE)
    if vermagic and 'vermagic=4.9.337' not in vermagic:
        return ('the Wi-Fi driver in LineageOS here is built for %s, not 4.9.337: use %s'
                % (vermagic.strip().split('=', 1)[-1], GOOD_LINEAGE))
    return None


def first_boot_state(out):
    """What one console read says of the first boot: 'running' (slot a, daemon up), 'rescue' (the console
    answers but no slot is running), 'bad' (a slot other than a, or a slot without its daemon), or 'gone'
    (no answer, which a unit that now runs a full slot gives too)."""
    if out is None:
        return 'gone'
    m = re.search(r'slot=(\S*)- daemon=(\d*)', out)
    if not m:
        return 'gone'
    slot, daemon = m.groups()
    if not slot:
        return 'rescue'
    if slot == 'a' and daemon:
        return 'running'
    return 'bad'


def first_boot_probably_up(saw_slot, last):
    """Whether a first boot whose wait ran out is probably up all the same: slot a was seen, and then the
    console went quiet, as it can once TECHO5 runs (techo5#313). A console still answering at the end
    (slot a without its daemon, or the rescue environment) is a real failure."""
    return saw_slot and first_boot_state(last) == 'gone'


def install_lineage(adb, zip_path):
    """Format userdata and install the LineageOS zip from TWRP, without ever starting LineageOS: its
    system partition is where this unit's drivers come from, and its boot partition the boot image this
    one is built from. Fire OS's userdata is encrypted, so it is formatted first, and TWRP is restarted
    for /data to be usable again."""
    out = adb.sh('twrp format data')
    if 'Done' not in out:
        fail('formatting userdata in TWRP failed:\n%s' % out)
    adb.reboot('recovery')
    wait_for('TWRP after formatting userdata', 180,
             lambda: adb.state() == 'recovery' and ' /data ' in adb.sh('mount'), 3)
    note('userdata formatted')
    adb.push(zip_path, '/data/lineage.zip')
    with open(zip_path, 'rb') as f:
        want = hashlib.sha256(f.read()).hexdigest()
    if adb.sh('sha256sum /data/lineage.zip').split(' ')[0] != want:
        fail('the LineageOS zip changed on its way to the unit')
    out = adb.sh('twrp install /data/lineage.zip')
    adb.sh('rm -f /data/lineage.zip')
    if 'succeeded' not in out:
        fail('installing LineageOS from TWRP failed:\n%s' % out)
    note('LineageOS installed from TWRP (not started)')
    # The system partition is mmcblk0p11 on the Spot. Its Wi-Fi driver has to be built for the kernel this
    # one is rebuilt from, which is what the rescue console checks once it is up.
    out = adb.sh('mkdir -p /tmp/t5sys && mount -o ro /dev/block/mmcblk0p11 /tmp/t5sys && '
                 'grep -a -o "vermagic=[^ ]*" /tmp/t5sys/system/%s | head -1; umount /tmp/t5sys' % WIFI_MODULE)
    if 'vermagic=4.9.337' not in out:
        fail("the LineageOS system this zip installed has a Wi-Fi driver for %s, not the 4.9.337 kernel: use "
             "the LineageOS 18.1 build the getting started guide links" % (out.strip() or 'no kernel it names'))
    note('Wi-Fi driver built for kernel %s' % out.strip().split('=', 1)[1])


EMPTY_WIFI_CONF = 'ctrl_interface=/run/wpa\nupdate_config=0\n'


def provision_files(gift, name, psk, pub, wifi):
    """What goes into the state directory (layout.StateDir, /data/misc/techo5), as (path, text). A gift
    install leaves an empty "firstrun" instead of a name and key, so the Spot starts its own setup."""
    if gift:
        # No network in the configuration: LineageOS's saved ones are not imported at the first boot.
        files = [('firstrun', ''), ('../../techo5-linux/wpa_supplicant.conf', EMPTY_WIFI_CONF)]
    else:
        files = [('name', name), ('psk', psk)]
    if pub:
        files.append(('ssh/authorized_keys', pub + '\n'))
    if wifi and not gift:
        files.append(('../../techo5-linux/wpa_supplicant.conf', wifi))
    return files


GIFT_DONE = ("This Spot will start its own setup when it is next powered on.\n"
             "Its owner's Home Assistant can add it with nothing typed.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--serial', help="the unit's adb serial (adb devices); found, or asked for, when missing")
    ap.add_argument('--name', help='the name Home Assistant shows, e.g. Kitchen; asked for when missing')
    ap.add_argument('--release', default='latest', help='a release tag, or latest')
    ap.add_argument('--key-file', help='where the Home Assistant key is kept (default backups/<serial>/home-assistant.key)')
    ap.add_argument('--ssh-key', help='an SSH public key the unit accepts from the start')
    ap.add_argument('--no-bluetooth', action='store_true', help="keep LineageOS's kernel, which has no Bluetooth")
    ap.add_argument('--kernel', help='a kernel you built (tools/linux/build-kernel.sh) instead of the release\'s')
    ap.add_argument('--rootfs', help='a root filesystem you built instead of the release\'s')
    ap.add_argument('--amazon-logo', action='store_true',
                    help="keep the bootloader's Amazon picture; by default it becomes TECHO5's")
    ap.add_argument('--logo', action='store_true', help=argparse.SUPPRESS)  # the default now; kept for old command lines
    ap.add_argument('--lineage-zip', help='install from TWRP: the LineageOS 18.1 zip for rook, installed only for its drivers')
    ap.add_argument('--wifi', help="a Wi-Fi network to join (its passphrase is asked for); needed from TWRP, since the Spot has no Wi-Fi page")
    ap.add_argument('--wifi-passphrase-file', help='a file holding the --wifi passphrase, for running from a script')
    ap.add_argument('--for-someone-else', action='store_true',
                    help='a gift install: no Wi-Fi, name or key is asked for or written; the Spot starts its own setup when next powered on')
    ap.add_argument('--build-only', action='store_true', help='build the boot image and stop; write nothing to the unit')
    ap.add_argument('--force', action='store_true', help='do not ask before erasing LineageOS')
    ap.add_argument('--backups', default=default_dir('TECHO5_BACKUPS', 'backups'))
    ap.add_argument('--work', default=default_dir('TECHO5_WORK', 'build'))
    ap.add_argument('--adb', default='adb')
    ap.add_argument('--fastboot', default='fastboot')
    a = ap.parse_args()
    check_gift(a, **{'--name': a.name, '--wifi': a.wifi, '--wifi-passphrase-file': a.wifi_passphrase_file,
                     '--key-file': a.key_file, '--ssh-key': a.ssh_key})
    gift = a.for_someone_else

    if not (a.build_only and a.serial):
        need(a.adb, 'install the Android platform tools (adb and fastboot)')
    twrp = bool(a.lineage_zip)
    if twrp:
        if not os.path.exists(a.lineage_zip):
            fail('no file at %s' % a.lineage_zip)
        if a.build_only:
            fail('--build-only builds from a LineageOS unit\'s boot image; from TWRP, run without it')
        if not a.wifi and not gift:
            fail('from TWRP the Spot needs --wifi: it has no Wi-Fi page of its own, and no LineageOS network to carry over')
    a.serial = pick_unit(a.serial, a.adb, ('recovery',) if twrp else ('device',), 'Echo Spot', consoles=(CONSOLE_TECHO5,))
    if a.name is not None:
        a.name = ask_name(a.name, '')
    backup = os.path.join(a.backups, a.serial)
    key_file = a.key_file or default_key_file(backup)
    boot_out = os.path.join(backup, 'techo5-spot-linux-boot.img')
    los_boot = os.path.join(backup, 'boot-lineage-18.1.img')
    adb = Adb(a.serial, a.adb)
    fastboot = Fastboot(a.serial, a.fastboot)
    console = Console(a.serial, CONSOLE_TECHO5)

    # ------------------------------------------------------------------------------------ 1. checks
    step('checks')
    missing = [b for b in ('expdb.img', 'lk.img', 'recovery.img', 'system.img') if not os.path.exists(os.path.join(backup, b))]
    if missing and twrp:
        # Before anything is written: the same backup backup-spot.py takes, which is what makes a bad flash
        # a short recovery.
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backup-spot.py'),
                            '--serial', a.serial, '--include-system', '--backups', a.backups, '--adb', a.adb])
        if r.returncode != 0:
            fail('backing the unit up failed; nothing was written')
        missing = [b for b in missing if not os.path.exists(os.path.join(backup, b))]
    if missing:
        fail('%s is missing: back the unit up first (tools/backup-spot.py --serial %s --include-system, from TWRP)'
             % (os.path.join(backup, missing[0]), a.serial))
    note('backups present in %s' % backup)
    pub = None
    if a.ssh_key:
        with open(os.path.expanduser(a.ssh_key)) as f:
            pub = f.read().strip()
    for f in (a.kernel, a.rootfs):
        if f and not os.path.exists(f):
            fail('no file at %s' % f)
    if not a.build_only:
        need(a.adb, 'install the Android platform tools (adb and fastboot)')
        need(a.fastboot, 'install the Android platform tools (adb and fastboot)')
        state = adb.state()
        if twrp and state != 'recovery':
            fail("adb does not see %s in TWRP (state '%s'): --lineage-zip installs from TWRP; on LineageOS leave it out"
                 % (a.serial, state))
        if not twrp and state != 'device':
            fail("adb does not see %s running LineageOS (state '%s'), or install from TWRP with --lineage-zip%s"
                 % (a.serial, state, console_hint((CONSOLE_TECHO5,))))
        dev = adb.sh('getprop ro.product.device')
        if dev != 'rook':
            fail("%s reports '%s', not rook" % (a.serial, dev))
        if twrp:
            zdev = lineage_board(a.lineage_zip)
            if zdev != 'rook':
                fail('%s is a LineageOS build for %s, not rook' % (a.lineage_zip, zdev))
            note('rook in TWRP; LineageOS zip for rook')
        else:
            adb.root()
            if not adb.sh('id').startswith('uid=0'):
                fail('adb is not root: turn on Rooted debugging in Developer options')
            saved = adb.sh('grep -c PreSharedKey /data/misc/apexdata/com.android.wifi/WifiConfigStore.xml 2>/dev/null')
            if saved in ('', '0') and not a.wifi and not gift:
                fail('LineageOS has no saved Wi-Fi network with a password: join one first, or give one with --wifi')
            # Checked before anything is written: the TWRP path checks the same after its install.
            vm = adb.sh('grep -a -o "vermagic=[^ ]*" /vendor/%s /system/vendor/%s 2>/dev/null | head -1'
                        % (WIFI_MODULE[len('vendor/'):], WIFI_MODULE[len('vendor/'):])).split(':')[-1]
            bad = lineage_kernel_problem(adb.sh('uname -r'), vm)
            if bad:
                fail(bad)
            note('rook, adb root, %s' % ('a saved Wi-Fi network' if saved not in ('', '0') else '--wifi for the network'))
        check_serial_access()
    if gift:
        note('gift install: no name, Wi-Fi network or Home Assistant key is asked for or written')
    else:
        a.name = ask_name(a.name, 'Echo Spot')
        note("name in Home Assistant: '%s'" % a.name)
    as_name = "as '%s'" % a.name if a.name else 'as a gift'
    wifi = None
    if a.wifi:
        if a.wifi_passphrase_file:
            # UTF-8, whatever this computer's code page, with a BOM (Notepad's) dropped. Only the line's
            # end goes: a passphrase may begin or end with spaces.
            with open(a.wifi_passphrase_file, encoding='utf-8-sig') as f:
                wifi = spot_wifi_conf(wifi_conf(a.wifi, f.read().rstrip('\r\n')))
        else:
            wifi = spot_wifi_conf(ask_wifi(a.wifi))
        note("Wi-Fi: '%s' (only its key goes to the unit)" % a.wifi)
    # ------------------------------------------------------------------------------------ 2. release
    step("the release, and this unit's boot image")
    os.makedirs(a.work, exist_ok=True)
    rel = Release(REPO, a.release, a.work)
    version = rel.version
    rootfs = os.path.abspath(a.rootfs) if a.rootfs else rel.rootfs('arm-spot')
    kernel = None if a.no_bluetooth else (os.path.abspath(a.kernel) if a.kernel else rel.asset('techo5-spot-kernel-bt.Image.gz-dtb'))
    rescue = os.path.join(rel.dir, 'rescue')
    tar_extract_all(rel.asset('techo5-spot-rescue.tar'), rescue)
    note('TECHO5 Spot %s: root filesystem, %s and rescue bundle checked against the signed manifest'
         % (version, 'Bluetooth kernel' if kernel else "LineageOS's kernel (no Bluetooth)"))
    # From TWRP, LineageOS goes on only now, after the release is downloaded and checked: a network or
    # GitHub failure then stops with the unit as it was.
    if twrp:
        # From TWRP the first thing written is userdata, so the one question comes before it.
        confirm(a.force, [
            "About to install TECHO5 Spot on %s %s, from TWRP." % (a.serial, as_name),
            "This formats userdata (Fire OS's data), installs LineageOS for its drivers without starting it,",
            "flashes TECHO5's boot image, then erases the system partition (mmcblk0p11) to make the slot store.",
        ])
        step('LineageOS, for its drivers')
        install_lineage(adb, a.lineage_zip)
    if not os.path.exists(los_boot):
        if a.build_only:
            fail('no %s yet; run once without --build-only' % los_boot)
        if not adb.pull('/dev/block/mmcblk0p9', los_boot + '.partial'):
            fail('reading the LineageOS boot partition failed')
        if md5(los_boot + '.partial') != adb.sh('md5sum /dev/block/mmcblk0p9').split(' ')[0]:
            fail('LineageOS boot image md5 mismatch')
        if not head_is_android(los_boot + '.partial'):
            fail('the boot partition holds no Android boot image (not LineageOS?)')
        os.replace(los_boot + '.partial', los_boot)
    note('LineageOS boot image: %s' % los_boot)
    build_boot_image(rescue, los_boot, alpine(a.work), kernel, boot_out)
    note('boot image %d bytes' % os.path.getsize(boot_out))
    logo_chunk = os.path.join(backup, 'expdb-logo-chunk.bin')
    amazon_chunk = os.path.join(backup, 'expdb-amazon-chunk.bin')
    logo_do = False
    if a.amazon_logo:
        note("boot logo: Amazon's kept (--amazon-logo)")
    elif not os.path.exists(os.path.join(backup, 'expdb.img')):
        note("boot logo: kept Amazon's: expdb is not among the partitions saved")
    else:
        with open(os.path.join(backup, 'expdb.img'), 'rb') as f:
            saved_expdb = f.read()
        with open(LOGO_FILE, 'rb') as f:
            logo = f.read()
        what, why = logo_plan(saved_expdb, logo)
        note('boot logo: ' + why)
        if what == 'write':
            logo_do = True
            with open(logo_chunk, 'wb') as f:
                f.write(logo)
            with open(amazon_chunk, 'wb') as f:
                f.write(saved_expdb[LOGO_OFFSET:LOGO_OFFSET + LOGO_SLOT])
    if a.build_only:
        print('\nBuild only: boot image %s and root filesystem %s; nothing written to the unit.' % (boot_out, rootfs))
        return

    # ------------------------------------------------------------------------------------ 3. provision
    step('provision')
    psk = None
    if gift:
        pass
    elif os.path.exists(key_file):
        with open(key_file) as f:
            psk = f.read().strip()
        if not valid_api_key(psk):
            fail('the key in %s is not 32 bytes of base64' % key_file)
        note('Home Assistant key: the existing one in %s' % key_file)
    else:
        psk = new_api_key()
        write_private(key_file, psk)
        note('Home Assistant key: new, in %s' % key_file)
    adb.sh('mkdir -p /data/misc/techo5/models /data/misc/techo5/ssh /data/techo5-linux; chmod 700 /data/misc/techo5 /data/misc/techo5/ssh')
    tmp = os.path.join(a.work, 'provision-' + a.serial)
    os.makedirs(tmp, mode=0o700, exist_ok=True)  # the key and the Wi-Fi key pass through it
    try:
        if gift:
            # Nothing of the giver's stays: no name or key from an earlier install, no saved network.
            adb.sh('rm -f /data/misc/techo5/name /data/misc/techo5/psk /data/techo5-linux/wifi.conf')
        files = provision_files(gift, a.name, psk, pub, wifi)
        for remote, text in files:
            local = os.path.join(tmp, remote.replace('/', '_'))
            with open(local, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
            adb.push(local, '/data/misc/techo5/' + remote)
            os.remove(local)
    finally:
        # Whatever a failed push left behind goes too (the Home Assistant key among it), and a cleanup that
        # cannot finish never replaces the error that stopped the provisioning.
        shutil.rmtree(tmp, ignore_errors=True)
    adb.sh('chmod 600 /data/misc/techo5/name /data/misc/techo5/psk /data/misc/techo5/ssh/authorized_keys '
           '/data/techo5-linux/wpa_supplicant.conf 2>/dev/null')
    note('pushing the root filesystem and checking it (about a minute or two)')
    tar_name = 'techo5-spot-rootfs-%s.tar.gz' % version
    uploads = [(rootfs, '/data/techo5-linux/' + tar_name)]
    if logo_do:
        uploads.append((logo_chunk, '/data/techo5-linux/expdb-logo-chunk.bin'))
        uploads.append((amazon_chunk, '/data/techo5-linux/expdb-amazon-chunk.bin'))
    for local, remote in uploads:
        adb.push(local, remote)
        if adb.sh('md5sum ' + remote).split(' ')[0] != md5(local):
            fail('md5 mismatch after pushing ' + local)
        note(remote + ' ok')

    # ------------------------------------------------------------------------------------ 4. flash
    # Asked here, once, rather than halfway through the store: the flash is where the unit stops being
    # a LineageOS unit, so this is the last moment a "no" leaves it as it was.
    confirm(a.force or twrp, [
        "About to install TECHO5 Spot %s on %s %s." % (version, a.serial, as_name),
        "This flashes TECHO5's boot image, then erases LineageOS's system partition (mmcblk0p11) to",
        'make the slot store. The way back: fastboot flash boot %s, and restore system from TWRP.' % los_boot,
    ])
    step('flash the boot image')
    adb.reboot('bootloader')
    wait_for('fastboot', 90, fastboot.present, 3)
    code, out = fastboot.run('flash', 'boot', boot_out)
    if code != 0:
        fail('fastboot flash boot failed: ' + out)
    fastboot.run('reboot')
    note('rebooting into the rescue initramfs (no slot store yet)')
    nudged = [False]

    def rescue_up():
        if 'RESCUE-UP' in (console.run('test -e /run/techo5/slot || echo RESCUE-UP', 4) or ''):
            return True
        # After `adb reboot bootloader`, kaeru can stop in fastboot once more; `continue` goes on.
        if not nudged[0] and fastboot.present():
            time.sleep(20)
            if fastboot.present():
                fastboot.run('continue')
                nudged[0] = True
        return False
    wait_for('the rescue console on USB', 300, rescue_up, hint=console.waiting_hint)
    if '4.9.337' not in (console.run('uname -r') or ''):
        fail('the unit came up on an unexpected kernel')
    note('rescue console on %s' % console.port)

    # ------------------------------------------------------------------------------------ 5. store
    step('slot store')
    # A store already on the unit means this is not a fresh install, and mkstore would reformat it.
    # That is the one step here with nothing behind it: the vendor tree in the store is this unit's
    # own, LineageOS is gone by now, and vendor.tar was deleted once it reached slot a - so erasing
    # the store leaves the unit with no way to bring its Wi-Fi up and nothing to rebuild it from.
    # Asked of the unit rather than assumed from how far this run has got, and not something --force
    # can wave through: --force is there to skip a prompt, not to erase a store somebody is using.
    if 'HAVE-STORE' in (console.run('test -e /store/.techo5-store && echo HAVE-STORE', 10) or ''):
        fail('this unit already has a slot store, so it is already installed or part-installed.\n'
             '   Erasing it would take this unit\'s vendor tree with it, and LineageOS is no longer\n'
             '   there to rebuild it from. What the unit has:\n%s\n'
             '   To update it, use Home Assistant or deploy-rootfs.sh --install.\n'
             '   To start over from LineageOS, flash the backup at %s first.'
             % (console.run('STORE=/store slotctl status', 30) or '   (slotctl status did not answer)',
                los_boot))
    tar = '/data/techo5-linux/' + tar_name

    # Past this point the system partition is erased, so a step that stops leaves the unit in its rescue
    # environment, to be finished by hand. A unit that restarts mid-step (techo5-spot#11) takes its
    # console with it; that is said as such, rather than after the whole wait as "None".
    def store_failed(what, o, erased=True):
        extra = ''
        if console.gone:
            # Read before the evidence is collected: a run that reaches the unit again clears it.
            what = 'the Spot restarted, or its USB went away, while %s (%s).' % (what, console.gone)
            # The kernel's last console lines (pstore) and the rescue log show why; kept with the backups.
            extra = collect_evidence(console, backup, 'slot-store-restart.txt')
        else:
            what = '%s failed:\n%s' % (what, '   (no answer from the unit)' if o is None else o)
        if not erased:
            # Before mkstore the system partition is whole: LineageOS is still there to go back to.
            fail('%s\n   Nothing was erased yet: run the installer again, or put LineageOS back with\n'
                 '   fastboot flash boot %s%s' % (what, los_boot, '\n   ' + extra if extra else ''))
        fail('%s\n   The unit is in its rescue environment (RESCUE on its screen) and is not lost: finish the\n'
             '   install by hand on its USB console, as "If the install stops at the slot store" in README.md\n'
             '   says (https://github.com/HuskerMinion/techo5-spot#if-the-install-stops-at-the-slot-store).%s'
             % (what, '\n   ' + extra if extra else ''))

    # The vendor tree is this unit's own, from LineageOS: releases don't carry it. Kept on userdata
    # before the system partition is erased, then in the store.
    note("saving LineageOS's vendor tree (up to a minute, nothing printed meanwhile)")
    o = console.run('touch /tmp/stay; tar -cf /data/techo5-linux/vendor.tar -C /android/system vendor && '
                    'tar -tf /data/techo5-linux/vendor.tar %s >/dev/null && echo VENDOR-SAVED' % WIFI_MODULE, 180)
    if 'VENDOR-SAVED' not in (o or ''):
        if console.gone:
            fail("the Spot restarted, or its USB went away, while saving LineageOS's vendor tree (%s).\n"
                 '   Nothing was erased yet: LineageOS comes back with fastboot flash boot %s.' % (console.gone, los_boot))
        fail("saving LineageOS's vendor tree failed (nothing was erased):\n%s" % o)
    o = console.run(STOP_WIFI, 30)
    if console.gone:
        store_failed('stopping Wi-Fi', o, erased=False)
    o = console.run(UNMOUNT_ANDROID, 60)
    if 'UNMOUNTED' not in (o or ''):
        if console.gone:
            store_failed('stopping Wi-Fi and unmounting the system partition', o, erased=False)
        fail('the system partition could not be unmounted, so the slot store was not made (nothing was erased):\n%s\n'
             '   The unit is in its rescue environment (RESCUE on its screen). "fuser -vm /android" on its USB\n'
             '   console shows what holds it; run the installer again after that.' % ('   (no answer from the unit)' if o is None else o))
    note('making the slot store: formatting the system partition (up to a few minutes, nothing printed meanwhile)')
    o = console.run(MKSTORE, 300)
    if 'MKSTORE-OK' not in (o or ''):
        store_failed('making the slot store', o)
    note('unpacking the vendor tree, then the release into slot a (a few minutes, nothing printed meanwhile)')
    o = console.run('tar -xf /data/techo5-linux/vendor.tar -C /store && sync && [ -e /store/%s ] && echo VENDOR-OK' % WIFI_MODULE, 180)
    if 'VENDOR-OK' not in (o or ''):
        store_failed('putting the vendor tree into the store (it is kept in /data/techo5-linux/vendor.tar)', o)
    o = console.run('STORE=/store slotctl install %s >/tmp/install.log 2>&1 && echo INSTALL-OK; tail -2 /tmp/install.log; '
                    '[ -e /store/slots/a/%s ] || { mkdir -p /store/slots/a/vendor && cp -a /store/vendor/. /store/slots/a/vendor/; }; '
                    '[ -e /store/slots/a/%s ] && rm -f /data/techo5-linux/vendor.tar && echo SLOT-VENDOR-OK; sync; STORE=/store slotctl status'
                    % (tar, WIFI_MODULE, WIFI_MODULE), 900)
    if 'INSTALL-OK' not in (o or ''):
        store_failed('installing the release into slot a', o)
    if 'SLOT-VENDOR-OK' not in o:
        store_failed('copying the vendor tree into slot a', o)
    for line in o.split('\n'):
        if line.startswith('slot a'):
            note(line)
    if logo_do:
        with open(os.path.join(backup, 'expdb.img'), 'rb') as f:
            old = f.read()
        want_old = hashlib.md5(old).hexdigest()
        with open(logo_chunk, 'rb') as f:
            want_new = hashlib.md5(old[:LOGO_OFFSET] + f.read() + old[LOGO_OFFSET + LOGO_SLOT:]).hexdigest()
        def put(chunk):
            return 'dd if=%s of=/dev/mmcblk0p7 bs=4096 seek=%d oflag=seek_bytes conv=notrunc,fsync' % (chunk, LOGO_OFFSET)
        flash_md5 = 'sync; echo 3 > /proc/sys/vm/drop_caches; md5sum /dev/mmcblk0p7 | cut -d" " -f1'
        cmd = '; '.join([
            'cd /data/techo5-linux',
            '[ "$(md5sum /dev/mmcblk0p7 | cut -d" " -f1)" = %s ] || { echo EXPDB-CHANGED; exit; }' % want_old,
            '[ "$(md5sum expdb-logo-chunk.bin | cut -d" " -f1)" = %s ] || { echo CHUNK-BAD; exit; }' % md5(logo_chunk),
            '[ "$(md5sum expdb-amazon-chunk.bin | cut -d" " -f1)" = %s ] || { echo CHUNK-BAD; exit; }' % md5(amazon_chunk),
            put('expdb-logo-chunk.bin') + ' || echo DD-FAILED',
            'now=$(%s)' % flash_md5,
            '[ "$now" = %s ] && { echo LOGO-OK; rm -f expdb-logo-chunk.bin expdb-amazon-chunk.bin; exit; }' % want_new,
            '[ "$now" = %s ] && { echo LOGO-UNCHANGED; exit; }' % want_old,
            put('expdb-amazon-chunk.bin'),
            '[ "$(%s)" = %s ] && echo LOGO-RESTORED || echo LOGO-STUCK' % (flash_md5, want_old)])
        o = console.run(cmd, 90) or ''
        if 'LOGO-OK' in o:
            note('boot logo: the TECHO5 boot logo written into expdb and read back from the flash')
        elif 'CHUNK-BAD' in o:
            note("boot logo: kept Amazon's: the pictures changed on their way to the unit, so expdb was left alone")
        elif 'EXPDB-CHANGED' in o:
            note("boot logo: kept Amazon's: expdb differs from its backup, so it was left alone")
        elif 'LOGO-UNCHANGED' in o or 'LOGO-RESTORED' in o:
            note("boot logo: kept Amazon's: writing the logo did not read back right, so Amazon's picture was put back")
        else:
            fail('writing the bootloader picture failed, and putting Amazon\'s back did not read back right either.\n'
                 '   Do not restart the unit. From this console, write the saved copy of expdb back\n'
                 '   (%s, pushed to the unit, then dd of=/dev/mmcblk0p7), or from fastboot:\n'
                 '     fastboot flash expdb %s\n%s' % (os.path.join(backup, 'expdb.img'), os.path.join(backup, 'expdb.img'), o))
    console.run('sync; (sleep 2; /bin/busybox.static reboot -f) >/dev/null 2>&1 &', 3)

    # ------------------------------------------------------------------------------------ 6. watch
    step('first boot')
    seen = [None]
    saw_slot = [False]

    def first_boot_up():
        seen[0] = console.run('echo slot=$(cat /run/techo5/slot 2>/dev/null)- daemon=$(pidof techo5)-', 4)
        if 'slot=a-' in (seen[0] or ''):
            saw_slot[0] = True
        return first_boot_state(seen[0]) == 'running'
    try:
        wait_for('slot a with the daemon running', 300, first_boot_up, hint=console.waiting_hint)
    except Fail:
        # The console can go away once slot a runs (techo5#313), so no answer after slot a was seen is
        # not a failure. Never seeing slot a, or a last answer from the rescue environment, is.
        # Only a console gone quiet counts: one still answering 'bad' (slot a without its daemon) or
        # 'rescue' at the end is a real failure.
        if not first_boot_probably_up(saw_slot[0], seen[0]):
            raise
        print('\nThe unit booted slot a, then stopped answering on its USB console.\n'
              "The install is probably done: check Home Assistant for the new ESPHome device, or the unit's setup page.")
        if not gift:
            print('When Home Assistant asks for the encryption key, paste:\n\n    %s\n\n(kept in %s)' % (psk, key_file))
        else:
            print(GIFT_DONE)
        return
    note('slot a booted, daemon running; giving it a minute')
    time.sleep(60)
    o = console.run('pidof techo5 >/dev/null && slotctl commit; slotctl status | head -5; ip -4 addr show wlan0 | grep -c inet; ls /sys/class/bluetooth 2>/dev/null', 15) or ''
    for line in o.split('\n'):
        note(line)
    if 'committed' not in o and 'already good' not in o:
        fail('the slot was not marked good: check the daemon log (/data/techo5-linux/techo5.log)')

    if gift:
        print('\nDone. TECHO5 Spot %s is on slot a.' % version)
        print(GIFT_DONE)
    else:
        print("\nDone. '%s' runs TECHO5 Spot %s from slot a." % (a.name, version))
        print('Home Assistant finds it as an ESPHome device. When it asks for the encryption key, paste:\n\n    %s\n\n(kept in %s)' % (psk, key_file))
    print("Later versions arrive through Home Assistant's update card.")


if __name__ == '__main__':
    run_main(main)
