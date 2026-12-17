"""Nintendo LZ10/LZ11, as used by And-Kensaku's .rz files (the disc uses LZ11, and so do we)."""

import struct


def decompress(src):
    t, n, i = src[0], int.from_bytes(src[1:4], "little"), 4
    assert t in (0x10, 0x11), f"not LZ10/LZ11: {src[:4].hex()}"
    if n == 0:
        n, i = int.from_bytes(src[4:8], "little"), 8
    out = bytearray()
    while len(out) < n:
        flags = src[i]
        i += 1
        for b in range(8):
            if len(out) >= n:
                break
            if i >= len(src):  # a few files declare a larger buffer than the stream fills; the rest is zero
                return bytes(out.ljust(n, b"\0"))
            if not flags & (0x80 >> b):
                out.append(src[i])
                i += 1
                continue
            if t == 0x10:
                ln, d, i = (src[i] >> 4) + 3, ((src[i] & 0xF) << 8 | src[i + 1]) + 1, i + 2
            elif src[i] >> 4 == 0:
                ln = ((src[i] & 0xF) << 4 | src[i + 1] >> 4) + 0x11
                d, i = ((src[i + 1] & 0xF) << 8 | src[i + 2]) + 1, i + 3
            elif src[i] >> 4 == 1:
                ln = ((src[i] & 0xF) << 12 | src[i + 1] << 4 | src[i + 2] >> 4) + 0x111
                d, i = ((src[i + 2] & 0xF) << 8 | src[i + 3]) + 1, i + 4
            else:
                ln, d, i = (src[i] >> 4) + 1, ((src[i] & 0xF) << 8 | src[i + 1]) + 1, i + 2
            for _ in range(ln):
                out.append(out[-d])
    return bytes(out)


def compress(data):
    """Greedy LZ11 (the format of the disc's .rz files) with 3-byte hash chains."""
    n = len(data)
    out = (
        bytearray([0x11]) + struct.pack("<I", n)[:3] if n < 1 << 24 else bytearray(b"\x11\0\0\0") + struct.pack("<I", n)
    )
    heads, i = {}, 0
    while i < n:
        flag_at, flags = len(out), 0
        out.append(0)
        for bit in range(8):
            if i >= n:
                break
            best_len = best_dist = 0
            for j in reversed(heads.get(data[i : i + 3], [])[-32:]):
                if i - j > 0x1000:
                    break
                k = 3
                while k < 0x10110 and i + k < n and data[j + k] == data[i + k]:
                    k += 1
                if k > best_len:
                    best_len, best_dist = k, i - j
                    if k >= 0x110:
                        break
            if best_len >= 3:
                flags |= 0x80 >> bit
                d = best_dist - 1
                if best_len <= 0x10:
                    out += bytes([(best_len - 1) << 4 | d >> 8, d & 0xFF])
                elif best_len <= 0x110:
                    m = best_len - 0x11
                    out += bytes([m >> 4, (m & 0xF) << 4 | d >> 8, d & 0xFF])
                else:
                    m = best_len - 0x111
                    out += bytes([0x10 | m >> 12, (m >> 4) & 0xFF, (m & 0xF) << 4 | d >> 8, d & 0xFF])
                step = best_len
            else:
                out.append(data[i])
                step = 1
            for p in range(i, i + min(step, 64)):  # long runs only need their first positions hashed
                heads.setdefault(data[p : p + 3], []).append(p)
            i += step
        out[flag_at] = flags
    return bytes(out)
