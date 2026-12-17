"""U8 archives (.arc): read the files and rebuild with new file contents, keeping the node table."""

import struct

MAGIC = 0x55AA382D


class U8:
    def __init__(self, blob):
        magic, root, hsize, dstart = struct.unpack_from(">4I", blob, 0)
        assert magic == MAGIC
        self.head = bytes(blob[:root])
        count = struct.unpack_from(">I", blob, root + 8)[0]
        self.nodes = [list(struct.unpack_from(">III", blob, root + 12 * i)) for i in range(count)]
        self.names = bytes(blob[root + 12 * count : root + hsize])
        self.root, self.dstart = root, dstart
        self.files = {}  # path -> bytes
        self._paths = {}
        stack, d = [("", count)], ""
        for i, (tn, off, size) in enumerate(self.nodes):
            while stack and i >= stack[-1][1]:
                stack.pop()
            name = self.names[tn & 0xFFFFFF : self.names.index(b"\0", tn & 0xFFFFFF)].decode()
            path = "/".join([p for p, _ in stack[2:]] + [name])
            if tn >> 24:
                stack.append((name, size))
            else:
                self.files[path] = bytes(blob[off : off + size])
                self._paths[i] = path

    def build(self):
        out = bytearray(self.head)
        hsize = 12 * len(self.nodes) + len(self.names)
        table_end = self.root + hsize
        data = -(-table_end // 0x20) * 0x20
        body = bytearray()
        nodes = [list(n) for n in self.nodes]
        for i, path in self._paths.items():
            body += b"\0" * (-len(body) % 0x20)
            nodes[i][1] = data + len(body)
            nodes[i][2] = len(self.files[path])
            body += self.files[path]
        struct.pack_into(">4I", out, 0, MAGIC, self.root, hsize, data)
        out += b"".join(struct.pack(">III", *n) for n in nodes) + self.names
        out += b"\0" * (data - len(out))
        return bytes(out + body)
