# Drevo Seer PRO battery gauge

A firmware patch that makes the Drevo Seer PRO wireless keyboard show its battery level on its own LEDs.
Press **Fn+B** in wireless mode and the number row fills up like a bar. No app or driver is needed, so
it works with whatever device the keyboard is connected to.

| Keys lit | Meaning |
| --- | --- |
| 1 to 0, green | 3.85 V or more |
| 1 to 7, amber | 3.65 to 3.85 V |
| 1 to 3, red, breathing | below 3.65 V |
| 1, blue | the measurement failed |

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
6. **Stopped the colour flickering.** Near a limit it could jump from amber back to green, so going back
   up a level now needs a clearly higher voltage.
7. **Tested it** by running the stock and patched firmware side by side in an emulator, then flashed it to
   a real keyboard.

The patch adds 788 bytes in unused flash and changes 15 bytes of the original firmware.

## Status

Working on one keyboard with firmware V1.10.

- Green, amber and the animation are confirmed on the keyboard. Red is only tested in the emulator.
- The voltage limits are estimates, not calibrated on a full discharge.
- With the cable in, the gauge reads high.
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
