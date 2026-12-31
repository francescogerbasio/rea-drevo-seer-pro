# Drevo Seer PRO battery gauge

A firmware patch that makes the Drevo Seer PRO wireless keyboard show its battery level on its own LEDs.
Press **Fn+B** in wireless mode and the number row fills up like a bar. No app or driver is needed, so
it works with whatever device the keyboard is connected to.

On battery:

| Keys lit | Voltage |
| --- | --- |
| 1 to 0, green | 3.75 V or more |
| 1 to 7, amber | 3.55 to 3.75 V |
| 1 to 3, red, breathing | below 3.55 V, or whenever the Fn key is flashing |
| 1, blue | the measurement failed |

With the USB cable in and the switch ON, the bar is green and its last lit key pulses:

| Keys lit | Charging stage |
| --- | --- |
| 1 to 3 | early, below 3.70 V |
| 1 to 7 | middle, 3.70 to 4.05 V |
| 1 to 0 | late, 4.05 V or more |

**Fn+V** shows the measured voltage digit by digit: three white keys with the LEDs off, then three amber keys
with the lighting on.

## Why

The keyboard is discontinued and its official site and driver downloads appear to be gone. The only
battery cue it ever had is an Fn key that flashes when the charge is already low.

## What we did

1. **Identified the hardware** from photos of the board: a Sonix SN32F248B microcontroller (sold as
   HFD2201KBA) and a CYW20730 Bluetooth module.
2. **Disassembled the stock V1.10 firmware** and mapped the key handling, LED buffers, Fn blink and the
   messages between the two chips. The Bluetooth module only reports "low", "recovered" and "shut down".
3. **Asked the module for a battery level.** It never answered the two known queries. A diagnostic build
   that typed out the received bytes showed the link itself worked.
4. **Measured the voltage another way.** The microcontroller's supply follows the battery, and it can
   compare that supply with its internal 2 V reference. No soldering is needed.
5. **Drew the gauge.** The first version flashed by too fast, so it now fills key by key, holds, and
   fades back to the normal lighting.
6. **Fixed a colour that changed with the lighting effect.** A bright effect pulled the voltage down by 0.10 V.
   The LEDs now go off for a moment while measuring, and the reading stayed the same with two effects.
7. **Set the limits from real use.** We logged the voltage over two days on battery, down to 3.56 V, and through
   the end of a charge, where it levelled off at 4.10 V.
8. **Added the charging bar.** The stock firmware already flashes the Space bar when the cable goes in or out, so
   the gauge reads the same signal.
9. **Tested it** by running the stock and patched firmware side by side in an emulator, then flashed it to
   a real keyboard.

The patch adds 1328 bytes in unused flash and changes 14 bytes of the original firmware.

## Status

Finished, and working on one keyboard with firmware V1.10. The bar, the charging bar and Fn+V are confirmed on it.
Amber and red were seen there with earlier limits; the exact points where the current limits change were only
tested in the emulator.

Good to know:

- The limits come from one keyboard and are approximate. The battery was never run below 3.56 V, and the Fn key
  never flashed during the test.
- The bar cannot tell when the battery is full. While charging, Fn+V staying at its highest value (about 4.10 V
  here) means it is full or very close.
- The charger raises the voltage, so charging has its own steps. A battery at about 3.75 to 3.90 V can drop from ten keys to
  seven when the cable goes in. No charge is lost.
- Fn+B and Fn+V only work in wireless mode (switch ON).
- Going back to the stock firmware has not been tested.

**Flash at your own risk.** A bad flash can leave the keyboard unusable, and flashing erases its saved
lighting and key settings. Only V1.10 is supported.

## Build and flash

See [firmware/README.md](firmware/README.md) for the technical notes, build steps and flashing steps.
Drevo's firmware is not included, because it is their copyright. The build script checks that you
supply the right file.

This project is not affiliated with Drevo.

## License

[MIT](LICENSE). It covers the code in this repository, not Drevo's firmware.
