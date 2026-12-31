# Drevo Seer PRO battery gauge

Patch for stock MCU firmware V1.10. **Fn+B** in wireless mode measures the battery voltage and shows
a rough level on the number row: the bar fills key by key, holds, then fades back to the normal lighting (3.5 seconds in all). It works with any connected device.

| Keys lit | Measured supply |
| --- | --- |
| 1 to 0, green | 3.75 V or more |
| 1 to 7, amber | 3.55 to 3.75 V |
| 1 to 3, red, breathing | below 3.55 V, or the module reports a low battery (Fn flashing) |
| 1, blue | the measurement failed |

With the USB cable in, the bar is green, its last lit key pulses, and the charger-raised voltage has its own steps:
3 keys below 3.70 V, 7 keys to 4.05 V, 10 keys above. Ten keys means late in the charge, not full.

**Fn+V** in wireless mode shows the voltage itself, one digit at a time on the number row (`3`, `8`, `7` = 3.87 V):
three white digits measured with the LEDs off, then three amber ones measured with the lighting on. On the
keyboard, a brighter effect moved the amber value from 3.87 to 3.77 V while the white one stayed at 3.87 V.

- The limits come from one keyboard's white Fn+V readings: 4.10 V after a charge, and still no low-battery warning at 3.56 V.
  The steps in between are estimates, and so are the charging steps.
- The LEDs go off for about 12 ms while measuring, so the lighting effect's load does not change the reading.
- After amber or red, going back up a level needs 0.06 V more than the limit, so the colour does not
  flicker near a limit. After a short charge it can therefore stay a level low.
- In wireless mode Fn+B no longer types `b`, and Fn+V no longer types `v`. Wired mode is unchanged.

The other number-row keys show a faint white track. Pressing Fn+B again near the end holds the bar for about one more second.

Status: flashed and working on one V1.10 keyboard since 2026-12-28, animation included. Green, amber, red
and Fn+V are confirmed on hardware with the earlier limits (3.85 and 3.70 V). The final build,
with the charging bar, is confirmed too; the change points of its limits were only tested in the emulator.

## How it measures

The MCU has an internal ADC channel (AIN16) that reads a 2 V reference against its own supply, so
`supply = 2 V * 4096 / reading`. No wiring is needed. Readings typed out by a diagnostic build:

| Condition | 2 V reference | 3 V reference |
| --- | --- | --- |
| On battery | 3.81 V | 3.81 V |
| Cable in, switch ON | 3.98 V | 3.96 V |

A regulated supply would have stayed at about 3.3 V. The 2 V reference has a 2% tolerance, so the voltage can be off by about 0.08 V.

## Hardware (read from the board photos)

- MCU: HFD2201KBA, a rebranded Sonix SN32F248B (Cortex-M0, 64 KB flash, 8 KB RAM)
- Bluetooth: CYW20730 module with a 24C256 EEPROM, on SPI0. P0.0 is the MCU request line, P0.1 the module's.
- The stock MCU firmware never uses the ADC. The module measures the battery and only reports low, recovered and shutdown.

## Drawing

- One tick is 2 ms: SysTick reloads at 24000 on a 48 MHz clock, and the hook runs on every fourth interrupt.
- The lighting effect's speed sets how often the stock code renders, so the gauge draws on every main-loop pass instead.
- The LED interrupt loads one of 18 phases every 128 us. The stock render waits for a phase well before the
  number row, so stock colours are not shown between the render and the gauge.

## Protocol

Observed in the stock firmware:

- Module to MCU: `B6 5A 06` low battery (starts the Fn blink), `B6 5A 0A` recovered, `B6 5A 07` shut down
- MCU to module: `A6 51 81..85` profile, `A6 51 89` pair, `A6 51 70` reset pairing, `A6 58 01` USB mode

Tried on this keyboard, no reply: `A6 51 61` and `A6 51 66`, the battery queries in SonixQMK's ITON
driver and [k6qmk](https://github.com/OnFireByte/k6qmk). The same test did record `B1 02` / `B1 00` (Caps Lock),
so the receive path worked.

## Stock firmware map

| Address | Use |
| --- | --- |
| `0x200001e0` / `0x20000246` bit `0x40` | low-battery flag / Fn blink phase |
| `0x20000968`, `0x20000a64`, `0x20000b60` | LED buffers, one u16 per LED (R, G, B; green and blue confirmed on hardware) |
| LED `0x16..0x1f`, `0x6f`, `0x76` | keys 1 to 0, Space, Fn |
| `0x2000015c` bit 1 | input P2.15, low = cable in; Space blinks 3 times on plug-in, 5 on unplug (confirmed). Charger status or USB power: unknown |
| `0x7000`, `0x8000` | settings pages in flash |
| `0xe69c..0xfffb` | unused flash; the patch is at `0xe800` |

## Build and test

Put the stock files in `stock/` (not committed, Drevo's copyright). They come from
<https://github.com/MingyaoLiu/Drevo_Seer_Pro>. `build.py` checks the SHA-256.

    uv venv && uv pip install pyelftools unicorn
    .venv/bin/python build.py
    .venv/bin/python test_battery.py

## Flash (macOS, switch OFF, USB cable)

Uses [SonixFlasherC](https://github.com/SonixQMK/SonixFlasherC) (commit `e6ba5db`, needs `libusb`).
This erases the settings stored in the MCU. The keyboard does not type while in the bootloader.
macOS kept showing the normal USB ID (`05ac/024f`) in the bootloader, so use it for both commands;
if it re-appears as `0c45/7040`, use that instead.

    sonixflasher -v 05ac/024f -i -r hfd              # enter bootloader, identify chip, no write
    sonixflasher -v 05ac/024f -f build/seer-pro-battery.bin

To go back to stock, flash a 64 KB `.bin` of the stock hex (gaps filled with `0xFF`) the same way. This has not been tested.
