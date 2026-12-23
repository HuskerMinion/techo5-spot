# Putting TECHO5 on an Echo Spot

This page is for the Echo Spot 1st gen from 2017, the round one with a camera. The model is **VN94DQ**, also
called `rook`. The 2024 Echo Spot is a different device, and this won't work on it.

The unlock is the hard part. After that you put LineageOS on the Spot, and the installer turns that into TECHO5.

One warning first. Unlocking an Echo uses a bootloader exploit, and it wipes the device. If something goes wrong
it can brick it. So use a Spot you can live without, keep it plugged into the wall, and don't pull the USB cable
while anything is being written.

## What you'll need

- The Spot and its power adapter.
- A micro-USB cable that carries data. Lots of cables only charge, and those won't work. The Spot's USB port is
  under its back cover.
- A Windows, Linux or Mac computer with Python 3, git, `adb` and `fastboot`.
  [Getting started](https://github.com/HuskerMinion/techo5/blob/main/docs/getting-started.md#set-up-your-computer-once)
  has the one-time setup.
- Home Assistant with the ESPHome integration. It's built in.

## Step 1: Check the Fire OS version

On the Spot, go to Settings → Device Options → Device Software Version. The unlock works on **5.5.6.9**,
**5.5.5.2** and **5.5.3.4**. If yours is older, let it update first.

## Step 2: Unlock it

The unlock isn't my work. R0rt1z2 and others did it on XDA, and the thread walks you through it:
[Echo Spot 2017 (rook)](https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-spot-2017-rook.4754878/).

To get into fastboot, hold Volume Up, Volume Down and Mute while you plug in the power. On Windows, use the
thread's `fastbrick` step. The thread has the Linux way too. On a Mac, [see below](#unlocking-from-a-mac).

When it's done, the Spot starts TWRP.

## Step 3: Back it up

Keep the Spot in TWRP and plug it into your computer. Then open a terminal and run:

```
git clone https://github.com/HuskerMinion/techo5-spot
cd techo5-spot
adb devices
python3 tools/backup-spot.py --serial <serial> --include-system
```

`adb devices` shows the Spot's serial. Use it in place of `<serial>`. On Windows, type `python` instead of
`python3`.

Hang on to the `backups` folder it makes. It's the way back, and the installer needs it. Keep it private.

## Step 4: Install LineageOS

TECHO5 uses LineageOS's Wi-Fi and Bluetooth drivers, so it has to be on the Spot first. Follow
[LineageOS 18.1 for the Echo Spot](https://xdaforums.com/t/rom-unofficial-11-rook-lineageos-18-1-for-the-amazon-echo-spot-2017.4762459/)
on XDA.

Once it starts:

1. Join your Wi-Fi. TECHO5 uses the network you join here.
2. Go to Settings → About and tap Build number seven times.
3. In Developer options, turn on **USB debugging** and **Rooted debugging**.

Does the keyboard refuse to type numbers in your Wi-Fi password? Join from the computer instead:

```
adb shell cmd wifi connect-network "<network>" wpa2 "<password>"
```

## Step 5: Run the installer

Leave the Spot running LineageOS, with USB connected:

```
python3 tools/install-spot.py
```

It asks what to call the Spot in Home Assistant. Then it shows a summary and has you type `ERASE` before it
erases LineageOS. After that, sit back. It checks every download, installs TECHO5, and waits for the first boot. It also
puts the TECHO5 logo in place of Amazon's.

When it's done, it prints the key for Home Assistant. The Spot walks you through a short first run on its own
screen. If something needs typing, it lets you use your phone. Then the clock comes up.

## Step 6: Add it to Home Assistant

In Home Assistant, go to Settings → Devices & services. The Spot should be waiting under Discovered. Click Add and
paste in the key. If you chose **Add it** on the Spot's first run, there's no key to paste. Missed the key? It's in `backups/<serial>/home-assistant.key`.

Last thing: open the Spot's ESPHome entry, click Configure, and turn on **Allow the device to perform Home
Assistant actions**.

From here, updates come through Home Assistant's update card. How to get around on the round screen is in
[Using the Spot](using-the-spot.md). Photos, weather, cameras and music are in
[Setting it up](https://github.com/HuskerMinion/techo5/blob/main/docs/setup.md).

## If something goes wrong

| What you see | What to do |
| --- | --- |
| "back the unit up first" | Do step 3. If LineageOS is already running, `adb reboot recovery` takes you to TWRP. |
| "adb is not root" | Turn on **Rooted debugging** in Developer options. |
| "LineageOS has no saved Wi-Fi network" | Join your Wi-Fi in LineageOS, or add `--wifi "<network>"` to the command. |
| "LineageOS here runs kernel …, not 4.9.337" | That's a different LineageOS build. Use the one from step 4. That's the one the message means by "the getting started guide links". |
| It stopped partway, and the screen says RESCUE | The Spot isn't lost. See [the next section](#if-the-install-stops-at-the-slot-store). |
| Home Assistant doesn't find it | Add the ESPHome integration by hand with the Spot's IP address and port 6053. |
| You want LineageOS back | Run `fastboot flash boot backups/<serial>/boot-lineage-18.1.img`, then install the LineageOS zip in TWRP. |

Stuck on something else? Open an issue and paste what the installer said. Leave out your key and the serial.

## If the install stops at the slot store

The Spot is in TECHO5's rescue system, and you can finish by hand. If the installer says nothing was erased yet,
just run it again.

Open the Spot's USB console at 115200 baud. The installer names the port. On Linux that's
`screen /dev/ttyACM0 115200`, on a Mac `screen /dev/cu.usbmodem* 115200`, and on Windows use PuTTY. The port can
have another name after a restart.

1. Keep the rescue system up, and see how far it got:
   ```
   touch /tmp/stay
   STORE=/store slotctl status; ls /store; ls -la /data/techo5-linux
   ```
2. If `/store` has no `vendor` folder, put the Spot's drivers there. **If there's no `vendor.tar` in the list from
   step 1, stop here** and open an issue with what it printed.
   ```
   tar -xf /data/techo5-linux/vendor.tar -C /store
   ls /store/vendor/lib/modules/amzn-bcmdhd.ko
   ```
3. Install TECHO5 and restart. Use the file name from step 1. It takes a few minutes:
   ```
   STORE=/store slotctl install /data/techo5-linux/techo5-spot-rootfs-<version>.tar.gz
   sync; /bin/busybox.static reboot -f
   ```
4. When the clock is up, keep this version. `slotctl status` should then say `slot a: good`:
   ```
   slotctl commit
   ```

If the Spot restarted by itself, run these too and put what they print in an issue. The installer may have saved
the same thing in `backups/<serial>/slot-store-restart.txt`.

```
mount -t pstore pstore /sys/fs/pstore 2>/dev/null
cat /sys/fs/pstore/console-ramoops* /proc/last_kmsg 2>/dev/null | tail -200
tail -100 /data/techo5-linux/rescue.log
```

## Unlocking from a Mac

A Linux live USB is the safe choice. But one person did it straight from an Apple Silicon Mac
([#394](https://github.com/HuskerMinion/techo5/issues/394)).

The thread's `fastbrick.img` is 32 bytes too big for what the Spot says it takes, so `fastboot` refuses it.
`-S 1G` gets around that. Use Google's current platform tools. In the amonet-rook folder, with the Spot where
`fastbrick.sh` expects it, run:

```
while true; do perl -e 'alarm 8; exec @ARGV' fastboot -S 1G flash brick bin/fastbrick.img; sleep 1; done
```

The first try is usually refused. A later one hangs, and then TWRP comes up. Stop the loop with Ctrl+C.

## Other options

| Option | What it does |
| --- | --- |
| `--build-only` | Rebuilds everything and installs nothing. It only works after the installer has run once for this Spot |
| `--serial <serial> --name "Kitchen" --force` | Asks nothing, for scripts |
| `--ssh-key ~/.ssh/id_ed25519.pub` | Adds your SSH key |
| `--amazon-logo` | Keeps Amazon's logo at boot |
| `--for-someone-else` | For a Spot you're giving away. It asks for no Wi-Fi, name or key, and the new owner sets it up on its screen. |
| `--lineage-zip <zip> --wifi "<network>"` | Installs straight from TWRP, so you can skip steps 3 and 4. I don't have a report of anyone doing this on a real Spot yet. |

## Moving to Linux 6.18

Once your Spot runs TECHO5, you can move it to our own newer kernel. It's optional, and there's a way back:
[Moving an Echo Spot to Linux 6.18](https://github.com/HuskerMinion/techo5/blob/main/docs/spot-618.md).

## Updating without internet

If you keep your Spot off the internet, you can update it over SSH from files you download on another computer.
You need the Spot's SSH switch on with your key, and a Linux computer with `jq`, `xxd` and OpenSSL 3.

1. From the [release](https://github.com/HuskerMinion/techo5-spot/releases), download `manifest.json`,
   `manifest.json.sig` and `techo5-spot-rootfs.tar.gz`.
2. Check them with OpenSSL 3. The key here is the one built into TECHO5:
   ```
   { printf '302a300506032b6570032100' | xxd -r -p; echo KVUuQUbhyKwPBbIneqFEvXYSI+3Hkfu/heCTy5YNVMk= | base64 -d; } | openssl pkey -pubin -inform DER -out techo5-release.pub.pem
   base64 -d manifest.json.sig > manifest.sig.bin
   openssl pkeyutl -verify -pubin -inkey techo5-release.pub.pem -rawin -in manifest.json -sigfile manifest.sig.bin
   echo "$(jq -r '.rootfs["arm-spot"].sha256' manifest.json)  techo5-spot-rootfs.tar.gz" | sha256sum -c
   ```
   It should say "Signature Verified Successfully" and then "OK". **If it doesn't, stop.**
3. Copy it over and install it. The name has to end in `.tar.gz`, and `<version>` is the release's:
   ```
   cat techo5-spot-rootfs.tar.gz | ssh root@<address> 'cat > /data/techo5-linux/techo5-spot-rootfs-<version>.tar.gz'
   ssh root@<address>
   slotctl status    # the one you're running should say "good"
   slotctl install /data/techo5-linux/techo5-spot-rootfs-<version>.tar.gz
   rm /data/techo5-linux/techo5-spot-rootfs-<version>.tar.gz; sync; reboot
   ```

Don't do this while Home Assistant is installing an update. The new version gets three tries, and it's kept after
five good minutes. If it doesn't come up, the Spot goes back to the old one.
