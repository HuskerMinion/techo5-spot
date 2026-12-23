<p align="center">
  <img src="images/rook.png" alt="ROOK" width="160">
</p>

<p align="center">
  <a href="https://awesome.alexgaoth.com/#q=techo5-spot"><img src="https://img.shields.io/badge/listed%20in-awesome--reverse--engineered-ffb000?labelColor=0e0f0d" alt="Listed in Awesome Reverse-Engineered"></a>
</p>

# TECHO5 Spot

**TECHO5 for the Echo Spot 1st gen** (2017, codename `rook`, model VN94DQ).

It replaces Fire OS and Alexa with a small Linux system that talks to Home Assistant, and nothing goes to Amazon.
It's the same TECHO5 that runs on the [Echo Show 5](https://github.com/HuskerMinion/techo5) and the
[Echo Dots](https://github.com/HuskerMinion/techo5-dot), made to fit a round screen.

The daemon, `echod`, began as **[EchoLocal](https://github.com/ygelfand/echolocal)**'s Echo Dot 2 daemon by Yuri
Gelfand (MIT), and has grown a great deal since. Most of EchoLocal's original code is still in it, including the
wake word engine, the audio client and the service framework. See [NOTICE](NOTICE) for the full attribution.

## Installing

[Putting TECHO5 on an Echo Spot](docs/install-rook.md) has every step in order, from a stock Spot to Home
Assistant. Already done? [Using the Spot](docs/using-the-spot.md) shows how to get around on the round screen.

## What it does

- Voice with Home Assistant. The wake word is heard on the Spot, and you can keep talking right after it.
- A ring menu made for the round screen, with weather, a calendar, cameras, timers and your Home Assistant
  dashboard. It speaks [your language](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md) too.
- Music over Bluetooth, [AirPlay 2, Spotify Connect](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md#5-music), Snapcast and Music Assistant.
  AirPlay and Spotify are off until you turn them on.
- [Phone calls](https://github.com/HuskerMinion/techo5/blob/main/docs/phone.md) through your own SIP provider. A wake word can call someone from your phone book.
- A [baby monitor](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md#the-baby-monitor). It's off until you turn it on, and the screen shows when
  someone is listening.
- [Your own sounds](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md#sounds-of-your-own), a
  [night clock](docs/using-the-spot.md#night), and
  [your own script at boot](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md#running-something-of-your-own-at-boot).
- Signed [updates](https://github.com/HuskerMinion/techo5-spot/releases) through Home Assistant. If one doesn't
  come up, the Spot goes back to the version before it.
- Optional: TECHO5's own [Linux 6.18](https://github.com/HuskerMinion/techo5/blob/main/docs/spot-618.md), with a way back.

What's new in each release is in [What's new](https://github.com/HuskerMinion/techo5/blob/main/docs/whats-new.md).

## For developers

The Spot is the Show 5's closest relative: the same MT8163 chip and the same LineageOS 4.9 kernel tree, with a
screen, a camera and one `boot` partition. Its radio is different. Wi-Fi and Bluetooth are a Broadcom BCM43569, so
the Show's and the Dot's drivers don't fit. It has about 2 GB of RAM.

| Where | What's there |
| --- | --- |
| [docs/hardware.md](docs/hardware.md) | What we know about the hardware, each fact with its source |
| [docs/building.md](docs/building.md) | Building it yourself |
| [docs/porting-plan.md](docs/porting-plan.md) | How the port was done, step by step |
| [docs/dumps/](docs/dumps/) | The LineageOS kernel's configuration, and how it differs from the Show 5's |
| [tools/install-spot.py](tools/install-spot.py) | The installer |
| [tools/backup-spot.py](tools/backup-spot.py) | Backs up the partitions. Writes nothing to the Spot. |
| [tools/hwdump.sh](tools/hwdump.sh) | Lists the hardware. Writes nothing to the Spot. |
| [tools/linux/](tools/linux/) | The kernel, the boot image and the root filesystem |

The daemon is [TECHO5](https://github.com/HuskerMinion/techo5)'s `echod`, built with `-tags spot`.

## If the install stops at the slot store

The Spot isn't lost. The steps are in
[the install guide](docs/install-rook.md#if-the-install-stops-at-the-slot-store).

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
