"""Text boxes (txt1 panes) in RVL layouts (.brlyt).

texts(blob) -> {pane name: (text, buffer chars)}; patch(blob, {name: (text or None, buffer chars or None)}) rebuilds
the changed txt1 sections. The buffer is the most characters the game can put in the box, so a box whose text is
set at run time needs one big enough for the English."""

import struct

PANE = 0x4C  # pan1 fields shared by txt1, before its own


def sections(f):
    o = struct.unpack_from(">H", f, 0xC)[0]
    for _ in range(struct.unpack_from(">H", f, 0xE)[0]):
        magic, size = f[o : o + 4], struct.unpack_from(">I", f, o + 4)[0]
        yield magic, o, size
        o += size


def _read(sec):
    buf, slen = struct.unpack_from(">HH", sec, PANE)
    toff = struct.unpack_from(">I", sec, PANE + 12)[0]
    text = sec[toff : toff + slen].decode("utf-16-be").rstrip("\0")
    return sec[0x0C:0x1C].split(b"\0")[0].decode("ascii", "replace"), text, buf // 2, toff


def texts(f):
    out = {}
    for magic, o, size in sections(f):
        if magic == b"txt1":
            name, text, buf, _ = _read(f[o : o + size])
            out[name] = (text, buf)
    return out


def _build(sec, text, chars):
    name, old, buf, toff = _read(sec)
    text = old if text is None else text
    chars = max(chars or buf, len(text) + 1)
    data = (text + "\0").encode("utf-16-be").ljust(chars * 2, b"\0")
    new = bytearray(sec[:toff]) + data
    new += b"\0" * (-len(new) % 4)
    struct.pack_into(">HH", new, PANE, chars * 2, len(text) * 2 + 2 if text else 0)
    struct.pack_into(">I", new, 4, len(new))
    return bytes(new)


def patch(f, changes):
    out = bytearray(f[: struct.unpack_from(">H", f, 0xC)[0]])
    for magic, o, size in sections(f):
        sec = f[o : o + size]
        if magic == b"txt1":
            name = _read(sec)[0]
            if name in changes:
                sec = _build(sec, *changes[name])
        out += sec
    struct.pack_into(">I", out, 8, len(out))
    return bytes(out)
