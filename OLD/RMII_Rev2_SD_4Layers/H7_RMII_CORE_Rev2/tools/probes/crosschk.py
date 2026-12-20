"""Do the /PB9 and /PB7 tracks really cross /RXD0_M, in each board?

kicad-cli reports two tracks_crossing errors on the release board file and none on the pack's fixed
board, so the geometry is computed straight out of the board text instead: every track on the three
nets on every layer, and whether any pair on different nets actually intersects.  Only same-layer
pairs count as a short, and the coordinate DRC prints for a track is its first endpoint, which is
not where the two tracks meet - so this probe prints the real intersection point.

Read-only.

    py crosschk.py BOARD [BOARD...]              # the three named nets, and their crossings
    py crosschk.py --all BOARD [BOARD...]        # every net: total same-layer cross-net shorts
    py crosschk.py --layer-of /RXD0_M BOARD...   # which layer that net's run is on, per board
"""
import argparse
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # ships with pcbcmp.py
import pcbcmp

NETS = ("/PB9", "/PB7", "/RXD0_M")
LAYER = None


def tracks(path, nets=None, layers=None):
    """Tracks as (net, start, end, width, layer), read from the board text.

    nets=None means every net; the nesting-aware block read is what keeps a multi-line
    (segment ...) from being dropped.
    """
    text = io.open(path, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
    out = []
    for m in re.finditer(r"\n\s*\(segment\b", text):
        blk = text[m.start():pcbcmp._block_end(text, m.start())]
        lay = re.search(r'\(layer "([^"]*)"\)', blk)
        net = re.search(r'\(net (?:\d+ )?"([^"]*)"\)', blk)
        pts = re.findall(r"\((?:start|end)\s+(-?[\d.]+)\s+(-?[\d.]+)\)", blk)
        wid = re.search(r"\(width ([\d.]+)\)", blk)
        if lay and net and len(pts) == 2 and (nets is None or net.group(1) in nets) \
                and (layers is None or lay.group(1) in layers):
            out.append((net.group(1), (float(pts[0][0]), float(pts[0][1])),
                        (float(pts[1][0]), float(pts[1][1])),
                        float(wid.group(1)) if wid else None, lay.group(1)))
    return out


def crossings(rows):
    """Same-layer, different-net track intersections: (netA, netB, layer, x, y), sorted."""
    hits = []
    for i, (na, a1, a2, wa, la) in enumerate(rows):
        for nb, b1, b2, wb, lb in rows[i + 1:]:
            if na == nb or la != lb:
                continue      # a short needs same layer as well as different nets
            # A shared endpoint is a butt joint, not a crossing: KiCad counts it as clearance,
            # and it is what a routed track meeting its own pad looks like in this data.
            if a1 in (b1, b2) or a2 in (b1, b2):
                continue
            hit = seg_intersect(a1, a2, b1, b2)
            if hit:
                # nets sorted: the short is the fact, the storage order of the two tracks is not
                hits.append(tuple(sorted([na, nb]) + [la, round(hit[0], 4), round(hit[1], 4)]))
    return sorted(hits)


def seg_intersect(p1, p2, p3, p4):
    """Intersection point of segments p1-p2 and p3-p4, or None."""
    d = (p2[0] - p1[0]) * (p4[1] - p3[1]) - (p2[1] - p1[1]) * (p4[0] - p3[0])
    if abs(d) < 1e-12:
        return None
    t = ((p3[0] - p1[0]) * (p4[1] - p3[1]) - (p3[1] - p1[1]) * (p4[0] - p3[0])) / d
    u = ((p3[0] - p1[0]) * (p2[1] - p1[1]) - (p3[1] - p1[1]) * (p2[0] - p1[0])) / d
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("boards", nargs="+")
    ap.add_argument("--all", action="store_true",
                    help="count crossings between every net, not just the three listed nets")
    ap.add_argument("--layer-of", metavar="NET",
                    help="print which layers the named net's tracks sit on, per board")
    args = ap.parse_args()
    for path in args.boards:
        print("=== %s" % path.rsplit("\\", 1)[-1])
        if args.layer_of:
            # Which layer a run is on is the whole difference between a clean board and a shorted
            # one here, so it is worth asking of several boards at once.
            counts = {}
            for n, a, b, w, lay in tracks(path, [args.layer_of]):
                counts[lay] = counts.get(lay, 0) + 1
            print("   %-10s %s" % (args.layer_of, ", ".join(
                "%s x%d" % (lay, counts[lay]) for lay in sorted(counts)) or "no tracks"))
            continue
        if args.all:
            rows = tracks(path)
            hits = crossings(rows)
            print("   tracks %d, same-layer different-net crossings %d" % (len(rows), len(hits)))
            for na, nb, lay, x, y in hits:
                print("      %-12s x %-12s on %-6s at (%.4f, %.4f)" % (na, nb, lay, x, y))
            continue
        rows = tracks(path, NETS)
        for net in NETS:
            for n, a, b, w, lay in sorted(r for r in rows if r[0] == net):
                print("   %-8s %-6s (%.4f, %.4f) -> (%.4f, %.4f)  w %.4f  len %.4f"
                      % (net, lay, a[0], a[1], b[0], b[1], w or 0,
                         ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5))
        hits = crossings(rows)
        print("   same-layer crossing pairs on different nets: %d" % len(hits))
        for na, nb, lay, x, y in hits:
            print("      %s x %s on %s at (%.4f, %.4f)" % (na, nb, lay, x, y))
    return 0


if __name__ == "__main__":
    sys.exit(main())
