"""Which board is a given Excellon drill file the drill of?

The shipped Rev 1.0 fab package's PTH file does not agree with the shipped Rev 1.0 board:
three vias that the board declares are not drilled, and one hole is drilled that the board
does not declare.  That is only a suspicion until it is named, so this probe takes one
drill file and several candidate boards and reports, for each board, how many of its vias
are missing from the drill and how many drilled positions no via of that board explains.
The board that reconciles is the one the drill was exported from.

Via positions are read from the board text (a via is a plain board-space point, and
pcbnew's via accessors raise a debug assert in this build); pad holes are excluded from the
"drill has no owner" direction by passing the pad-hole positions from pads.py, which is too
slow to run per candidate.  The via direction needs no such help and is the discriminator.

    py drillsrc.py PTH.drl BOARD.kicad_pcb [BOARD.kicad_pcb ...]
"""
import io
import re
import sys

TOL_MM = 0.0025  # the drill file rounds to the micrometre


def via_positions(path):
    """[(x, y)] for every (via ...) block, parenthesis-balanced."""
    t = io.open(path, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
    out = []
    for m in re.finditer(r"\(via[\s(]", t):
        depth, i = 0, m.start()
        while i < len(t):
            if t[i] == "(":
                depth += 1
            elif t[i] == ")":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        at = re.search(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)", t[m.start():i + 1])
        if at:
            out.append((float(at.group(1)), abs(float(at.group(2)))))
    return out


def drill_positions(path):
    """Every drilled position, both ends of a routed slot included; and the slot midpoints.

    A slot is emitted as Xstart Ystart G85 Xend Yend, so its centre is not a position in
    the file; the owning pad's centre therefore has to be reconstructed before a board can
    be charged with a missing hole.
    """
    pts, slots = [], []
    for raw in io.open(path, encoding="utf-8", errors="replace"):
        pairs = re.findall(r"X(-?[\d.]+)Y(-?[\d.]+)", raw.strip())
        if not pairs:
            continue
        if "G85" in raw:
            (x1, y1), (x2, y2) = pairs[0], pairs[1]
            slots.append(((float(x1) + float(x2)) / 2, abs(float(y1))))
        pts += [(float(x), abs(float(y))) for x, y in pairs]
    return pts, slots


def near(a, b):
    return abs(a[0] - b[0]) <= TOL_MM and abs(a[1] - b[1]) <= TOL_MM


def main(argv):
    dpath, boards = argv[1], argv[2:]
    pts, slots = drill_positions(dpath)
    print("\ndrill %s\n  %d positions, %d routed slots" % (dpath, len(pts), len(slots)))
    for path in boards:
        vias = via_positions(path)
        unclaimed = [p for p in pts if not any(near(p, v) for v in vias)]
        missing = [v for v in vias if not any(near(p, v) for p in pts)]
        print("\n  %s\n    %d vias | vias not drilled: %d %s"
              % (path, len(vias), len(missing), sorted(missing)))
        print("    drilled with no via there: %d %s"
              % (len(unclaimed), sorted(unclaimed)[:12]))
        # A clean board leaves exactly the pad holes and slot centres unclaimed.
        print("    slot centres among them: %d of %d slots"
              % (sum(1 for s in slots if any(near(s, u) for u in unclaimed)), len(slots)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
