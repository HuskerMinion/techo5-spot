#!/usr/bin/env python3
"""Offline checks of what release-spot.ps1 does for the Echo Spot on Linux 6.18 (-Rook618Rootfs, -Rook618Boot,
-Rook618Source). Nothing is built or published. With PowerShell installed (pwsh, or $PWSH) the script is parsed and
its first refusals are run too.

    python3 tools/test_release_spot.py
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, 'release-spot.ps1')
with open(SCRIPT, encoding='utf-8') as _f:
    RELEASE = _f.read()
PWSH = os.environ.get('PWSH') or shutil.which('pwsh')


class Text(unittest.TestCase):
    def test_the_params_and_names(self):
        # the names TECHO5's install-spot618.py and the Spot's updater look for
        for want in ('[string]$Rook618Rootfs', '[string]$Rook618Boot', '[string]$Rook618Source',
                     'techo5-boot-rook618-$Version.img', 'techo5-rootfs-rook618-$Version.tar.gz',
                     'linux-$kver-techo5-rook618-$Version-source.tar.xz', '"arm-rook618=$rootfs618"',
                     "'T5_BOARD=rook618'", "'T5_ROOTFS_KEY=arm-rook618'", '--board rook --system',
                     "'-asset', $boot618", 'i2s_to_spi_6ch_v183.bin'):
            self.assertIn(want, RELEASE)

    def test_all_three_or_none(self):
        self.assertIn('$rook618Set.Count -notin 0, 3', RELEASE)

    def test_the_files_are_in_the_manifest_and_the_release(self):
        self.assertIn('@rook618Mk', RELEASE[RELEASE.index('./cmd/mkmanifest'):])
        added = RELEASE.index('$names += $rook618Named')
        self.assertLess(added, RELEASE.index('$sums = $names'))
        self.assertLess(added, RELEASE.index('$assets = ($names'))

    def test_both_systems_must_carry_the_same_daemon(self):
        # one from the -Rootfs, one from the -Rook618Rootfs, compared by SHA-256 before anything is copied out
        self.assertIn('& $tar -xzf $Rootfs -C $tmp49 ./usr/local/bin/techo5 ./usr/local/bin/tailscaled', RELEASE)
        self.assertRegex(RELEASE, r'-xzf \$Rook618Rootfs -C \$tmp [^\n]* \./usr/local/bin/techo5 \./usr/local/bin/tailscaled\r?\n')
        check = RELEASE.index('if ($daemon618 -ne $daemon49) { throw ')
        self.assertLess(check, RELEASE.index('Copy-Item $Rook618Rootfs'))

    def test_the_618_system_carries_the_pinned_tailscale_and_the_same_one(self):
        block = RELEASE[RELEASE.index('Write-Host "== Linux 6.18 (rook618)"'):RELEASE.index('Copy-Item $Rook618Rootfs')]
        self.assertIn("Test-TailscalePin -Binary (JoinParts $tmp 'usr', 'local', 'bin', 'tailscaled')", block)
        self.assertIn('if ($tailscale618 -ne $tailscale49) { throw ', block)

    def test_no_variable_runs_into_a_colon_in_a_double_quoted_string(self):
        # "$Name: ..." is read as a drive-qualified variable and refuses to parse; it must be "${Name}: ..."
        bad = []
        for n, line in enumerate(RELEASE.splitlines(), 1):
            for q in re.findall(r'"[^"]*"', line):
                for m in re.finditer(r'\$([A-Za-z_][A-Za-z0-9_]*):', q):
                    if m.group(1).lower() not in ('env', 'script', 'global', 'local', 'private', 'using', 'variable', 'function'):
                        bad.append('%d: %s' % (n, q))
        self.assertEqual(bad, [])


@unittest.skipUnless(PWSH, 'no PowerShell')
class Run(unittest.TestCase):
    def ps(self, *args):
        return subprocess.run([PWSH, '-NoProfile', '-NonInteractive', *args], capture_output=True, text=True)

    def test_it_parses(self):
        r = self.ps('-Command', "$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile('%s',"
                    "[ref]$null,[ref]$e); $e | ForEach-Object { \"$_\" }; exit $e.Count" % SCRIPT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_one_file_without_the_others_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'x')
            open(f, 'w').close()
            for arg in ('-Rook618Rootfs', '-Rook618Boot', '-Rook618Source'):
                r = self.ps('-File', SCRIPT, '-Version', 'v0.0.1', '-DryRun', arg, f)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn('go together', r.stdout + r.stderr)

    def test_a_missing_file_is_refused(self):
        r = self.ps('-File', SCRIPT, '-Version', 'v0.0.1', '-DryRun', '-Rook618Rootfs', '/nonexistent/a',
                    '-Rook618Boot', '/nonexistent/b', '-Rook618Source', '/nonexistent/c')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('no file at', r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
