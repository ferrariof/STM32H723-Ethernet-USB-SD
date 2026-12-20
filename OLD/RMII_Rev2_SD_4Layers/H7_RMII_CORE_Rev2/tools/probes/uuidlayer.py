"""What layer is the object with a given UUID on, in each board?

KiCad's own DRC rows name the offending track by UUID, so this answers the question
"the segment KiCad blames - where does it live in each file?" straight from the text:
the segment's layer, net and endpoints, keyed on nothing but the UUID.

    py uuidlayer.py UUID BOARD [BOARD...]
"""
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbcmp  # noqa: E402


def blocks(text, kind):
    """Yield (start, end) of every top-level-ish `(kind` block."""
    for m in re.finditer(r"\n\s*\(%s\b" % kind, text):
        yield m.start(), pcbcmp._block_end(text, m.start())


def show(path, want):
    text = io.open(path, encoding="utf-8", errors="replace").read()
    hits = []
    for a, b in blocks(text, "segment"):
        blk = text[a:b]
        if want not in blk:
            continue
        net = re.search(r'\(net\s*(?:\d+\s+)?"?([^")\s]+)"?', blk)
        layer = re.search(r'\(layer\s+"([^"]+)"', blk)
        pts = re.findall(r"\((?:start|end)\s+(-?[\d.]+)\s+(-?[\d.]+)\)", blk)
        hits.append((net.group(1) if net else "?",
                     layer.group(1) if layer else "?",
                     tuple(tuple(float(c) for c in p) for p in pts)))
    return hits


def main(argv):
    want, paths = argv[0], argv[1:]
    print("segment UUID %s" % want)
    for path in paths:
        hits = show(path, want)
        print("=== %s" % os.path.basename(path))
        if not hits:
            print("   UUID not present in this file")
        for net, layer, pts in hits:
            print("   net %-10s layer %-8s %s -> %s" % (net, layer, pts[0], pts[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
