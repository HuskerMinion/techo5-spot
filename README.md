<p align="center">
  <img src="images/rook.png" alt="ROOK" width="160">
</p>

<p align="center">
  <a href="https://awesome.alexgaoth.com/#q=techo5-spot"><img src="https://img.shields.io/badge/listed%20in-awesome--reverse--engineered-ffb000?labelColor=0e0f0d" alt="Listed in Awesome Reverse-Engineered"></a>
</p>

# TECHO5 Spot

**TECHO5 for the Echo Spot**: the TECHO5 Linux image, brought to the Amazon Echo Spot 1st
generation (2017, codename `rook`, model VN94DQ / `AEORK`).

The goal is the same end state [TECHO5](https://github.com/HuskerMinion/techo5) reached on the
Echo Show 5 2nd gen and TECHO5 Dot reached on the Echo Dot 2. No Fire OS userspace: a small Alpine
root filesystem and one daemon that owns the microphones, the speaker, the round screen, wake word
and the Home Assistant connection (ESPHome native API), with nothing leaving the house.

The daemon is TECHO5's `echod`. It began as **[EchoLocal](https://github.com/ygelfand/echolocal)**'s
Echo Dot 2 daemon by Yuri Gelfand (MIT), and has grown a great deal since. Most of EchoLocal's original
code is still in it, including the wake word engine, the audio client and the service framework. See
[NOTICE](NOTICE) for the full attribution.

**Installing:** [Getting started](https://github.com/HuskerMinion/techo5/blob/main/docs/getting-started.md)
has every step from a stock Spot, in order: the Fire OS version, the amonet-rook unlock and LineageOS
(both linked), the installer, and Home Assistant. The installer is a Python 3 script that runs the same
on Windows, Linux and macOS and builds nothing: it downloads the signed release, Bluetooth kernel
included.
Building it yourself: [docs/building.md](docs/building.md).

## Status

TECHO5 runs on the Echo Spot 1st gen (`rook`): voice with Home Assistant, the round screen with a touch
ring menu, Bluetooth audio, calls, AirPlay and Spotify Connect, and signed updates.
`tools/install-spot.py` does the install in one command from LineageOS.

A Spot that already runs TECHO5 can move to TECHO5's own Linux 6.18, and back to 4.9. It's a choice:
[Moving an Echo Spot to Linux 6.18](https://github.com/HuskerMinion/techo5/blob/main/docs/spot-618.md).

What exists:

- [docs/hardware.md](docs/hardware.md): what is known about `rook` from the unlock, TWRP, LineageOS
  and kernel sources and a stock firmware dump, each fact with its source, and what the first unit
  confirmed or corrected.
- [docs/porting-plan.md](docs/porting-plan.md): milestones from a stock Spot to the Linux image, and
  what carries over from the Show and the Dot and what does not.
- [tools/hwdump.sh](tools/hwdump.sh): the read-only hardware inventory for the first time a unit is
  plugged in (Fire OS with root, or TWRP).
- [tools/backup-spot.py](tools/backup-spot.py): pulls every partition that boots the unit to the
  computer and checks each copy against an md5 read on the device. Writes nothing to the unit.
- [tools/install-spot.py](tools/install-spot.py): LineageOS to TECHO5 Linux in one command.
  [tools/techo5lib.py](tools/techo5lib.py) holds what it shares with TECHO5's and TECHO5 Dot's installers,
  including the USB serial console on Windows, Linux and macOS.
- [tools/linux/](tools/linux/): the kernel with Bluetooth (`build-kernel.sh`), the boot image
  (`build-image.sh`, `init`) and the root filesystem overlay (`rootfs/etc/techo5/device.conf`). The
  daemon and image tooling are TECHO5's (`spot` build).
- **Phone calls** (v0.1.0): through your own SIP provider, from Home Assistant or by voice, with an
  incoming-call face on the round screen (tap to answer, swipe to decline, tap to hang up). Setup is in
  TECHO5's [docs/phone.md](https://github.com/HuskerMinion/techo5/blob/main/docs/phone.md).
- **AirPlay and Spotify Connect** (spot-v1.4.8): the Spot can be a speaker an iPhone, iPad or Mac
  plays to over AirPlay 2, grouped with other AirPlay 2 speakers, or the Spotify app over Spotify
  Connect. Both are off until you turn them on, in Home Assistant or on the setup page. Setup is in
  TECHO5's [docs/setup.md](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md#5-music).
- **Your language** (spot-v1.4.23): the ring menu, calls, music, weather, alarm and settings text comes
  from TECHO5's language catalogs, and the menu's hints and the settings rows shrink, then wrap, to fit
  the round screen before anything is cut. Pick the language with **Screen language**.
- **Speaking right after the wake word**: with echo cancellation on, the microphones stay open while
  the wake sound plays, so a request in one breath works.
- **Baby monitor**: a private link plays the room's sound live in a phone's browser. Off until you turn it
  on in Privacy & Security; the screen shows when someone is listening, and the mute switch stops it.
  Setup is in TECHO5's [docs/setup.md](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md#the-baby-monitor).
- **Sounds and volumes of your own**: the volume, button, Bluetooth, listening-ended, Drop In and announcement sounds can
  be your recordings, **Voice volume** and **Call volume** sit a few steps above or below the music
  volume, and spoken replies can play on any Home Assistant media player. See
  [Sounds of your own](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md#sounds-of-your-own) and
  [Voice volume and call volume](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md#voice-volume-and-call-volume).
- **Snapcast and your own Headscale** (spot-v1.4.26): the Spot can play in step with a Snapcast server's other
  speakers, and Tailscale can join a Headscale server you run. The **Baby monitor light** keeps the
  listening mark dim or off for a dark nursery.
- **Call on a wake word** (spot-v1.4.28): a wake word can call a phone book contact. Off by default; see
  TECHO5's [docs/phone.md](https://github.com/HuskerMinion/techo5/blob/main/docs/phone.md).
- **Something of your own at boot** (spot-v1.4.30): an executable `/data/techo5-linux/rc.local` is started
  at the end of every boot, in the background, with its output in `rc.local.log`. Nothing runs unless
  you put it there; see TECHO5's
  [docs/setup.md](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md#running-something-of-your-own-at-boot).
- **Everything else new** in the daemon is in TECHO5's [What's new](https://github.com/HuskerMinion/techo5#whats-new).
- **Home Assistant extras**: a fan's tile on a drawn dashboard sets its speed when you slide along it, and the
  Bluetooth proxy can pair devices such as Hue bulbs.
- **Updates** come from this repository's
  [releases](https://github.com/HuskerMinion/techo5-spot/releases), signed, through Home Assistant's
  update card into the spare slot; [tools/release-spot.ps1](tools/release-spot.ps1) publishes one
  (maintainer). The daemon's source is [TECHO5](https://github.com/HuskerMinion/techo5)'s `main`, built
  with `-tags spot`.
- [docs/dumps/](docs/dumps/): the LineageOS kernel's `rook_defconfig` and running config, and the
  difference from `cronos_defconfig`.

## The short version

The Spot is the Show 5's closest relative, not the Dot's: same MT8163, same LineageOS 4.9 kernel
tree (`rook_defconfig` beside `cronos_defconfig`), a screen, a camera, a single `boot` partition
rather than A/B slots. It differs in the radio: Wi-Fi and Bluetooth are a **Broadcom BCM43569**, Wi-Fi
over USB with the `bcmdhd` driver and Bluetooth over a UART, so neither the Show's `mt76x8` modules nor
the Dot's `wmtup` apply. It has about 2 GB of RAM, more than either.

## Giving it to someone else

Add `--for-someone-else` to install a Spot that is going to another person:

```
python3 tools/install-spot.py --for-someone-else
```

It asks for no Wi-Fi network, name or key, and writes none. The Spot's first start also clears anything an earlier owner left (Home Assistant's access, logins, the phone book and the rest), so the new owner starts fresh. The Spot starts its own setup the next time it is powered on, and the new owner's Home Assistant can add it with nothing typed. Everything else (backups, image, first boot) is the same. It cannot be used with `--name`, `--wifi`, `--key-file` or `--ssh-key`.

## The boot logo

The installer also puts TECHO5's logo in place of Amazon's in the bootloader, so the Spot shows it from
power-on. Only the picture's slot is written, and only over Amazon's own picture, then read back; add
`--amazon-logo` to keep Amazon's.

## Using it

The Spot has no swipe-down settings or swipe-in camera like the Show. Everything is on the ring menu.

- **Press and hold** the clock to open the ring menu.
- **Turn your finger around the ring** to bring an item to the top, then lift your finger and tap the
  middle. A tap on any item goes straight to it.
- The menu closes by itself after a few seconds if you leave it alone.

The items, clockwise from the top:

| Item | What it does |
|---|---|
| Talk | Starts Assist, the same as a tap on the clock |
| Call | Your devices and contacts to call |
| Mute | Turns the microphones off or back on |
| Music | Radio stations, and Stop |
| Volume | Tap, then turn your finger around the ring |
| Weather | The forecast; swipe sideways for the rain map |
| Calendar | Today and what's next (only when a calendar is chosen) |
| Camera | This Spot's own camera. While a camera is up, swipe sideways for the next one, or press and hold for the list |
| Dashboard | Your Home Assistant dashboard, or back to the clock |
| Timers | Stops a timer that is ringing |
| Announce | Talk to every device in the house |
| Settings | Display, sound, alarms and the rest |
| Sleep | Turns the screen off; tap to wake it |

Other gestures on the clock: a tap starts Assist, swipe up or down for the volume, and swipe left or
right for the next clock style (when **Swipe between clock styles** is on).

### Night

At night the Spot can dim, as it always has, show the night clock, or turn the screen off. The night
clock is the time alone in dim red on black, with the backlight turned down to almost nothing, like
the Show's.

- **Settings → Display → Night hours**: when the night starts and ends. 10 PM to 7 AM unless you
  change it.
- **At night**: *Dim*, *Night clock* or *Screen off*.
- **Night clock**: the look. *Red*, *Red LED* or *Flip*.
- **Night clock brightness**: shown when At night is *Night clock*. 1 to 10; the lowest step is a
  faint glow. At night, changes show on the screen as you make them.

The night clock comes about 10 seconds after Settings or the ring menu closes, when the night starts
and when Night clock is chosen, and otherwise once the Spot has been left alone for a minute and a
half. With Screen off, the screen always waits for that minute and a
half alone. A tap lights the screen, dimmed, and the night clock comes back (or the screen goes off
again) a minute and a half after the last touch. Press and hold to light it and open the ring menu in
one go.

With the night clock, an alarm or a timer rings over it, and a tap anywhere stops it. Calls, Assist
answers, announcements, reminders and cameras show over it at the same low light, and the clock comes
back after. With Screen off, alarms, timers, calls, reminders, announcements and the light before an
alarm turn the screen on, dimmed, and it goes off again once they're done. When the night ends the
screen comes back on, unless you turned it off yourself with Sleep.

In Home Assistant these are **Night hours**, **Night starts**, **Night ends**, **Screen at night**,
**Night clock style**, **Night light brightness** (1 to 10, how bright the night clock is: the same
setting as Night clock brightness on the Spot) and the **Night mode** switch, the same names as on
the Show, so automations made for a Show work on a Spot.

## Updating without internet

A Spot that is kept off the internet can still be updated by hand over SSH, from release files
downloaded on another computer. It is the same install the updater does: the new system goes into the
slot that isn't running, on trial with 3 tries, commits itself after 5 minutes of running well, and
falls back to the old slot by itself if it doesn't settle. The kernel is not part of an update, so the
root filesystem is all it takes.

1. From the release, download `manifest.json`, `manifest.json.sig` and `techo5-spot-rootfs.tar.gz`.
2. Check them. `manifest.json.sig` is a raw ed25519 signature (base64) over `manifest.json`, by the
   release key `KVUuQUbhyKwPBbIneqFEvXYSI+3Hkfu/heCTy5YNVMk=` (the one built into the firmware), and
   the manifest pins the root filesystem's sha256. With OpenSSL 3:

   ```
   { printf '302a300506032b6570032100' | xxd -r -p; echo KVUuQUbhyKwPBbIneqFEvXYSI+3Hkfu/heCTy5YNVMk= | base64 -d; } | openssl pkey -pubin -inform DER -out techo5-release.pub.pem
   base64 -d manifest.json.sig > manifest.sig.bin
   openssl pkeyutl -verify -pubin -inkey techo5-release.pub.pem -rawin -in manifest.json -sigfile manifest.sig.bin
   echo "$(jq -r '.rootfs["arm-spot"].sha256' manifest.json)  techo5-spot-rootfs.tar.gz" | sha256sum -c
   ```

   The first check prints "Signature Verified Successfully" and the second "OK". Don't go on if
   either fails.
3. Copy it to the Spot and install it (the name must end in `.tar.gz`; replace the version with the
   release's):

   ```
   cat techo5-spot-rootfs.tar.gz | ssh root@<spot> 'cat > /data/techo5-linux/techo5-spot-rootfs-v1.4.73.tar.gz'
   ssh root@<spot>
   slotctl status    # the slot you're running should be "good": it's the fallback
   slotctl install /data/techo5-linux/techo5-spot-rootfs-v1.4.73.tar.gz
   rm /data/techo5-linux/techo5-spot-rootfs-v1.4.73.tar.gz; sync; reboot
   ```

   Don't run it while an update from Home Assistant is installing. No `slotctl commit` is needed.

## If the install stops at the slot store

Once the installer has flashed TECHO5's boot image, the Spot runs its rescue environment (RESCUE on
the screen) while the installer saves LineageOS's vendor tree, erases the system partition into the
slot store and installs the release into slot a. If the installer stops there, for example because
the Spot restarted partway (techo5-spot#11), the unit isn't lost. Finish by hand on its USB console:
a terminal on the port the installer named, at 115200 (`screen /dev/ttyACM0 115200` on Linux or macOS,
PuTTY on Windows). The port can come back under another name after a restart.

If the Spot restarted by itself, also run these once it is back on the console, and attach what they
print to the issue (the installer saves the same to `slot-store-restart.txt` in the unit's backup folder
when it sees the unit come back):
```
mount -t pstore pstore /sys/fs/pstore 2>/dev/null
cat /sys/fs/pstore/console-ramoops* /proc/last_kmsg 2>/dev/null | tail -200
tail -100 /data/techo5-linux/rescue.log
```

1. Keep the rescue environment up, and see how far it got:
   ```
   touch /tmp/stay
   STORE=/store slotctl status; ls /store; ls -la /data/techo5-linux
   ```
2. If `/store` has no `vendor` folder, put this unit's vendor tree there from the copy the installer
   kept. If `vendor.tar` isn't in `/data/techo5-linux`, stop here and open an issue with what step 1
   printed.
   ```
   tar -xf /data/techo5-linux/vendor.tar -C /store
   ls /store/vendor/lib/modules/amzn-bcmdhd.ko
   ```
3. Install the release into slot a (it takes a few minutes; use the file name `ls` showed), then restart:
   ```
   STORE=/store slotctl install /data/techo5-linux/techo5-spot-rootfs-<version>.tar.gz
   sync; /bin/busybox.static reboot -f
   ```
4. When the TECHO5 clock is up, keep the slot from the same console:
   ```
   slotctl commit
   ```
   `slotctl status` then shows `slot a: good`. Add it to Home Assistant as after any install; the
   key is in `backups/<serial>/home-assistant.key`.

## Lineage

- [TECHO5](https://github.com/HuskerMinion/techo5) (MIT): the daemon (`echod`), the Linux image
  tooling, the rootfs slot design and the kernel build recipe this port starts from.
- [TECHO5 Dot](https://github.com/HuskerMinion/techo5-dot) (MIT): the 512 MB image, the hand-made `/dev`, the installer pattern.
- [EchoLocal](https://github.com/ygelfand/echolocal) (MIT, Yuri Gelfand): the daemon TECHO5's `echod`
  is built on (see above).
- amonet, kaeru and the Echo TWRP trees ([R0rt1z2](https://github.com/R0rt1z2), k4y0z): the unlock.
- [amazon-oss](https://github.com/amazon-oss): the LineageOS 18.1 `rook` device tree and the 4.9
  kernel it builds.

## Image credits

- The ROOK badge: a white chess rook. Photo by MichaelMaggs,
  [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Chess_piece_-_White_rook.JPG),
  [CC BY-SA 2.5](https://creativecommons.org/licenses/by-sa/2.5/); the cropped badge is CC BY-SA 2.5 too.

## License

MIT. See [LICENSE](LICENSE), and [NOTICE](NOTICE) for the other projects this builds on and the
GPL-2.0 kernel every release ships.

TECHO5 is not affiliated with Amazon. Echo, Echo Spot and Alexa are trademarks of Amazon.com, Inc.
