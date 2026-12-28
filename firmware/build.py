"""Patch stock V1.10 with battery.c. Usage: python build.py  (needs clang, pyelftools)"""
import hashlib, pathlib, struct, subprocess
from elftools.elf.elffile import ELFFile

HERE = pathlib.Path(__file__).parent
STOCK = HERE / "stock/SN32F240B_32.hex"
SHA = "f33a5b98306ffd2ec7374a609e778939bfcfcada4c61c716bbcae2e9756708f5"
BASE = 0xE800  # unused flash; stock code ends at 0xe69c
# address: (stock bytes expected there, hook)
HOOKS = {0x3720: ("hook_key", None),
         0xE0A8: ("hook_render", 0xA59E), 0xE0AE: ("hook_draw", 0xA546), 0x06F0: ("hook_tick", 0xE504)}


def read_hex(path):
    mem, base = {}, 0
    for line in path.read_text().split():
        b = bytes.fromhex(line[1:])
        assert sum(b) & 0xFF == 0, line
        if b[3] == 4: base = int.from_bytes(b[4:6], "big") << 16
        if b[3] == 0:
            for i in range(b[0]): mem[base + (b[1] << 8 | b[2]) + i] = b[4 + i]
    return mem


def write_hex(mem, path):
    rec = lambda a, t, d: (lambda b: ":" + (b + bytes([-sum(b) & 0xFF])).hex().upper())(bytes([len(d), a >> 8, a & 0xFF, t]) + d)
    out = [rec(0, 4, b"\0\0")]
    for a in range(0, 0x10000, 16):
        i = a
        while i < a + 16:
            j = i
            while j < a + 16 and j in mem: j += 1
            if j > i: out.append(rec(i, 0, bytes(mem[k] for k in range(i, j))))
            i = j + 1
    path.write_text("\n".join(out + [":00000001FF"]) + "\n")


def bl(src, dst):
    o = dst - src - 4
    s, i1, i2 = (o >> 24) & 1, (o >> 23) & 1, (o >> 22) & 1
    return struct.pack("<HH", 0xF000 | s << 10 | (o >> 12) & 0x3FF,
                       0xD000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | (o >> 1) & 0x7FF)


def build():
    assert hashlib.sha256(STOCK.read_bytes()).hexdigest() == SHA, "not the stock V1.10 image"
    mem = read_hex(STOCK)
    out = HERE / "build"; out.mkdir(exist_ok=True)
    subprocess.run(["clang", "-target", "thumbv6m-none-eabi", "-Os", "-ffreestanding", "-fno-jump-tables",
                    "-Wall", "-Werror", "-c", HERE / "battery.c", "-o", out / "battery.o"], check=True)
    elf = ELFFile(open(out / "battery.o", "rb"))
    assert not any(s.name in (".rel.text", ".rodata", ".data", ".bss") and s["sh_size"] for s in elf.iter_sections()), "needs linking"
    code = elf.get_section_by_name(".text").data()
    sym = {s.name: s["st_value"] & ~1 for s in elf.get_section_by_name(".symtab").iter_symbols()}
    assert not any(a in mem for a in range(BASE, BASE + len(code))), "flash in use"
    get = lambda a, n: bytes(mem[a + i] for i in range(n))
    put = lambda a, d: mem.update({a + i: v for i, v in enumerate(d)})
    for a, (hook, called) in HOOKS.items():
        if called: assert get(a, 4) == bl(a, called), hex(a)
        else: assert get(a + 1, 1)[0] == 0x48 and get(a + 2, 2) in (b"\x00\x78", b"\x00\x68"), hex(a)  # ldr r0,=x ; ldr(b) r0,[r0]
        put(a, bl(a, BASE + sym[hook]))
    put(BASE, code)
    write_hex(mem, out / "seer-pro-battery.hex")
    assert read_hex(out / "seer-pro-battery.hex") == mem
    (out / "seer-pro-battery.bin").write_bytes(bytes(mem.get(i, 0xFF) for i in range(0x10000)))
    return read_hex(STOCK), mem, len(code)


if __name__ == "__main__":
    stock, new, n = build()
    print(f"{n} bytes of new code at {BASE:#x}; {sum(stock.get(a) != v for a, v in new.items() if a < BASE)} stock bytes changed")
