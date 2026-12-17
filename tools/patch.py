"""Code patches to main.dol, assembled from patch/*.s with devkitPPC (DEVKITPPC, default /opt/devkitpro/devkitPPC).

Each patch: the source, where its code goes (an unused function), the symbols it calls, and the hooks
(address -> branch to the code)."""

import os
import struct
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(os.environ.get("DEVKITPPC", "/opt/devkitpro/devkitPPC"), "bin")

PATCHES = [
    {
        "src": "wordwrap.s",
        # correctAnswerDumpText__Q44core5scene8question16PartSceneManagerCFv: debug dump, never called (0xb70 bytes)
        "at": 0x80346E38,
        "room": 0xB70,
        "syms": {"GetPrev": 0x800DE2D8, "Rollback": 0x804BCED8, "LoopTest": 0x804BBC4C},
        # PunctuationLineWidth: "b 0x804bbc4c" into its loop
        "hooks": {0x804BB898: 0x480003B4},
    },
]


def assemble(p):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(
            [f"{BIN}/powerpc-eabi-as", "-mregnames", "-o", f"{d}/a.o", os.path.join(ROOT, "patch", p["src"])],
            check=True,
        )
        syms = [a for k, v in p["syms"].items() for a in ("--defsym", f"{k}={v:#x}")]
        subprocess.run(
            [f"{BIN}/powerpc-eabi-ld", f"-Ttext={p['at']:#x}", "-e", "_start", *syms, "-o", f"{d}/a.elf", f"{d}/a.o"],
            check=True,
        )
        subprocess.run([f"{BIN}/powerpc-eabi-objcopy", "-O", "binary", f"{d}/a.elf", f"{d}/a.bin"], check=True)
        code = open(f"{d}/a.bin", "rb").read()
    assert len(code) <= p["room"], f"{p['src']} is {len(code)} bytes, room for {p['room']}"
    return code


def apply(dol):
    """main.dol with every patch in."""
    dol = bytearray(dol)
    secs = [
        (o, a, s)
        for o, a, s in zip(
            struct.unpack_from(">18I", dol, 0),
            struct.unpack_from(">18I", dol, 72),
            struct.unpack_from(">18I", dol, 144),
        )
        if s
    ]

    def off(addr):
        return next(o + addr - a for o, a, s in secs if a <= addr < a + s)

    for p in PATCHES:
        code = assemble(p)
        dol[off(p["at"]) : off(p["at"]) + len(code)] = code
        for addr, old in p["hooks"].items():
            assert struct.unpack_from(">I", dol, off(addr))[0] == old, f"unexpected code at {addr:#x}"
            struct.pack_into(">I", dol, off(addr), 0x48000000 | ((p["at"] - addr) & 0x3FFFFFC))
    return bytes(dol)
