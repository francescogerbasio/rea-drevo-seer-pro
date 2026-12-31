# Drevo Seer PRO battery gauge

A firmware patch that makes the Drevo Seer PRO wireless keyboard show its battery level on its own LEDs.
Press **Fn+B** in wireless mode and the number row fills up like a bar. No app or driver is needed, so
it works with whatever device the keyboard is connected to.

| Keys lit | Meaning |
| --- | --- |
| 1 to 0, green | 3.75 V or more |
| 1 to 7, amber | 3.55 to 3.75 V |
| 1 to 3, red, breathing | below 3.55 V, or the Fn key is flashing |
| 3, 7 or 10 keys, green, last one pulsing | cable in: early, middle or late in the charge |
| 1, blue | the measurement failed |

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
7. **Tested it** by running the stock and patched firmware side by side in an emulator, then flashed it to
   a real keyboard.

The patch adds 1328 bytes in unused flash and changes 14 bytes of the original firmware.

## Status

Working on one keyboard with firmware V1.10.

- Green, amber, red, the animation and Fn+V are confirmed on the keyboard with earlier limits (3.85 and 3.70 V).
- The charging bar is confirmed on the keyboard too. The change points of the current limits are only tested in the
  emulator so far.
- The limits come from one keyboard: it read 4.10 V after a charge and still gave no low-battery warning at
  3.56 V. The steps in between are estimates.
- The charging bar shows a rough stage. It cannot tell when the battery is full.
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
