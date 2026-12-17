"""Nintendo CX compression as used by question/Qdb.dat records: LZ10 (type 0x10) and Huffman (0x24/0x28)."""

import struct
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import lz  # noqa: E402


def huffman(src):
    bits = src[0] & 0xF
    size = struct.unpack_from("<I", src, 0)[0] >> 8
    tree = 5  # root node; the tree-size byte is at 4
    stream = 4 + (src[4] + 1) * 2
    out, acc, nacc = bytearray(), 0, 0
    node = tree
    while True:
        word = struct.unpack_from("<I", src, stream)[0]
        stream += 4
        for i in range(31, -1, -1):
            b = word >> i & 1
            n = src[node]
            child = (node & ~1) + (n & 0x3F) * 2 + 2 + b
            leaf = n & (0x40 if b else 0x80)
            node = child
            if leaf:
                acc |= src[node] << nacc
                nacc += bits
                node = tree
                if nacc == 8:
                    out.append(acc)
                    acc = nacc = 0
                    if len(out) == size:
                        return bytes(out)


def decompress(src):
    if src[0] in (0x10, 0x11):
        return lz.decompress(src)
    if src[0] in (0x24, 0x28):
        return huffman(src)
    raise ValueError(f"unknown compression {src[:4].hex()}")


def compress(data):
    return lz.compress(data)
