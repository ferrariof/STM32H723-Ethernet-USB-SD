"""Is one named pad connected, in a board file's own text?

    py padnet.py REF PAD BOARD [BOARD...]

Prints the pad's net, shape and position, every track and via that carries that net and touches
the pad's own coordinates, and the net's total segment/via counts.  Answers "is U4/21 routed?"
from the file, without loading a board or trusting a report.
"""
import io
import os
import re
import sys

#: Importing pcbcmp must not write __pycache__ next to it: this probe ships in a release folder,
#: and running it there should not leave bytecode behind.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbcmp  # noqa: E402


def footprints(text):
    """Yield (reference, block) for every footprint."""
    for m in re.finditer(r"\n\s*\(footprint\b", text):
        blk = text[m.start():pcbcmp._block_end(text, m.start())]
        ref = re.search(r'\(property "Reference"\s*"([^"]*)"', blk)
        yield (ref.group(1) if ref else "?"), blk


def copper(text, kind):
    """Every (net, layer, x, y) for tracks or vias, y-endpoint included for tracks."""
    out = []
    for m in re.finditer(r"\n\s*\(%s\b" % kind, text):
        blk = text[m.start():pcbcmp._block_end(text, m.start())]
        net = re.search(r'\(net\s*(?:\d+\s+)?"([^"]*)"', blk)
        lay = re.search(r'\(layer "([^"]*)"', blk)
        pts = re.findall(r"\((?:start|end|at)\s+(-?[\d.]+)\s+(-?[\d.]+)\)", blk)
        if net and pts:
            out.append((net.group(1), lay.group(1) if lay else "multi",
                        [(float(a), float(b)) for a, b in pts]))
    return out


def show(path, ref_want, pad_want):
    text = io.open(path, encoding="utf-8", errors="replace").read()
    print("=== %s" % path)
    blk = next((b for r, b in footprints(text) if r == ref_want), None)
    if blk is None:
        print("   no footprint with reference %s" % ref_want)
        return
    # A pad's (at ...) is LOCAL to the footprint, so the absolute point needs the footprint's own
    # (at X Y R) and the rotation applied.  Comparing local coordinates against track endpoints is
    # how this probe first reported "0 connections" on a routed pad.
    fat = re.search(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)(?:\s+(-?[\d.]+))?\s*\)", blk)
    fx, fy = float(fat.group(1)), float(fat.group(2))
    frot = float(fat.group(3) or 0)
    import math
    th = math.radians(frot)

    def absolute(px, py):
        return (fx + px * math.cos(th) - py * math.sin(th),
                fy + px * math.sin(th) + py * math.cos(th))

    for m in re.finditer(r"\n\s*\(pad\b", blk):
        p = blk[m.start():pcbcmp._block_end(blk, m.start())]
        if '"%s"' % pad_want not in p.split("\n", 1)[0] and not re.match(
                r'\n\s*\(pad\s+"%s"' % re.escape(pad_want), p):
            continue
        net = re.search(r'\(net\s*(?:\d+\s+)?"([^"]*)"', p)
        at = re.search(r"\(at\s+(-?[\d.]+)(?:\s+(-?[\d.]+))?", p)
        typ = "through" if "(through_hole)" in p else "smd"
        px = float(at.group(1))
        py = float(at.group(2) or at.group(1))
        ax, ay = absolute(px, py)
        print("   pad %s  %s  net %s  absolute (%s, %s)  [footprint at (%s, %s) rot %s]"
              % (pad_want, typ, net.group(1) if net else "<no net>",
                 round(ax, 4), round(ay, 4), fx, fy, frot))
        if net is None:
            continue
        want = net.group(1)
        near = []
        for kind in ("segment", "via"):
            hits = []
            for c in copper(text, kind):
                if c[0] != want:
                    continue
                d = min(math.hypot(qx - ax, qy - ay) for qx, qy in c[2])
                hits.append((d, c[1]))
            hits.sort()
            touching = [h for h in hits if h[0] < 0.01]
            near.append("%s on %s: %d touching the pad%s, nearest endpoint %.4f mm"
                        % (kind, want, len(touching),
                           "  [%s]" % ", ".join(sorted({h[1] for h in touching})) if touching
                           else "", hits[0][0] if hits else -1))
        for line in near:
            print("      " + line)
        seg = [c for c in copper(text, "segment") if c[0] == want]
        via = [c for c in copper(text, "via") if c[0] == want]
        print("      net %s totals: %d segments, %d vias" % (want, len(seg), len(via)))
        return
    print("   %s has no pad %s" % (ref_want, pad_want))


def main(argv):
    for path in argv[2:]:
        show(path, argv[0], argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
