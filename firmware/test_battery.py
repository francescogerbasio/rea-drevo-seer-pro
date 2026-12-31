"""Emulate stock and patched firmware. Usage: python test_battery.py  (needs unicorn too)"""
import random
from unicorn import *
from unicorn.arm_const import *
from build import build

STOCK, NEW, _ = build()
RAM, STOP, SP = 0x20000000, 0x1FFF0000, 0x20001500
OURS = range(0x15B0, 0x18FE)


class Mcu:
    def __init__(self, mem, seed=None):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.mem_map(0, 0x10000); u.mem_map(RAM, 0x2000); u.mem_map(STOP, 0x1000)
        u.mem_map(0x40000000, 0x80000); u.mem_map(0xE000E000, 0x1000)
        u.mem_write(0, bytes(mem.get(i, 0xFF) for i in range(0x10000)))
        if seed is not None:
            u.mem_write(RAM, random.Random(seed).randbytes(0x26C) + bytes(0x1D94))
        # SPI FIFO reset bits self-clear on hardware
        u.hook_add(UC_HOOK_MEM_READ, lambda u, t, a, n, v, d: u.mem_write(a, (int.from_bytes(u.mem_read(a, 4), "little") & ~0xC0).to_bytes(4, "little")),
                   begin=0x4001C000, end=0x4001C003)

    def run(self, start, stop=STOP):
        self.u.reg_write(UC_ARM_REG_SP, SP); self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.u.emu_start(start | 1, stop, count=2000000)
        assert self.u.reg_read(UC_ARM_REG_PC) == stop, hex(self.u.reg_read(UC_ARM_REG_PC))

    def set(self, a, *b): self.u.mem_write(a, bytes(b))
    def get(self, a, n=1): return bytes(self.u.mem_read(a, n))
    def ram(self): return bytes(v for i, v in enumerate(self.get(RAM, 0x1400) + self.get(0x200015A8, 0x100)) if i - 0x1400 + 0x15A8 not in OURS)

    def key(self, code, fn, down):
        self.set(0x2000013A, code); self.set(0x2000014C, fn); self.set(0x2000014D, down); self.run(0x371E)

    def rx(self, *frame):
        self.set(0x2000039A, *[x for b in frame for x in (b, 0)])
        self.set(0x200001CC, len(frame)); self.set(0x200001D0, 1); self.run(0x4C7A)

    def leds(self):
        self.run(0xE0A8, 0xE0B2)
        return self.row()

    def row(self):
        rgb = [self.get(b + 0x16 * 2, 20)[::2] for b in (0x20000968, 0x20000A64, 0x20000B60)]
        return [tuple(c[i] for c in rgb) for i in range(10)]


LEDS, LIGHTS = 0x20000968, bytes(range(1, 253)) * 3  # all colour buffers, and a pattern with every LED on


def pressed(volts, last=0, code=5, lit=None, cable=0, low=0):
    """Fn+B (or `code`) in wireless mode with the supply at `volts`, or at `lit` while any LED is on.
    None = the ADC never answers. `last` = keys lit last time.
    `cable` = USB cable in, `low` = the module reported a low battery."""
    m, busy, m.starts, m.dark = Mcu(NEW), [], 0, []
    m.set(0x4005E000, 0x0F, 0x10, 0, 1); m.set(0x200001E4, 1); m.set(0x200001D3, 1); m.set(0x200015B4, last); m.set(LEDS, *LIGHTS)
    m.set(0x2000015C, 1 | cable << 1); m.set(0x200001E0, low)
    def write(u, t, a, n, v, d):  # a result needs clock on, ADC already enabled, then start
        if v & 0x40:
            assert u.mem_read(0x4005E001, 1)[0] & 8 and int.from_bytes(u.mem_read(0x40026000, 4), "little") & ~0x20 == v & ~0x60 == 0x18D90
            m.starts += 1; busy.append(1); m.dark.append(not any(m.get(LEDS, len(LIGHTS))))
    def read(u, t, a, n, v, d):
        if busy and volts and u.mem_read(0x40026000, 1)[0] & 0x40:
            busy.clear(); u.mem_write(0x40026004, int(2 * 4096 / (lit if lit and not m.dark[-1] else volts)).to_bytes(4, "little"))
            u.mem_write(0x40026000, bytes([u.mem_read(0x40026000, 1)[0] & ~0x40 | 0x20]))
    m.u.hook_add(UC_HOOK_MEM_WRITE, write, None, 0x40026000, 0x40026003)
    m.u.hook_add(UC_HOOK_MEM_READ, read, None, 0x40026000, 0x40026003)
    m.key(code, 1, 1)
    return m


def test_fn_b_measures_and_drops_key():
    m = pressed(3.81)
    assert m.starts == 32
    assert m.get(0x40026000, 4) == bytes(4) and m.get(0x4005E000, 4) == b"\x0f\x10\0\1"  # ADC off again
    assert m.get(0x2000013A) == b"\0" and m.get(0x2000015E) == b"\0" and m.get(0x20000163, 8) == bytes(8)
    assert m.get(0x200001C4) == b"\0"  # no radio command


def test_wired_mode_matches_stock():
    old, new = Mcu(STOCK), Mcu(NEW)
    for code in (0x19, 5):
        for m in (old, new): m.set(0x200001E4, 0); m.key(code, 1, 1)
        assert new.ram() == old.ram()
    assert new.get(0x200001C4) == b"\0" and new.leds() == [(0, 0, 0)] * 10


def at(m, age, bg=0):
    """Number-row colours `age` ticks after the key press, over a flat stock colour."""
    m.set(0x200015B0, *(0xBA770000 | 1750 - age).to_bytes(4, "little"))
    m.set(0x200015B8, *[bg, 0] * 30); m.run(0xE0AE, 0xE0B2)
    return m.row()


def test_gauge():
    off, red, amber, green, blue = (8, 8, 8), (255, 0, 0), (255, 0x60, 0), (0, 255, 0), (0, 0, 255)
    for volts, want in ((4.2, [green] * 10), (3.76, [green] * 10), (3.74, [amber] * 7 + [off] * 3), (3.56, [amber] * 7 + [off] * 3),
                        (3.54, [red] * 3 + [off] * 7), (3.2, [red] * 3 + [off] * 7), (None, [blue] + [off] * 9)):
        m = pressed(volts)
        assert at(m, 1024) == want, (volts, m.row())  # held, breathing at its peak
        m.set(0x200015B0, *(0xBA770000 | 1750).to_bytes(4, "little"))
        for _ in range(1750): m.run(0x06F0, 0x06F4)
        assert m.get(0x200015B0, 4) == b"\0\0\x77\xba"
        m.leds(); assert m.row() == [(0, 0, 0)] * 10  # expired: stock colours again


def test_leds_are_off_while_measuring():
    """The backlight must not change the reading, and must come back exactly as it was."""
    for volts in (3.81, None):
        m = pressed(volts)
        assert m.dark and all(m.dark) and m.get(LEDS, len(LIGHTS)) == LIGHTS
    for lit in (0, 1):  # the stock scan powers a row only if a colour in it is not zero
        m = Mcu(NEW); m.set(LEDS, *[lit, 0] * 378); on = 0
        for phase in range(18):
            m.set(0x20000262, phase); m.set(0x40048024, 0, 0, 0, 0); m.set(0x4004A024, 0, 0, 0, 0); m.run(0x57C6)
            on += any(m.get(0x40048024, 4) + m.get(0x4004A024, 4) + m.get(0x40044024, 4) + m.get(0x40046024, 4))
        assert on == 0 if not lit else on > 0, (lit, on)


def test_press_while_showing_does_not_measure():
    m = pressed(3.70); n = m.starts; m.set(0x200015B0, *(0xBA770000 | 1300).to_bytes(4, "little"))
    m.key(5, 1, 1)
    assert m.starts == n and m.get(0x200015B4) == b"\x07"


V, VOLT_TICKS = 0x19, 2734


def shown(m):
    """The digits the number row blinks, as (key label, colour), with a dark gap needed between them."""
    out, was = [], None
    for age in range(0, VOLT_TICKS, 10):
        m.set(0x200015B0, *(0xBA770000 | VOLT_TICKS - age).to_bytes(4, "little")); m.run(0xE0AE, 0xE0B2)
        on = [("1234567890"[i], c) for i, c in enumerate(m.row()) if max(c) == 255]
        assert len(on) < 2, on
        if on and on[0] != was: out.append(on[0])
        was = on[0] if on else None
    return out


def test_fn_v_shows_the_voltage():
    white, amber = (255, 255, 255), (255, 0x60, 0)
    for dark, lit, want in ((3.87, 3.79, "387379"), (4.0, 3.99, "400399"), (3.33, 3.33, "333333"), (4.2, 4.1, "420410")):
        m = pressed(dark, 7, V, lit)
        assert m.starts == 64 and m.dark == [False] * 32 + [True] * 32
        assert m.get(LEDS, len(LIGHTS)) == LIGHTS and m.get(0x200015B4) == b"\x07"  # lights back, level kept
        assert m.get(0x2000013A) == b"\0" and m.get(0x2000015E) == b"\0" and m.get(0x20000163, 8) == bytes(8)  # no v typed
        assert m.get(0x200015B0, 4) == (0xBA770000 | VOLT_TICKS).to_bytes(4, "little")
        got = shown(m)
        assert "".join(k for k, _ in got) == want and [c for _, c in got] == [white] * 3 + [amber] * 3, (dark, lit, got)
    m = pressed(None, 7, V)  # failed: one blue key, as for Fn+B
    assert at(m, 1024)[0] == (0, 0, 255) and m.get(LEDS, len(LIGHTS))[44:64] != bytes(20)


def test_switching_between_bar_and_voltage():
    m = pressed(3.87, 0, V); m.key(V, 1, 1)
    assert m.starts == 64  # already showing: no new measurement
    m.key(5, 1, 1)
    assert m.starts == 96 and at(m, 1024) == [(0, 255, 0)] * 10
    m.key(V, 1, 1)
    assert m.starts == 160 and "".join(k for k, _ in shown(m)) == "387387"
    m.set(0x200015B0, *(0xBA770000 | VOLT_TICKS).to_bytes(4, "little"))
    for _ in range(VOLT_TICKS): m.run(0x06F0, 0x06F4)
    assert m.get(0x200015B0, 4) == b"\0\0\x77\xba"


def test_level_does_not_flicker():
    """After amber or red, going back up needs a clearly higher voltage; going down does not."""
    for last, volts, want in ((7, 3.76, 7), (7, 3.80, 7), (7, 3.82, 10), (7, 3.54, 3),
                              (3, 3.56, 3), (3, 3.60, 3), (3, 3.62, 7), (3, 3.80, 7), (3, 3.82, 10),
                              (10, 3.76, 10), (10, 3.74, 7), (10, 3.54, 3),
                              (0xA5, 3.76, 10), (0xA5, 3.74, 7), (0xA5, 3.56, 7)):  # power-on garbage
        assert pressed(volts, last).get(0x200015B4) == bytes([want]), (last, volts)
    assert pressed(None, 7).get(0x200015B4) == b"\0"


def test_low_battery_message_shows_red():
    """While the module reports a low battery (Fn flashing), the bar is red at any voltage."""
    for volts in (3.5, 3.7, 4.1): assert pressed(volts, 10, low=1).get(0x200015B4) == b"\x03", volts
    assert pressed(None, 10, low=1).get(0x200015B4) == b"\0"


def test_charging():
    off, green = (8, 8, 8), (0, 255, 0)
    for volts, keys in ((3.5, 3), (3.89, 3), (3.91, 7), (4.07, 7), (4.09, 10), (4.2, 10)):
        for low in (0, 1):
            m = pressed(volts, 3, cable=1, low=low)
            bright, dim = at(m, 1024), at(m, 1024 - 256)
            assert bright == [green] * keys + [off] * (10 - keys), (volts, bright)
            assert dim[:keys - 1] == [green] * (keys - 1) and dim[keys - 1][1] < 140, (volts, dim)  # only the last key pulses
    assert at(pressed(None, 3, cable=1), 1024)[0] == (0, 0, 255)
    m = pressed(4.1, 3, cable=1); m.set(0x2000015C, 1); m.set(0x200015B0, 0, 0, 0, 0); m.key(5, 1, 1)
    assert m.get(0x200015B4) == b"\x0a"  # unplugged: back to the normal levels
    assert m.starts == 64 and at(m, 1024 - 256) == [green] * 10  # steady
    m = pressed(4.1, 7, V, cable=1); assert "".join(k for k, _ in shown(m)) == "410410"  # Fn+V unchanged
    for t, want in ((726, 1238), (300, 812)):  # pressing again near the end holds without a jump
        m = pressed(3.95, cable=1); m.set(0x200015B0, *(0xBA770000 | t).to_bytes(4, "little")); m.key(5, 1, 1)
        assert m.get(0x200015B0, 4) == (0xBA770000 | want).to_bytes(4, "little"), t
    m = pressed(3.95, cable=1); assert at(m, 1750 - 300) == at(m, 1750 - 812)
    frames = [at(m, a, 200) for a in range(1750)]
    assert max(abs(x - y) for f, g in zip(frames, frames[1:]) for k, l in zip(f, g) for x, y in zip(k, l)) <= 12


def test_cable_input():
    """The stock code debounces P2.15 (low = cable in) into bit 1 of 0x2000015c, which the gauge reads."""
    m = Mcu(NEW); m.set(0x200001E4, 1)
    for high in (0, 1, 0):
        m.set(0x40048001, high << 7)
        for _ in range(12): m.run(0x1E4C)
        assert m.get(0x2000015C) == bytes([1 if high else 3])


def test_animation():
    m = pressed(4.0)
    assert at(m, 0, 200) == [(200,) * 3] * 10 and all(199 <= c <= 200 for k in at(m, 1749, 200) for c in k)  # starts and ends on the stock lighting
    lit = [sum(g > 100 for _, g, _ in at(m, a)) for a in range(0, 600, 8)]
    assert lit == sorted(lit) and set(lit) == set(range(11))  # one key after another
    frames = [at(m, a, 200) for a in range(1750)]
    step = max(abs(x - y) for f, g in zip(frames, frames[1:]) for k, l in zip(f, g) for x, y in zip(k, l))
    assert step <= 12, step  # no jumps within 2 ms
    for t, want in ((1700, 1700), (1300, 1300), (727, 727), (726, 1238), (300, 812), (100, 612)):  # pressed again
        m.set(0x200015B0, *(0xBA770000 | t).to_bytes(4, "little")); m.key(5, 1, 1)
        assert m.get(0x200015B0, 4) == (0xBA770000 | want).to_bytes(4, "little"), t
    m = pressed(3.5)
    assert at(m, 1750 - 300) == at(m, 1750 - 812)  # breathing carries on where it was


def test_same_as_stock_otherwise():
    for seed in range(3):
        for code in range(256):
            for fn in (0, 1):
                for down in (0, 1):
                    if (code, fn, down) == (5, 1, 1): continue
                    a, b = Mcu(STOCK, seed), Mcu(NEW, seed)
                    ra, rb = attempt(a, code, fn, down), attempt(b, code, fn, down)
                    assert ra == rb and a.ram() == b.ram(), (seed, hex(code), fn, down)
                    SEEN[ra] = SEEN.get(ra, 0) + 1
    for f in [(0xB1, x) for x in range(256)] + [(0xB6, g, x) for g in (0x51, 0x5A) for x in range(256)]:
        a, b = Mcu(STOCK), Mcu(NEW); a.rx(*f); b.rx(*f)
        assert a.ram() == b.ram(), f
    for seed in range(200):
        a, b = Mcu(STOCK, seed), Mcu(NEW, seed)
        for m in (a, b): m.run(0xE0A8, 0xE0B2); m.run(0x06F0, 0x06F4)
        assert a.ram() == b.ram(), seed


SEEN = {}


def attempt(m, *k):
    try: m.key(*k); return "ok"
    except (UcError, AssertionError) as e: return "stopped " + str(e)


if __name__ == "__main__":
    for f in (test_fn_b_measures_and_drops_key, test_wired_mode_matches_stock, test_gauge, test_leds_are_off_while_measuring, test_press_while_showing_does_not_measure,
              test_fn_v_shows_the_voltage, test_switching_between_bar_and_voltage, test_level_does_not_flicker,
              test_low_battery_message_shows_red, test_charging, test_cable_input, test_animation, test_same_as_stock_otherwise):
        f(); print("ok", f.__name__)
    print("key comparisons:", SEEN)
