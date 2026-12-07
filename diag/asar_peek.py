#!/usr/bin/env python3
"""Read-only app.asar inspector: list paths, or extract one file to stdout.

The app is never modified; this only parses the archive header and reads bytes.

  python diag/asar_peek.py list [substr]
  python diag/asar_peek.py cat <path-in-asar>
"""
from __future__ import annotations

import json
import struct
import sys

ASAR = r"C:\Users\zerou\AppData\Local\Programs\freellmapi-desktop\resources\app.asar"


def load():
    fh = open(ASAR, "rb")
    head = fh.read(16)
    header_pickle_size = struct.unpack("<I", head[4:8])[0]
    json_len = struct.unpack("<I", head[8:12])[0]
    fh.seek(16)
    raw = fh.read(json_len).decode("utf-8")
    # the pickle pads the JSON to a 4-byte boundary; stop at the object end
    tree, _end = json.JSONDecoder().raw_decode(raw)
    base = 8 + header_pickle_size
    return fh, tree, base


def walk(tree, base=0, prefix=""):
    for name, node in tree.get("files", {}).items():
        path = f"{prefix}/{name}" if prefix else name
        if "files" in node:
            yield from walk(node, base + int(node.get("offset", 0)), path)
        else:
            yield path, base + int(node.get("offset", 0)), int(node.get("size", 0))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    fh, tree, base = load()
    if cmd == "list":
        needle = (sys.argv[2] if len(sys.argv) > 2 else "").lower()
        for path, _off, size in walk(tree):
            if needle in path.lower():
                print("%9d  %s" % (size, path))
        return 0
    if cmd == "cat":
        want = sys.argv[2].lstrip("/")
        for path, off, size in walk(tree, base):
            if path == want:
                fh.seek(off)
                sys.stdout.write(fh.read(size).decode("utf-8", "replace"))
                return 0
        print("not found:", want, file=sys.stderr)
        return 1
    print("usage: list [substr] | cat <path>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
