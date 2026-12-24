<#
.SYNOPSIS
  Publish a TECHO5 Spot release: the signed manifest an Echo Spot's updater reads, the Spot daemon, the
  root filesystem it installs into its spare slot, and what the installer builds a boot image from.

.DESCRIPTION
  The Spot's daemon follows this repository's releases (TECHO5 echod internal/update/releases_spot.go),
  apart from the Show's and the Dot's, so a Spot release never becomes another device's latest.

  The root filesystem is built first with TECHO5's deploy-rootfs.sh on main (BUILD_TAGS=spot and this
  repository's tools/linux/rootfs overlay, with no vendor tree; see docs/building.md), ideally
  installed on a unit and seen to commit. This script publishes that tarball as it is, and the daemon
  inside it, so the two cannot differ:
    echod-arm-spot                        the daemon, taken out of the root filesystem
    techo5-spot-rootfs.tar.gz             the whole root filesystem for a slot
    manifest.json, manifest.json.sig      versions, URLs, sizes and sha256 of all of these
                                          (TECHO5 cmd/mkmanifest), signed with the release key
    techo5-spot-kernel-bt.Image.gz-dtb    the LineageOS rook kernel rebuilt with Bluetooth (GPL-2.0)
    techo5-spot-rescue.tar                the rescue initramfs's packages, busybox, tools and image scripts
    SHA256SUMS                            the same checksums, unsigned, for checking by hand

  With -Rook618Rootfs, -Rook618Boot and -Rook618Source (all three or none) it also publishes the Spot on
  TECHO5's Linux 6.18 kernel, which TECHO5's tools/install-spot618.py installs:
    techo5-boot-rook618-<version>.img     the 6.18 boot image, named in the signed manifest
    techo5-rootfs-rook618-<version>.tar.gz    its root filesystem, under the manifest key arm-rook618
    linux-<kver>-techo5-rook618-<version>-source.tar.xz    the kernel's source, for the GPL

  No boot image is published: each unit's is built by tools/install-spot.py from its own LineageOS boot image.
  Nothing unit-specific is in any of them: no keys, Wi-Fi or Home Assistant identity, and no LineageOS
  vendor tree (drivers, firmware): each Spot keeps its own, and a tarball carrying one is refused.

.EXAMPLE
  ./tools/release-spot.ps1 -Version v0.3.0 -Rootfs build/rootfs.tar.gz -Notes "..." -DryRun
.EXAMPLE
  ./tools/release-spot.ps1 -Version v0.3.0 -Rootfs build/rootfs.tar.gz -Notes "..." -DryRun `
      -Rook618Rootfs build/rook618-rootfs.tar.gz -Rook618Boot out-rook/boot-rook.img `
      -Rook618Source out-rook/linux-6.18.56-techo5-mt8163-source.tar.xz
#>
param(
    [Parameter(Mandatory)][ValidatePattern('^v\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?$')][string]$Version,
    [string]$Notes,
    [string]$Rootfs,
    # A TECHO5 checkout on main: $env:TECHO5, else ../techo5 beside this repository.
    [string]$Techo5 = $(if ($env:TECHO5) { $env:TECHO5 } else { Join-Path (Join-Path (Join-Path $PSScriptRoot '..') '..') 'techo5' }),
    # The release signing key (ed25519 seed, base64); only the maintainer has it: $env:TECHO5_SIGN_KEY.
    [string]$SignKey = $env:TECHO5_SIGN_KEY,
    # The Bluetooth kernel (tools/linux/build-kernel.sh).
    [string]$Kernel = $(Join-Path (Join-Path (Join-Path $PSScriptRoot '..') 'inputs') 'Image.gz-dtb-rook-bt'),
    # The build inputs (docs/building.md): $env:TECHO5_INPUTS, else inputs/ in this repository.
    [string]$Inputs = $(if ($env:TECHO5_INPUTS) { $env:TECHO5_INPUTS } else { Join-Path (Join-Path $PSScriptRoot '..') 'inputs' }),
    [string]$Go = 'go',
    [switch]$Prerelease,
    # Attaching the kernel and rescue bundle to a release published before them: no longer possible,
    # kept so anyone who reaches for it is told why rather than left guessing.
    [switch]$AddTo,
    # The sources of the programs the root filesystem carries built from others' sources (FFmpeg,
    # Shairport Sync, nqptp, librespot; NOTICE), from TECHO5's tools/linux/third-party-sources.sh: their
    # licenses want the source beside the binaries. Published as techo5-third-party-sources.tar.gz.
    [string]$ThirdPartySources = '',
    # The Spot on TECHO5's Linux 6.18 kernel, optional and all three together. -Rook618Boot is TECHO5's
    # tools/linux/mt8163/kernel/build.sh's boot-rook.img (BOARD=rook, the release init); -Rook618Source is the
    # same build's linux-<kver>-techo5-mt8163-source.tar.xz; -Rook618Rootfs is tools/linux/rook618/build-rootfs.sh's
    # tarball, made with KERNEL_IMAGE=<-Rook618Boot> and --version <-Version>. A release without them leaves the
    # Spots on 6.18 where they are.
    [string]$Rook618Rootfs = '',
    [string]$Rook618Boot = '',
    [string]$Rook618Source = '',
    # Sign everything into bin/release/<version>, publish nothing.
    [switch]$DryRun,
    # Ship the root filesystem although the Tailscale check (TECHO5's tools/check-tailscale-pin.py) says
    # stop: the pinned version is two or more stable series behind Tailscale's latest, a Tailscale
    # security bulletin is newer than the pinned release while a newer release is out, the check could
    # not reach GitHub or tailscale.com, or the image's tailscaled is not a build of the pinned version.
    # Each reason is printed as overridden. (A bulletin newer than a pin that is Tailscale's latest
    # release only warns. When GitHub refuses for asking too often, set GH_TOKEN instead.)
    [switch]$AllowStaleTailscale
)
$ErrorActionPreference = 'Stop'
# The 6.18 Spot ships whole or not at all: its root filesystem carries the boot image, and a kernel is published
# only with its source (the GPL).
$rook618Set = @(@($Rook618Rootfs, $Rook618Boot, $Rook618Source) | Where-Object { $_ })
if ($rook618Set.Count -notin 0, 3) {
    throw "Rook618Rootfs, Rook618Boot and Rook618Source go together: the root filesystem carries the boot image's kernel, and the kernel is published only with its source (the GPL)"
}
foreach ($f in $rook618Set) { if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { throw "no file at '$f'" } }
if (-not $DryRun -and (-not $ThirdPartySources -or -not (Test-Path $ThirdPartySources))) {
    throw "no -ThirdPartySources archive: build it with TECHO5's tools/linux/third-party-sources.sh"
}
# -AddTo used to upload the kernel and the rescue bundle to a release that went out before they
# existed. It cannot work now: install-spot.py takes those two files only when the release's signed
# manifest names them, and the manifest of a published release was signed without them. Re-signing one
# would mean replacing a file people have already downloaded and verified, which this script will not
# do. Publish a new version instead.
if ($AddTo) {
    throw "-AddTo is gone: the kernel and the rescue bundle are named in the signed manifest now, and a release already published was signed without them. Publish a new version."
}
# The tag says which device a release is for; the version says which build it is. They are not the same
# string and must not be swapped: the tag names the release, while $Version is what the daemon is
# stamped with and the only thing that belongs in the manifest. A manifest naming the tag differs
# forever from what a Spot reports as running, and Home Assistant offers an update whenever the two
# differ - which is how spot-v0.4.9 and spot-v0.4.10 shipped with a card nobody could clear.
$tag = "spot-$Version"
$Script:SpotKernelAsset = 'techo5-spot-kernel-bt.Image.gz-dtb'
$Script:SpotRescueAsset = 'techo5-spot-rescue.tar'
function Sha256File([string]$path) { (Get-FileHash -Algorithm SHA256 $path).Hash.ToLower() }
function JoinParts([string]$base, [string[]]$parts) { $p = $base; foreach ($x in $parts) { $p = Join-Path $p $x }; $p }
# tar: on Windows its own (bsdtar); a GNU tar from Git earlier on the PATH reads C:\... as a remote host.
function Get-Tar {
    if (-not $IsLinux -and -not $IsMacOS -and $env:SystemRoot) {
        $own = Join-Path (Join-Path $env:SystemRoot 'System32') 'tar.exe'
        if (Test-Path $own) { return $own }
    }
    'tar'
}
$repo = 'HuskerMinion/techo5-spot'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$out = JoinParts $root 'bin', 'release', $Version
New-Item -ItemType Directory -Force $out | Out-Null
$tar = Get-Tar
if (-not (Test-Path $Kernel)) { throw "no Bluetooth kernel at ${Kernel}: build it (tools/linux/build-kernel.sh) or pass -Kernel" }
if (-not (Test-Path (JoinParts $Techo5 'tools', 'linux', 'slotctl'))) { throw "no TECHO5 checkout at ${Techo5}: set TECHO5 or pass -Techo5" }

# Built before the manifest, because the manifest names them: install-spot.py unpacks the rescue
# bundle and runs scripts out of it on the maintainer's own machine, and flashes the kernel to a unit,
# so both have to be measured into the file the release key signs.
Write-Host "== Bluetooth kernel and rescue bundle"
Copy-Item -Force $Kernel (Join-Path $out $Script:SpotKernelAsset)
$stage = Join-Path $out 'rescue-stage'
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
foreach ($d in 'apks', 'bin', 'scripts', 'host') { New-Item -ItemType Directory -Force (Join-Path $stage $d) | Out-Null }
# The packages TECHO5's rescue initramfs lists, from the same places tools/linux/build-image.sh takes them.
foreach ($line in Get-Content (JoinParts $Techo5 'tools', 'linux', 'packages.txt')) {
    $a = ($line -replace '#.*', '').Trim()
    if (-not $a -or $a -like 'busybox-static-*') { continue }
    $dir = if ($a -match '^(wpa_supplicant-2\.9|libssl1\.1|libcrypto1\.1|libnl3-3\.5)') { 'apks312' } else { 'apks' }
    Copy-Item (JoinParts $Inputs $dir, $a) (Join-Path $stage 'apks')
}
# mkfs.ext4 (slotctl mkstore) needs libgcc_s through libeconf, which TECHO5's package list does not carry.
Copy-Item (Get-ChildItem (JoinParts $Inputs 'apks', 'libgcc-*.apk') | Select-Object -First 1).FullName (Join-Path $stage 'apks')
Copy-Item (Join-Path $Inputs 'busybox.static') $stage
$env:GOOS = 'linux'; $env:GOARCH = 'arm'; $env:GOARM = '7'; $env:CGO_ENABLED = '0'
try {
    foreach ($c in 'fbprobe', 'audioprobe', 'rebootto') {
        # audioprobe lives in the daemon's module, beside the ALSA code it shares.
        $module = if (Test-Path (JoinParts $Techo5 'echod', 'cmd', $c)) { Join-Path $Techo5 'echod' } else { $Techo5 }
        Push-Location $module
        & $Go build -trimpath -ldflags '-s -w' -o (JoinParts $stage 'bin', $c) "./cmd/$c"
        $ok = $LASTEXITCODE -eq 0
        Pop-Location
        if (-not $ok) { throw "building $c failed" }
    }
} finally { Remove-Item Env:GOOS, Env:GOARCH, Env:GOARM, Env:CGO_ENABLED -ErrorAction SilentlyContinue }
Copy-Item (JoinParts $Techo5 'tools', 'linux', 'slotctl'), (JoinParts $Techo5 'tools', 'linux', 'techo5-lib.sh') (Join-Path $stage 'scripts')
Copy-Item (JoinParts $Techo5 'tools', 'linux', 'mkimage.py'), (JoinParts $Techo5 'tools', 'linux', 'patch-lk-logo.py') (Join-Path $stage 'host')
# Shell scripts reach the unit with LF endings whatever the checkout did.
foreach ($s in Get-ChildItem (Join-Path $stage 'scripts')) {
    [IO.File]::WriteAllText($s.FullName, ([IO.File]::ReadAllText($s.FullName) -replace "`r`n", "`n"))
}
Push-Location $stage
& $tar -cf (Join-Path $out $Script:SpotRescueAsset) apks bin scripts host busybox.static
$ok = $LASTEXITCODE -eq 0
Pop-Location
if (-not $ok) { throw 'packing the rescue bundle failed' }
Remove-Item -Recurse -Force $stage

if (-not $Notes) { throw '-Notes is needed for a new release' }
if (-not $Rootfs -or -not (Test-Path $Rootfs)) { throw "no root filesystem at '$Rootfs'" }
if (-not $SignKey -or -not (Test-Path $SignKey)) { throw "no release signing key: set TECHO5_SIGN_KEY or pass -SignKey" }
$branch = (git -C $Techo5 branch --show-current).Trim()
if ($branch -notin 'main', 'spot/daemon') { throw "$Techo5 is on '$branch', not main" }

Write-Host "== root filesystem"
$tarball = Join-Path $out 'techo5-spot-rootfs.tar.gz'
if ((Resolve-Path $Rootfs).Path -ne (Resolve-Path -ErrorAction SilentlyContinue $tarball).Path) {
    Copy-Item $Rootfs $tarball -Force
}
# The release it was built as, and the daemon in it: both must be this version.
$release = (& $tar -xzOf $tarball ./etc/techo5-release) -join ''
if ($release -notmatch "rootfs $([regex]::Escape($Version)) .*daemon echod version $([regex]::Escape($Version)) ") {
    throw "the root filesystem says '$release', not $Version"
}
Write-Host $release
# LineageOS's vendor tree is Amazon's and Broadcom's, not ours to publish: each Spot mounts its own.
if (& $tar -tzf $tarball | Where-Object { $_ -match '^(\./)?vendor/.' } | Select-Object -First 1) { throw "$tarball carries a vendor tree; build it without VENDOR_TGZ" }
# Tailscale, which TECHO5's deploy-rootfs.sh puts in every image, with its license (docs/tailscale.md there).
$names = @(& $tar -tzf $tarball) -replace '^\./', ''
if ($names -notcontains 'usr/local/bin/tailscaled' -or $names -notcontains 'usr/share/licenses/tailscale/LICENSE') {
    throw "$tarball has no Tailscale, or not its license: build bin/tailscaled-arm64 with TECHO5's tools/linux/build-tailscaled.sh"
}
# A Spot gets a newer tailscaled only with a release, so a release does not ship one that has fallen
# behind, as TECHO5's release.ps1 checks the Shows' (its tools/check-tailscale-pin.py): the version its
# tools/linux/build-tailscaled.sh pins against Tailscale's latest release and its security bulletins,
# and with -Binary, that the image's tailscaled is a build of the pinned version. -AllowStaleTailscale
# ships anyway.
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
function Test-TailscalePin([string[]]$Binary = @()) {
    $a = @((JoinParts $Techo5 'tools', 'check-tailscale-pin.py'))
    if (-not (Test-Path $a[0])) { throw "no tools/check-tailscale-pin.py in ${Techo5}: bring that TECHO5 checkout up to date with main" }
    if ($AllowStaleTailscale) { $a += '--allow-stale' }
    if ($Binary) { $a += '--stamp-only' }
    foreach ($f in $Binary) { $a += @('--binary', $f) }
    & $py -I @a | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) { throw "the Tailscale in this release is behind, or could not be checked (TECHO5's check-tailscale-pin.py): bump TECHO5's tools/linux/build-tailscaled.sh and rebuild, or pass -AllowStaleTailscale" }
}
Test-TailscalePin
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("techo5-bin-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    & $tar -xzf $tarball -C $tmp ./usr/local/bin/tailscaled 2>$null
    if ($LASTEXITCODE -ne 0) { & $tar -xzf $tarball -C $tmp usr/local/bin/tailscaled }
    if ($LASTEXITCODE -ne 0) { throw "${tarball}: usr/local/bin/tailscaled could not be read" }
    Test-TailscalePin -Binary (JoinParts $tmp 'usr', 'local', 'bin', 'tailscaled')
} finally { Remove-Item -Recurse -Force $tmp }
# The GPU helper over the Mesa with the kbase backend (TECHO5's build-mesa.sh --kbase: the Spot's Mali-T720
# is behind Arm's kbase driver), with Mesa's licenses, as TECHO5's release.ps1 checks the Shows'. The
# kbase backend's own message is in that libgallium and not in plain Mesa's.
$gpu = $names -contains 'usr/local/bin/techo5-gpu'
$lib = $names | Where-Object { $_ -match '^usr/lib/libgallium-.*\.so$' } | Select-Object -First 1
if ($gpu -ne [bool]$lib) { throw "$tarball carries the GPU helper or Mesa without the other" }
if (-not $gpu) { throw "$tarball has no GPU helper: build TECHO5's bin/techo5-gpu-arm and its Mesa (tools/linux/build-mesa.sh --kbase) before deploy-rootfs.sh" }
if ($names -notcontains 'usr/share/licenses/mesa/MIT') { throw "$tarball carries Mesa without its licenses (usr/share/licenses/mesa)" }
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("techo5-mesa-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    & $tar -xzf $tarball -C $tmp "./$lib" 2>$null
    if ($LASTEXITCODE -ne 0) { & $tar -xzf $tarball -C $tmp $lib }
    $hasKbase = [bool](Select-String -Path (Join-Path $tmp $lib) -SimpleMatch 'kbase: the driver speaks UK' -Quiet)
} finally { Remove-Item -Recurse -Force $tmp }
if (-not $hasKbase) { throw "$tarball carries Mesa without the kbase backend: build it with TECHO5's tools/linux/build-mesa.sh --kbase" }
# AirPlay (classic and AirPlay 2) and Spotify Connect, as on the Show: TECHO5's bin/ needs the receivers' prebuilts.
foreach ($b in 'usr/bin/shairport-sync', 'usr/local/bin/techo5-shairport-sync', 'usr/local/bin/techo5-nqptp', 'usr/local/bin/techo5-librespot') {
    if ($names -notcontains $b) { throw "$tarball has no ${b}: copy TECHO5's bin/techo5-librespot-arm, techo5-shairport-sync-arm and techo5-nqptp-arm into its bin/ before building" }
}
# The echo canceller and the video decoder, as on the Show (TECHO5's release.ps1).
foreach ($b in 'usr/local/bin/techo5-aec', 'usr/local/bin/techo5-ffmpeg') {
    if ($names -notcontains $b) { throw "$tarball has no ./${b}: copy TECHO5's bin/techo5-aec-arm and bin/techo5-ffmpeg-arm into its bin/ before building" }
}
# Amazon's wake engine runs in these two, as on the Show.
foreach ($b in 'usr/local/lib/techo5/pryon_stream', 'usr/local/lib/techo5/vendorwake-exec') {
    if ($names -notcontains $b) { throw "$tarball has no ${b}: copy TECHO5's bin/pryon_stream-arm into its bin/ before building" }
}
# What a published image must never carry (TECHO5's tools/check-image.py): SSH keys, this computer's
# user, name or checkout paths, or a wake word model outside TECHO5's tools/fetch-inputs.py.
$publicModels = (Select-String -Path (JoinParts $Techo5 'tools', 'fetch-inputs.py') -Pattern "'([a-z0-9_]+\.tflite)':" -AllMatches |
    ForEach-Object { $_.Matches } | ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique) -join ','
if (-not $publicModels) { throw "no public wake word models found in TECHO5's tools/fetch-inputs.py" }
$scanDeny = @($env:USERNAME, $env:USER, $env:COMPUTERNAME, $root, (Resolve-Path $Techo5).Path) | Where-Object { $_ }
$checkArgs = @((JoinParts $Techo5 'tools', 'check-image.py'), '--models', $publicModels, '--empty-keys')
foreach ($d in $scanDeny) { $checkArgs += @('--deny', $d) }
& $py -I @checkArgs $tarball | ForEach-Object { Write-Host $_ }
if ($LASTEXITCODE -ne 0) { throw "$tarball carries what no published image may (check-image.py)" }

$rook618Named = @()
$rook618Mk = @()
if ($Rook618Rootfs) {
    Write-Host "== Linux 6.18 (rook618)"
    $conf = @(& $tar -xzOf $Rook618Rootfs ./etc/techo5/device.conf)
    $board = $conf -match '^T5_BOARD=' | Select-Object -Last 1
    if ($board -ne 'T5_BOARD=rook618') { throw "$Rook618Rootfs is not a rook618 root filesystem (device.conf: '$board'): build it with TECHO5's tools/linux/rook618/build-rootfs.sh" }
    $key = $conf -match '^T5_ROOTFS_KEY=' | Select-Object -Last 1
    if ($key -ne 'T5_ROOTFS_KEY=arm-rook618') { throw "$Rook618Rootfs asks for update key '$key', not arm-rook618: Spots on 6.18 would never take it" }
    $release = (& $tar -xzOf $Rook618Rootfs ./etc/techo5-release) -join ''
    if ($release -notmatch "rootfs $([regex]::Escape($Version)) .*daemon echod version $([regex]::Escape($Version)) ") {
        throw "the 6.18 root filesystem says '$release', not $Version"
    }
    Write-Host $release
    $names618 = @(& $tar -tzf $Rook618Rootfs) -replace '^\./', ''
    if ($names618 -match '^vendor/.') { throw "$Rook618Rootfs carries a vendor tree" }
    # The kernel has no modules, and the only firmware is wireless-regdb's regulatory database.
    if ($names618 -match '^lib/modules/.') { throw "$Rook618Rootfs carries kernel modules; the Spot's 6.18 kernel has none" }
    if (@($names618 -match '^lib/firmware/.') -notmatch '^lib/firmware/regulatory\.db(\.p7s)?$') { throw "$Rook618Rootfs carries firmware besides the regulatory database" }
    foreach ($n in 'usr/share/techo5/kernel/boot-rook.img', 'usr/share/techo5/kernel/boot-rook.img.sha256', 'etc/techo5/kernel-release',
        'etc/techo5/kernel-build', 'usr/local/bin/techo5', 'usr/local/bin/tailscaled', 'usr/share/licenses/tailscale/LICENSE',
        'usr/local/bin/techo5-gpu', 'usr/share/licenses/mesa/MIT', 'usr/share/licenses/wireless-regdb/LICENSE', 'usr/local/bin/techo5-aec',
        'usr/local/bin/techo5-ffmpeg', 'usr/bin/shairport-sync', 'usr/local/bin/techo5-shairport-sync', 'usr/local/bin/techo5-nqptp',
        'usr/local/bin/techo5-librespot', 'usr/local/lib/techo5/pryon_stream', 'usr/local/lib/techo5/vendorwake-exec') {
        if ($names618 -notcontains $n) { throw "$Rook618Rootfs has no ${n}: build it with TECHO5's tools/linux/rook618/build-rootfs.sh and all its prebuilts in bin/" }
    }
    $lib618 = $names618 | Where-Object { $_ -match '^usr/lib/libgallium-.*\.so$' } | Select-Object -First 1
    if (-not $lib618) { throw "$Rook618Rootfs carries the GPU helper without Mesa" }
    # The kernel in it is this release's boot image, by its bytes and not only by the .sha256 beside it: an update
    # writes those bytes to the boot partition. And Mesa is the plain one: 6.18 has panfrost, not Arm's kbase driver.
    $want = Sha256File $Rook618Boot
    $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("techo5-rook618-" + [guid]::NewGuid())
    New-Item -ItemType Directory -Path $tmp | Out-Null
    try {
        & $tar -xzf $Rook618Rootfs -C $tmp ./usr/share/techo5/kernel/boot-rook.img ./usr/share/techo5/kernel/boot-rook.img.sha256 ./etc/techo5/kernel-build "./$lib618" ./usr/local/bin/techo5 ./usr/local/bin/tailscaled
        if ($LASTEXITCODE -ne 0) { throw "${Rook618Rootfs}: its files could not be read" }
        # The same daemon as the 4.9 Spot's: a Show build, or an older commit under this version, shows here.
        $tmp49 = Join-Path $tmp 'rootfs49'
        New-Item -ItemType Directory -Path $tmp49 | Out-Null
        & $tar -xzf $Rootfs -C $tmp49 ./usr/local/bin/techo5 ./usr/local/bin/tailscaled
        if ($LASTEXITCODE -ne 0) { throw "$Rootfs has no usr/local/bin/techo5 or no usr/local/bin/tailscaled" }
        $daemon618 = Sha256File (JoinParts $tmp 'usr', 'local', 'bin', 'techo5')
        $daemon49 = Sha256File (JoinParts $tmp49 'usr', 'local', 'bin', 'techo5')
        # And the same Tailscale, a build of the pinned version.
        Test-TailscalePin -Binary (JoinParts $tmp 'usr', 'local', 'bin', 'tailscaled')
        $tailscale618 = Sha256File (JoinParts $tmp 'usr', 'local', 'bin', 'tailscaled')
        $tailscale49 = Sha256File (JoinParts $tmp49 'usr', 'local', 'bin', 'tailscaled')
        $carried = JoinParts $tmp 'usr', 'share', 'techo5', 'kernel', 'boot-rook.img'
        $got = Sha256File $carried
        $said = ((Get-Content -Raw "$carried.sha256").Trim() -split '\s+')[0].ToLower()
        $rootfsBuild = (Get-Content -Raw (JoinParts $tmp 'etc', 'techo5', 'kernel-build')).Trim()
        $kbase618 = [bool](Select-String -Path (Join-Path $tmp $lib618) -SimpleMatch 'kbase: the driver speaks UK' -Quiet)
    } finally { Remove-Item -Recurse -Force $tmp }
    if ($got -ne $want -or $said -ne $want) { throw "$Rook618Rootfs carries kernel $got (its .sha256 says $said), but -Rook618Boot is ${want}: build it with KERNEL_IMAGE=$Rook618Boot" }
    if ($daemon618 -ne $daemon49) { throw "$Rootfs and $Rook618Rootfs carry different usr/local/bin/techo5: build both from the same tree, with the same --version, and the same PREBUILT_DAEMON or BUILD_DATE" }
    if ($tailscale618 -ne $tailscale49) { throw "$Rootfs and $Rook618Rootfs carry different builds of tailscaled: build both from one bin/" }
    if ($kbase618) { throw "$Rook618Rootfs carries the Mesa of the 4.9 Spot (kbase): it needs the plain one" }
    $kdir = JoinParts $Techo5 'tools', 'linux', 'mt8163', 'kernel'
    $build = "$(@(& $py -I (Join-Path $kdir 'kernel-build-id.py') $Rook618Boot)[0])".Trim()
    if (-not $build -or $rootfsBuild -ne $build) { throw "$Rook618Rootfs is for kernel build '$rootfsBuild', but -Rook618Boot is build '$build'" }
    # The microphone FPGA program is Amazon's: it is cut from each unit's own 4.9 kernel and never shipped.
    $fpga = @($names618 -match '(?i)i2s_to_spi|(^|/)fpga[^/]*\.bin$|(^|/)lib/firmware/[^/]*fpga')
    if ($fpga) { throw "$Rook618Rootfs carries the microphone FPGA program ($($fpga -join ', ')): it is never shipped" }
    $fpgaScan = "import sys,tarfile,hashlib`nt=tarfile.open(sys.argv[1])`nfor m in t:`n    if m.isfile() and m.size == 30964 and hashlib.sha256(t.extractfile(m).read()).hexdigest() == '58d6afad21d97e87f8d996aec9ea6293943ab9135d2f3dba719eebd047d854b8':`n        print(m.name); sys.exit(1)"
    & $py -I -c $fpgaScan $Rook618Rootfs
    if ($LASTEXITCODE -ne 0) { throw "$Rook618Rootfs carries the microphone FPGA program: it is never shipped" }
    & $py -I @checkArgs '--no-file' 'i2s_to_spi_6ch_v183.bin' $Rook618Rootfs | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) { throw "$Rook618Rootfs carries what no published image may (check-image.py)" }
    # A release image (the release init), and the source it was built from; the hardening baseline is the LLVM one or
    # the GCC one, by the compiler.
    $ok = $false
    foreach ($bl in 'hardening-baseline-rook-llvm.json', 'hardening-baseline-rook.json') {
        $base = Join-Path $kdir $bl
        & $py (Join-Path $kdir 'check-boot.py') --board rook --system --baseline $base $Rook618Boot | ForEach-Object { Write-Host $_ }
        if ($LASTEXITCODE -ne 0) { continue }
        $said = @(& $py (Join-Path $kdir 'check-source.py') --baseline $base $Rook618Source $Rook618Boot)
        $said | ForEach-Object { Write-Host $_ }
        if ($LASTEXITCODE -eq 0) { $ok = $true; break }
    }
    if (-not $ok) { throw "$Rook618Boot is not a release boot image of the 6.18 Spot, or $Rook618Source is not its source (check-boot.py, check-source.py)" }
    $kver = ($said | Where-Object { $_ -match '^kver (\d+\.\d+\.\d+)$' } | Select-Object -Last 1) -replace '^kver ', ''
    if (-not $kver) { throw 'check-source.py named no kernel version' }
    $boot618 = Join-Path $out "techo5-boot-rook618-$Version.img"
    $rootfs618 = Join-Path $out "techo5-rootfs-rook618-$Version.tar.gz"
    $source618 = Join-Path $out "linux-$kver-techo5-rook618-$Version-source.tar.xz"
    Copy-Item $Rook618Boot $boot618 -Force
    Copy-Item $Rook618Rootfs $rootfs618 -Force
    Copy-Item $Rook618Source $source618 -Force
    $rook618Mk = @('-rootfs', "arm-rook618=$rootfs618", '-asset', $boot618)
    $rook618Named = @($boot618, $rootfs618, $source618) | ForEach-Object { Split-Path -Leaf $_ }
}

$daemon = Join-Path $out 'echod-arm-spot'
Push-Location $out
try {
    & $tar -xzf $tarball ./usr/local/bin/techo5
    if ($LASTEXITCODE -ne 0) { throw 'no daemon at /usr/local/bin/techo5 in the root filesystem' }
    Move-Item -Force (JoinParts $out 'usr', 'local', 'bin', 'techo5') $daemon
    Remove-Item -Recurse -Force (Join-Path $out 'usr')
} finally { Pop-Location }

Write-Host "== signed manifest"
Push-Location (Join-Path $Techo5 'echod')
$from = "https://github.com/$repo/releases/download/$tag"
& $Go run ./cmd/mkmanifest -version $Version -title "TECHO5 Spot $Version" -notes $Notes `
    -release-url "https://github.com/$repo/releases/tag/$tag" -from $from `
    -arm-spot $daemon -rootfs-arm-spot $tarball `
    -asset (Join-Path $out $Script:SpotKernelAsset) -asset (Join-Path $out $Script:SpotRescueAsset) @rook618Mk `
    -out (Join-Path $out 'manifest.json') -sign-key $SignKey
if ($LASTEXITCODE -ne 0) { Pop-Location; throw 'mkmanifest failed' }
Pop-Location
Get-Content (Join-Path $out 'manifest.json')
foreach ($f in 'echod-arm-spot', 'techo5-spot-rootfs.tar.gz', 'manifest.json', 'manifest.json.sig') {
    if (-not (Test-Path (Join-Path $out $f))) { throw "no $f in $out" }
}

$names = 'echod-arm-spot', 'techo5-spot-rootfs.tar.gz', 'manifest.json', 'manifest.json.sig', $Script:SpotKernelAsset, $Script:SpotRescueAsset
if ($ThirdPartySources) {
    Copy-Item $ThirdPartySources (Join-Path $out 'techo5-third-party-sources.tar.gz') -Force
    $names += 'techo5-third-party-sources.tar.gz'
}
$names += $rook618Named
# SHA256SUMS: for checking a download by hand. The installer reads the signed manifest instead, which
# names the kernel and the rescue bundle too; nothing signs this file, so it says nothing about who
# served the files it describes.
$sums = $names | ForEach-Object { "$(Sha256File (Join-Path $out $_))  $_" }
[IO.File]::WriteAllText((Join-Path $out 'SHA256SUMS'), ($sums -join "`n") + "`n")
Get-Content (Join-Path $out 'SHA256SUMS')

$gplNote = "The Bluetooth kernel ($Script:SpotKernelAsset, Linux 4.9, GPL-2.0) is built by tools/linux/build-kernel.sh from the LineageOS rook kernel source (amazon-oss) with the configuration in tools/linux. The rescue bundle carries Alpine Linux packages (their sources: https://gitlab.alpinelinux.org/alpine/aports) and TECHO5's own tools."
if ($Rook618Rootfs) {
    $gplNote += " The Linux 6.18 boot image (techo5-boot-rook618-$Version.img, GPL-2.0) is built from the published linux-$kver-techo5-rook618-$Version-source.tar.xz with TECHO5's tools/linux/mt8163/kernel."
}
if ($DryRun) {
    Write-Host "Dry run: release files are in $out; nothing published."
    return
}
Write-Host "== release $tag on $repo"
$assets = ($names + 'SHA256SUMS') | ForEach-Object { Join-Path $out $_ }
$ghArgs = @('release', 'create', $tag) + $assets + @('--repo', $repo, '--title', "TECHO5 Spot $Version", '--notes', ($Notes + "`n`n" + $gplNote))
# A version with a suffix (-rc.1, -beta) is a prerelease whether or not -Prerelease was given: GitHub
# otherwise makes it /releases/latest, which is what the installers and every unit's updater follow.
if ($Prerelease -or $Version -match '-') { $ghArgs += '--prerelease' }
& gh @ghArgs
if ($LASTEXITCODE -ne 0) { throw 'gh release create failed' }
# The dev channel moves forward with every release, stable ones too, so it never offers something
# older than a unit already runs: Install then refuses it and the card never clears (techo5 issue #42).
# It never moves back: a stable release after a newer prerelease leaves dev on the prerelease. Its
# manifest names this release's own files, so only the manifest and its signature move.
function Get-VersionRank([string]$v) {
    if ($v -notmatch '^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.]+))?') { return $null }
    [pscustomobject]@{ Core = [version]"$($Matches[1]).$($Matches[2]).$($Matches[3])"; Pre = $Matches[4] }
}
function Test-VersionNewer([string]$a, [string]$b) {
    $x = Get-VersionRank $a; $y = Get-VersionRank $b
    if (-not $x -or -not $y) { return $true }
    if ($x.Core -ne $y.Core) { return $x.Core -gt $y.Core }
    if (-not $x.Pre) { return [bool]$y.Pre }
    if (-not $y.Pre) { return $false }
    return [string]::CompareOrdinal($x.Pre, $y.Pre) -gt 0
}
$devVersion = $null
try { $devVersion = ((& gh release download dev --repo $repo -p manifest.json -O - 2>$null) -join "`n" | ConvertFrom-Json).version } catch { }
if (-not $devVersion -or (Test-VersionNewer $Version $devVersion)) {
    & gh release upload dev (Join-Path $out 'manifest.json') (Join-Path $out 'manifest.json.sig') --repo $repo --clobber
    if ($LASTEXITCODE -ne 0) { throw "published, but the dev channel was not updated: upload manifest.json and manifest.json.sig to the dev release by hand" }
    Write-Host "dev channel: $Version (was $devVersion)"
} else {
    Write-Host "dev channel left on $devVersion, which is newer than $Version"
}
Write-Host "published: https://github.com/$repo/releases/tag/$tag"
