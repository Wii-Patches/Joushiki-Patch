"""Extract the game's text to text/*.json and put translations back.

    python3 tools/text.py extract <extracted disc> text

text/msg/<name>.json   the BMG files in core/message/message.arc (UI, menus, adventure mode), as
                       wbmgt text: \\n is a newline, \\z{...} are the game's control codes and must stay.
text/layout.json       Japanese text boxes in the screen layouts (.brlyt in the .arc files), one entry per
                       distinct text (id = the Japanese); translated everywhere that text appears.
text/q/<nn>.json       the question database (question/Qdb.dat), 100 records per file: the display
                       texts (t* keys) and the source lines. The ruby (r*) and kana (k*) copies of a
                       text get its translation too.
Translations survive a re-extract: existing ones are kept by (file, id, ja).
"""

import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brlyt  # noqa: E402
import cx  # noqa: E402
import pack  # noqa: E402
from hdpk import Hdpk  # noqa: E402
from u8 import U8  # noqa: E402

MSG_ARC = "core/message/message.arc"
QDB = "question/Qdb.dat"
JAPANESE = re.compile("[\u3040-\u30ff\u4e00-\u9fff]")
PER_FILE = 100
# data strings shown to the player: the source / author credit
SHOWN_DATA = re.compile(r"^(出典|問題作成|監修|協力)")
# "id [attrs] = text", or "id [attrs] /" for a message without text (text None)
MSG_LINE = re.compile(r"^\s*([0-9a-f]+)\s*(\[[^\]]*\])?\s*(?:=\s?(.*)|/)$")


# --- BMG, through wbmgt's text format ---


def bmg_decode(blob):
    """(lines before the messages, [[id, attrs, text]], lines after them) of wbmgt's text form; the lines
    after hold extra sections such as STR1, which the game needs."""
    with tempfile.TemporaryDirectory() as d:
        open(f"{d}/a.bmg", "wb").write(blob)
        subprocess.run(["wbmgt", "decode", f"{d}/a.bmg", "-d", f"{d}/a.txt", "-q", "-o"], check=True)
        lines = open(f"{d}/a.txt", encoding="utf-8").read().split("\n")
    head, msgs, tail = [], [], []
    for line in lines:
        m = MSG_LINE.match(line)
        if m and not tail:
            msgs.append([m[1], m[2] or "", m[3]])
        elif line.startswith("\t+") and msgs and not tail:
            msgs[-1][2] += line[3:] if line.startswith("\t+ ") else line[2:]
        elif not msgs:
            head.append(line)
        elif line.startswith("@") or tail:
            tail.append(line)
    return head, msgs, tail


def bmg_encode(head, msgs, tail):
    body = "".join(f"{i} {a} /\n" if t is None else f"{i} {a} = {t}\n" for i, a, t in msgs)
    txt = "\n".join(head) + "\n" + body + "\n".join(tail) + "\n"
    with tempfile.TemporaryDirectory() as d:
        open(f"{d}/a.txt", "w", encoding="utf-8").write(txt)
        subprocess.run(["wbmgt", "encode", f"{d}/a.txt", "-d", f"{d}/a.bmg", "-q", "-o"], check=True)
        return open(f"{d}/a.bmg", "rb").read()


# --- question database ---


def records(files):
    return pack.read(open(os.path.join(files, QDB), "rb").read())


def keyed_strings(h):
    """{key: [(cell, text)]} in cell order; a key's value runs up to the next key's cell."""
    keys = sorted((c, h.names[n : h.names.index(b"\0", n)].decode()) for c, n in h.keys)
    out = {}
    for cell, s in sorted(h.strings().items()):
        k = max((kc, kn) for kc, kn in keys if kc <= cell)[1]
        out.setdefault(k, []).append((cell, s))
    return out


def question_texts(rec):
    """(qbin name, Hdpk, keyed strings) of one compressed record."""
    files = pack.read(cx.decompress(rec))
    name, q = next((n, x) for n, x in files if n.endswith(".qbin"))
    h = Hdpk(q)
    return files, name, h, keyed_strings(h)


# --- json ---


def load(path):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"strings": []}


def save(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write("\n")


def merge(path, strings):
    old = {(s["id"], s["ja"]): s["en"] for s in load(path)["strings"]}
    for s in strings:
        s["en"] = old.get((s["id"], s["ja"]), "")
    save(path, {"strings": strings})


def extract(root, out):
    files = os.path.join(root, "files")
    arc = U8(open(os.path.join(files, MSG_ARC), "rb").read())
    for path, blob in arc.files.items():
        if path.endswith(".bmg"):
            _, msgs, _ = bmg_decode(blob)
            name = os.path.basename(path)[:-4]
            merge(f"{out}/msg/{name}.json", [{"id": i, "ja": t} for i, _, t in msgs if t and t.strip()])
    seen = {}
    for rel, path, blob in layouts(files):
        for t, _ in brlyt.texts(blob).values():
            if JAPANESE.search(t):
                seen.setdefault(t, {"id": t, "ja": t})
    merge(f"{out}/layout.json", list(seen.values()))
    recs = records(files)
    for n in range(0, len(recs), PER_FILE):
        strings = []
        for rname, rec in recs[n : n + PER_FILE]:
            _, _, _, ks = question_texts(rec)
            qid = rname[:-4]
            for k, vals in ks.items():
                for i, (_, s) in enumerate(vals):
                    if s.strip() and (k[0] == "t" or (k == "data" and SHOWN_DATA.match(s))):
                        strings.append({"id": f"{qid}/{k}/{i}", "ja": s})
        merge(f"{out}/q/{n // PER_FILE:02d}.json", strings)


def layouts(files):
    """(arc path relative to files, path in the arc, brlyt) for every layout."""
    for d, _, fs in sorted(os.walk(files)):
        for f in sorted(fs):
            if f.endswith(".arc"):
                rel = os.path.relpath(os.path.join(d, f), files)
                for path, blob in U8(open(os.path.join(d, f), "rb").read()).files.items():
                    if path.endswith(".brlyt"):
                        yield rel, path, blob


def apply_layouts(files, tr):
    """{arc path relative to files: new arc} for arcs with Japanese text boxes. Every text box in those
    layouts gets twice the buffer, since text the game sets at run time (over Japanese placeholder text)
    is cut to it."""
    out = {}
    for rel in sorted({rel for rel, _, _ in layouts(files)}):
        arc = U8(open(os.path.join(files, rel), "rb").read())
        changed = False
        for path, blob in list(arc.files.items()):
            if not path.endswith(".brlyt"):
                continue
            boxes = brlyt.texts(blob)
            if not any(JAPANESE.search(t) for t, _ in boxes.values()):
                continue
            arc.files[path] = brlyt.patch(blob, {n: (tr.get(t), buf * 2) for n, (t, buf) in boxes.items()})
            changed = True
        if changed:
            out[rel] = arc.build()
    return out


def translations(text):
    """{json path relative to text: {id: en}} for translated strings."""
    out = {}
    for d, _, fs in os.walk(text):
        for f in fs:
            if f.endswith(".json"):
                rel = os.path.relpath(os.path.join(d, f), text)
                out[rel] = {s["id"]: s["en"] for s in load(os.path.join(d, f))["strings"] if s["en"]}
                for i, en in out[rel].items():
                    try:
                        en.encode("cp932")  # the game's text is Shift-JIS
                    except UnicodeEncodeError as e:
                        raise SystemExit(f"{rel} {i}: {en[e.start]!r} has no Shift-JIS code") from None
    return out


def apply_msg(blob, tr):
    """New message.arc, or None when nothing is translated."""
    arc = U8(blob)
    changed = False
    for path, b in list(arc.files.items()):
        t = tr.get(f"msg/{os.path.basename(path)[:-4]}.json") if path.endswith(".bmg") else None
        if not t:
            continue
        head, msgs, tail = bmg_decode(b)
        for m in msgs:
            if m[0] in t:
                m[2] = t[m[0]]
        arc.files[path] = bmg_encode(head, msgs, tail)
        changed = True
    return arc.build() if changed else None


def apply_record(rec, qid, tr):
    """The record rebuilt with its translations, or None when it has none."""
    mine = {k.split("/", 1)[1]: v for k, v in tr.items() if k.startswith(qid + "/")}
    if not mine:
        return None
    files, name, h, ks = question_texts(rec)
    new = {}
    for k, vals in ks.items():
        for i, (cell, _) in enumerate(vals):
            if f"{k}/{i}" in mine:
                new[cell] = mine[f"{k}/{i}"]
                # the ruby and kana copies, when they line up with the display text
                for twin in ("r" + k[1:], "k" + k[1:]):
                    if k[0] == "t" and len(ks.get(twin, [])) == len(vals):
                        new[ks[twin][i][0]] = mine[f"{k}/{i}"]
    h.set_strings(new)
    files = [(n, h.build() if n == name else x) for n, x in files]
    return cx.compress(pack.build(files))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "extract":
        sys.exit(__doc__)
    extract(sys.argv[2], sys.argv[3])
