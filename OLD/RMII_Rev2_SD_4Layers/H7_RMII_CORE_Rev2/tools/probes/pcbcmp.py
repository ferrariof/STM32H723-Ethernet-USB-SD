"""Compare two board files structurally: tracks, vias, copper items, by net.

Read-only.  Used to say what actually differs between two boards instead of saying
"they differ by N segments".  Coordinates are rounded to 1 nm because KiCad writes
integer nanometres and a text diff must not be sensitive to formatting.

    py pcbcmp.py A.kicad_pcb B.kicad_pcb
"""
import argparse
import collections
import io
import re
import sys


def parse(text):
    """Return (tracks, vias, arcs, zones) read out of the board text.

    Nested parentheses are handled by counting depth, which is what a `(via ...)` written over
    several lines needs - a line regex silently drops those.
    """
    tracks, vias, arcs = [], [], []
    # This format (20260206) writes the token alone on its line and its data on the lines after,
    # so `\(segment ` with a trailing space matches nothing.  \b is what keeps `(via` from also
    # matching a `(via_...` key.
    for m in re.finditer(r"\n\s*\(segment\b", text):
        end = _block_end(text, m.start())
        blk = text[m.start():end]
        pts = re.findall(r"\((?:start|end)\s+(-?[\d.]+)\s+(-?[\d.]+)\)", blk)
        # This format writes (net "/SD_CMD") with no index; older ones write (net 12 "NAME").
        net = re.search(r'\(net (?:\d+ )?"([^"]*)"\)', blk)
        lay = re.search(r'\(layer "([^"]*)"\)', blk)
        if len(pts) == 2:
            tracks.append(((round(float(pts[0][0]), 6), round(float(pts[0][1]), 6)),
                           (round(float(pts[1][0]), 6), round(float(pts[1][1]), 6)),
                           net.group(1) if net else None, lay.group(1) if lay else None))
    for m in re.finditer(r"\n\s*\(via\b", text):
        end = _block_end(text, m.start())
        blk = text[m.start():end]
        at = re.search(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)\)", blk)
        net = re.search(r'\(net (?:\d+ )?"([^"]*)"\)', blk)
        size = re.search(r"\(size\s+([\d.]+)\)", blk)
        drill = re.search(r"\(drill\s+([\d.]+)", blk)
        if at:
            vias.append((round(float(at.group(1)), 6), round(float(at.group(2)), 6),
                         net.group(1) if net else None,
                         size.group(1) if size else None,
                         drill.group(1) if drill else None))
    arcs = len(re.findall(r"\n\s*\(arc\b", text))
    zones = len(re.findall(r"\n\s*\(zone\b", text))
    return tracks, vias, arcs, zones


def _block_end(text, start):
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i + 1
    return len(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("a")
    ap.add_argument("b")
    args = ap.parse_args()

    ta, va, arca, zona = parse(io.open(args.a, encoding="utf-8", errors="replace").read()
                               .replace("\r\n", "\n"))
    tb, vb, arcb, zb = parse(io.open(args.b, encoding="utf-8", errors="replace").read()
                             .replace("\r\n", "\n"))

    def as_seg(rows):
        """A track unoriented: two boards may store a segment either way round.

        The layer is part of the key.  A comparison that keys on geometry and net alone reports
        two boards as identical copper when a whole run has been moved to another copper layer -
        which is not a formatting difference, it is either a short or a different stack-up.
        """
        return set(tuple(sorted([p, q])) + (net, lay) for p, q, net, lay in rows)

    def key(via):
        return (via[0], via[1], via[2])

    sa, sb = as_seg(ta), as_seg(tb)
    only_a, only_b = sa - sb, sb - sa
    la, lb = {}, {}
    for p, q, net, lay in ta:
        la.setdefault((tuple(sorted([p, q])), net), set()).add(lay)
    for p, q, net, lay in tb:
        lb.setdefault((tuple(sorted([p, q])), net), set()).add(lay)
    moved = sorted(g for g in set(la) & set(lb) if la[g] != lb[g])
    print("segments: A %d  B %d  shared %d  only-A %d  only-B %d"
          % (len(sa), len(sb), len(sa & sb), len(only_a), len(only_b)))
    if moved:
        print("   same geometry and net on a DIFFERENT layer: %d  <- a layer move, not a reroute"
              % len(moved))
        for g in moved[:12]:
            print("      %-12s (%s) -> (%s)  A %-7s B %s"
                  % (g[1], g[0][0], g[0][1], "/".join(sorted(x for x in la[g] if x)),
                     "/".join(sorted(x for x in lb[g] if x))))
        if len(moved) > 12:
            print("      ... %d more" % (len(moved) - 12))
    for label, rows in (("only-A", only_a), ("only-B", only_b)):
        by_net = collections.Counter(r[2] for r in rows)
        print("   %s by net: %s" % (label, dict(by_net.most_common(12))))
        for r in sorted(rows, key=lambda r: (r[2] or "", r[0]))[:12]:
            print("      %-12s %-6s (%s) -> (%s)" % (r[2], r[3], r[0], r[1]))
    ka, kb = set(map(key, va)), set(map(key, vb))
    print("vias: A %d  B %d  shared %d  only-A %d  only-B %d"
          % (len(ka), len(kb), len(ka & kb), len(ka - kb), len(kb - ka)))
    for label, rows in (("only-A", sorted(ka - kb)), ("only-B", sorted(kb - ka))):
        for v in rows[:12]:
            print("      %s  %-12s (%s, %s)" % (label, v[2], v[0], v[1]))
    print("arcs: A %d B %d   zones: A %d B %d" % (arca, arcb, zona, zb))
    return 0


if __name__ == "__main__":
    sys.exit(main())
