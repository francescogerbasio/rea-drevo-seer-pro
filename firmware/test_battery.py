"""Emulate stock and patched firmware. Usage: python test_battery.py  (needs unicorn too)"""
import random
from unicorn import *
from unicorn.arm_const import *
from build import build

STOCK, NEW, _ = build()
RAM, STOP, SP = 0x20000000, 0x1FFF0000, 0x20001500
OURS = range(0x15B0, 0x15F4)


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


def pressed(volts, last=0):
    """Fn+B in wireless mode with the supply at `volts`; None = the ADC never answers. `last` = keys lit last time."""
    m, busy, m.starts = Mcu(NEW), [], 0
    m.set(0x4005E000, 0x0F, 0x10, 0, 1); m.set(0x200001E4, 1); m.set(0x200001D3, 1); m.set(0x200015B4, last)
    def write(u, t, a, n, v, d):  # a result needs clock on, ADC already enabled, then start
        if v & 0x40:
            assert u.mem_read(0x4005E001, 1)[0] & 8 and int.from_bytes(u.mem_read(0x40026000, 4), "little") & ~0x20 == v & ~0x60 == 0x18D90
            m.starts += 1; busy.append(1)
    def read(u, t, a, n, v, d):
        if busy and volts and u.mem_read(0x40026000, 1)[0] & 0x40:
            busy.clear(); u.mem_write(0x40026004, int(2 * 4096 / volts).to_bytes(4, "little"))
            u.mem_write(0x40026000, bytes([u.mem_read(0x40026000, 1)[0] & ~0x40 | 0x20]))
    m.u.hook_add(UC_HOOK_MEM_WRITE, write, None, 0x40026000, 0x40026003)
    m.u.hook_add(UC_HOOK_MEM_READ, read, None, 0x40026000, 0x40026003)
    m.key(5, 1, 1)
    return m


def test_fn_b_measures_and_drops_key():
    m = pressed(3.81)
    assert m.starts == 64
    assert m.get(0x40026000, 4) == bytes(4) and m.get(0x4005E000, 4) == b"\x0f\x10\0\1"  # ADC off again
    assert m.get(0x2000013A) == b"\0" and m.get(0x2000015E) == b"\0" and m.get(0x20000163, 8) == bytes(8)
    assert m.get(0x200001C4) == b"\0"  # no radio command


def test_wired_mode_matches_stock():
    old, new = Mcu(STOCK), Mcu(NEW)
    for m in (old, new): m.set(0x200001E4, 0); m.key(5, 1, 1)
    assert new.ram() == old.ram()
    assert new.get(0x200001C4) == b"\0" and new.leds() == [(0, 0, 0)] * 10


def at(m, age, bg=0):
    """Number-row colours `age` ticks after the key press, over a flat stock colour."""
    m.set(0x200015B0, *(0xBA770000 | 1750 - age).to_bytes(4, "little"))
    m.set(0x200015B8, *[bg, 0] * 30); m.run(0xE0AE, 0xE0B2)
    return m.row()


def test_gauge():
    off, red, amber, green, blue = (8, 8, 8), (255, 0, 0), (255, 0x60, 0), (0, 255, 0), (0, 0, 255)
    for volts, want in ((4.2, [green] * 10), (3.86, [green] * 10), (3.84, [amber] * 7 + [off] * 3), (3.66, [amber] * 7 + [off] * 3),
                        (3.64, [red] * 3 + [off] * 7), (3.2, [red] * 3 + [off] * 7), (None, [blue] + [off] * 9)):
        m = pressed(volts)
        assert at(m, 1024) == want, (volts, m.row())  # held, breathing at its peak
        m.set(0x200015B0, *(0xBA770000 | 1750).to_bytes(4, "little"))
        for _ in range(1750): m.run(0x06F0, 0x06F4)
        assert m.get(0x200015B0, 4) == b"\0\0\x77\xba"
        m.leds(); assert m.row() == [(0, 0, 0)] * 10  # expired: stock colours again


def test_level_does_not_flicker():
    """After amber or red, going back up needs a clearly higher voltage; going down does not."""
    for last, volts, want in ((7, 3.86, 7), (7, 3.90, 7), (7, 3.92, 10), (7, 3.64, 3),
                              (3, 3.66, 3), (3, 3.70, 3), (3, 3.72, 7), (3, 3.90, 7), (3, 3.92, 10),
                              (10, 3.86, 10), (10, 3.84, 7), (10, 3.64, 3),
                              (0xA5, 3.86, 10), (0xA5, 3.84, 7), (0xA5, 3.66, 7)):  # power-on garbage
        assert pressed(volts, last).get(0x200015B4) == bytes([want]), (last, volts)
    assert pressed(None, 7).get(0x200015B4) == b"\0"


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
    for f in (test_fn_b_measures_and_drops_key, test_wired_mode_matches_stock, test_gauge, test_level_does_not_flicker, test_animation, test_same_as_stock_otherwise):
        f(); print("ok", f.__name__)
    print("key comparisons:", SEEN)
