"""HDPK records (question/Qdb.dat entries and the other question/*.dat files): read and rebuild.

Layout, big endian. D = start of HDPK + 0x20; every pointer is an offset from D.
    0x00  "HDPK001B"
    0x08  u32 size of the HDPK          0x0c  u32 offset of the pointer table (from D)
    0x10  u32 pointer count              0x14  u32 key count     0x18  u32 key name bytes   0x1c  0
    D     cells (u32 values, counts, pointers) and NUL-terminated Shift-JIS strings
    pointer table: u32 offset of each cell that holds a pointer
    key table: (u32 cell offset, u32 name offset) per key, then the NUL-terminated key names
"""

import struct

MAGIC = b"HDPK001B"


class Hdpk:
    def __init__(self, blob):
        assert blob[:8] == MAGIC, blob[:8]
        size, ptab, nptr, nkey, nnames, _ = struct.unpack_from(">6I", blob, 8)
        self.data = bytearray(blob[0x20 : 0x20 + ptab])
        self.ptrs = list(struct.unpack_from(f">{nptr}I", blob, 0x20 + ptab))
        o = 0x20 + ptab + 4 * nptr
        self.keys = [struct.unpack_from(">2I", blob, o + 8 * k) for k in range(nkey)]
        self.names = bytes(blob[o + 8 * nkey : o + 8 * nkey + nnames])
        self.tail = bytes(blob[o + 8 * nkey + nnames : size])  # padding

    def key(self, cell):
        """Name of the key whose value starts at this cell, if any."""
        for c, n in self.keys:
            if c == cell:
                return self.names[n : self.names.index(b"\0", n)].decode()

    def strings(self):
        """{cell: text} for every pointer that points at a string (a target no cell lies in)."""
        cells = set(self.ptrs)
        out = {}
        for c in self.ptrs:
            t = struct.unpack_from(">I", self.data, c)[0]
            if t < len(self.data) and t not in cells and self._is_text(t):
                out[c] = self.data[t : self.data.index(b"\0", t)].decode("cp932")
        return out

    def _is_text(self, t):
        # strings start after a NUL and follow the cells; cells are pointed at by other cells
        return t >= self.text_start() and (t == 0 or self.data[t - 1] == 0)

    def text_start(self):
        """Offset where the string pool begins: just past the highest cell any pointer refers to."""
        top = max(self.ptrs) + 4 if self.ptrs else 0
        for c, _ in self.keys:
            top = max(top, c + 4)
        return top

    def set_strings(self, new):
        """Point cells at new texts ({cell: text}); new strings go after the existing ones."""
        for c, s in new.items():
            assert c in self.ptrs, c
            struct.pack_into(">I", self.data, c, len(self.data))
            self.data += s.encode("cp932") + b"\0"

    def build(self):
        while len(self.data) % 4:
            self.data += b"\0"
        ptab = len(self.data)
        tables = struct.pack(f">{len(self.ptrs)}I", *self.ptrs)
        tables += b"".join(struct.pack(">2I", *k) for k in self.keys) + self.names
        size = 0x20 + ptab + len(tables) + len(self.tail)
        head = MAGIC + struct.pack(">6I", size, ptab, len(self.ptrs), len(self.keys), len(self.names), 0)
        return head + bytes(self.data) + tables + self.tail
