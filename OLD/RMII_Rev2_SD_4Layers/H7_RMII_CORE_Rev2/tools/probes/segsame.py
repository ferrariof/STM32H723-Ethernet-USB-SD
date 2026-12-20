"""Do two board files carry the same tracks?  Compare the track sets directly.

pcbcmp.py and crosschk.py disagree about the release board and the pack's fixed board: crosschk
finds two same-layer different-net crossings in one and not the other, which is only possible if
the copper differs.  This probe answers the question with the least machinery possible - it reads
every (net, layer, start, end) track out of both files with one parser, and prints the symmetric
difference, plus the tracks of the nets named by --nets.

Read-only.

    py segsame.py A.kicad_pcb B.kicad_pcb [--nets /RXD0_M /PB7 /PB9]
"""
import argparse
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # ships with crosschk.py
import crosschk


def key(row):
    net, a, b, _w, lay = row
    pts = sorted([tuple(round(v, 4) for v in a), tuple(round(v, 4) for v in b)])
    return (net, lay, pts[0], pts[1])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("boards", nargs=2)
    ap.add_argument("--nets", nargs="*", default=[])
    args = ap.parse_args()

    sets = []
    for path in args.boards:
        rows = [key(r) for r in crosschk.tracks(path)]
        print("=== %s" % path)
        print("   tracks %d, distinct keys %d" % (len(rows), len(set(rows))))
        dups = len(rows) - len(set(rows))
        print("   duplicate keys %d" % dups)
        sets.append(set(rows))
    a, b = sets
    print("\nonly in A: %d, only in B: %d, shared: %d" % (len(a - b), len(b - a), len(a & b)))
    for label, group in (("A", a - b), ("B", b - a)):
        bynet = {}
        for net, lay, p, q in group:
            bynet.setdefault(net, []).append((lay, p, q))
        for net in sorted(bynet):
            print("   only-%s %-12s %d" % (label, net, len(bynet[net])))
            for lay, p, q in sorted(bynet[net])[:12]:
                print("        %-6s %s -> %s" % (lay, p, q))

    if args.nets:
        print("\ntracks on the named nets, per board")
        for path in args.boards:
            print("=== %s" % path)
            for r in sorted(key(x) for x in crosschk.tracks(path)):
                if r[0] in args.nets:
                    print("   %-12s %-6s %s -> %s" % (r[0], r[1], r[2], r[3]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
