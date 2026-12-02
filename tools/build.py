"""Build the English patch from an extracted disc (wit x game.rvz disc --psel=data).

    python3 tools/build.py <extracted disc> <out dir>

Writes every changed game file to <out dir>/files/<path> (the Riivolution file tree), then links in the rest
of the disc as <out dir>/disc/ so Dolphin can boot <out dir>/disc/sys/main.dol and wit can pack it.
Needs wbmgt (Wiimms SZS Tools) on PATH.
"""
import os
import shutil
import subprocess
import sys

import pack
import text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write(out, rel, data):
    dst = os.path.join(out, "files", rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "wb") as f:
        f.write(data)
    print(rel)


def build(disc, out):
    files = os.path.join(disc, "files")
    tr = text.translations(os.path.join(ROOT, "text"))
    changed = []
    arc = text.apply_msg(open(os.path.join(files, text.MSG_ARC), "rb").read(), tr)
    if arc:
        write(out, text.MSG_ARC, arc)
        changed.append(text.MSG_ARC)
    q = {}
    for k, v in tr.items():
        if k.startswith("q/"):
            q.update(v)
    if q:
        recs, n = [], 0
        for name, rec in text.records(files):
            new = text.apply_record(rec, name[:-4], q)
            n += new is not None
            recs.append((name, new or rec))
        write(out, text.QDB, pack.build(recs))
        changed.append(text.QDB)
        print(f"  {n} questions translated")
    # A bootable copy: changed files plus hard links to the rest of the disc.
    full = os.path.join(out, "disc")
    shutil.rmtree(full, ignore_errors=True)
    subprocess.run(["rsync", "-a", f"--link-dest={os.path.abspath(disc)}", disc + "/", full + "/"], check=True)
    for rel in changed:
        dst = os.path.join(full, "files", rel)
        os.remove(dst)
        os.link(os.path.join(out, "files", rel), dst)
    print(f"{len(changed)} files changed")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    build(*sys.argv[1:])
