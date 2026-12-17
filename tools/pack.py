"""The archive format of question/Qdb.dat and of each record in it: a table of (u32 size, u32 offset,
char name[24]) entries, big endian, ended by an all-zero entry, then the files, each 0x20-aligned."""

import struct


def read(blob):
    """[(name, bytes)] in table order."""
    files, o = [], 0
    while blob[o + 8]:
        size, off = struct.unpack_from(">II", blob, o)
        files.append((blob[o + 8 : o + 32].split(b"\0")[0].decode(), bytes(blob[off : off + size])))
        o += 32
    return files


def build(files):
    """Rebuild from [(name, bytes)]."""
    o = 32 * (len(files) + 1)
    table, body = b"", b""
    for name, data in files:
        table += struct.pack(">II", len(data), o + len(body)) + name.encode().ljust(24, b"\0")
        body += data + b"\0" * (-len(data) % 0x20)
    return table + b"\0" * 32 + body
