"""Proportional ASCII for the game's RFNT fonts.

DFKyoukasyoW4 (the dialogue font) gives every ASCII glyph the same advance, so English looks typewritten.
Its glyph images are already cropped to each letter (CWDH glyph width), so each printable ASCII glyph gets
an advance of its glyph width plus a margin on each side, and the space a fraction of the cell height.
Fonts whose ASCII is already proportional are returned unchanged.
"""
import struct

import lz

MARGIN = 0.03   # of the cell height, each side of a glyph
SPACE = 0.25    # advance of a space, of the cell height


def blocks(f):
    o = struct.unpack_from(">H", f, 0xC)[0]
    while o + 8 <= len(f):
        size = struct.unpack_from(">I", f, o + 4)[0]
        if not size:
            break
        yield bytes(f[o:o + 4]), o
        o += size


def info(f):
    """(encoding, TGLP, CWDH, CMAP) offsets; each points at its block's data (block start + 8)."""
    fi = dict(blocks(f))[b"FINF"] + 8
    return (f[fi + 7], *struct.unpack_from(">3I", f, fi + 8))


def code_to_index(f, cmap, code):
    o = cmap
    while o:
        begin, end, method, _, nxt = struct.unpack_from(">HHHHI", f, o)
        if begin <= code <= end:
            d = o + 12
            if method == 0:
                return struct.unpack_from(">H", f, d)[0] + code - begin
            if method == 1:
                i = struct.unpack_from(">H", f, d + 2 * (code - begin))[0]
                return None if i == 0xFFFF else i
            for k in range(struct.unpack_from(">H", f, d)[0]):
                c, i = struct.unpack_from(">HH", f, d + 2 + 4 * k)
                if c == code:
                    return i
            return None
        o = nxt
    return None


def width_entries(f, cwdh):
    """{glyph index: offset of its (left, glyph width, advance)}."""
    out, o = {}, cwdh
    while o:
        first, last, nxt = struct.unpack_from(">HHI", f, o)
        for i in range(first, last + 1):
            out[i] = o + 8 + 3 * (i - first)
        o = nxt
    return out


def proportional(blob):
    """The font (LZ-compressed .brfnt.bin or plain .brfnt) with proportional ASCII, or None if it has it."""
    packed = blob[:1] in (b"\x10", b"\x11")
    f = bytearray(lz.decompress(blob) if packed else blob)
    _, tglp, cwdh, cmap = info(f)
    cell = f[tglp + 1]
    widths = width_entries(f, cwdh)
    ascii_ = {c: widths[i] for c in range(0x20, 0x7F)
              if (i := code_to_index(f, cmap, c)) is not None and i in widths}
    if len({f[w + 2] for c, w in ascii_.items() if c != 0x20}) > 1:
        return None
    m = max(1, round(cell * MARGIN))
    for c, w in ascii_.items():
        if c == 0x20:
            f[w + 2] = round(cell * SPACE)
        else:
            gw = f[w + 1]
            struct.pack_into(">bBB", f, w, m, gw, gw + 2 * m)
    return lz.compress(bytes(f)) if packed else bytes(f)
