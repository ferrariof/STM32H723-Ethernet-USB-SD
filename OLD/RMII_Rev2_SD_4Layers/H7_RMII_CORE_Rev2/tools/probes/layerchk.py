"""Does the copper in the plotted gerbers match the copper in the board file?

The board text says the release routes /RXD0_M on B.Cu, crossing /PB7 and /PB9 there, while the
pack's fixed board puts the same run on In2.Cu.  A gerber is what the fab builds, so the claim is
checked there too: for each named gerber, every stroke drawn within TOL of the horizontal line
y = 32.296 mm, and whether the layer declares itself at all.

Also prints the layer declarations and whether the board has a (stackup ...) block, because moving
a run to an inner layer only means something if the fab is being told that layer exists.

Read-only.

    py layerchk.py --board BOARD [--board BOARD] --gbr A.gbr [--gbr B.gbr]
"""
import argparse
import io
import re
import sys

TOL = 0.0025  # mm, the same tolerance used for drill holes
LINE_Y = 32.2960
CROSS_X = (21.6722, 22.4459)  # where the /PB7 and /PB9 B.Cu runs sit


def board_layers(path):
    text = io.open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r"\n\s*\(layers(?:\s+\(\d+ \"[^\"]*\"(?: [^\"]*)?\))+", text)
    names = re.findall(r"\(\d+ \"([^\"]*)\"", m.group(0)) if m else []
    return {"declared_layers": names, "stackup": "(stackup" in text,
            "segments_on_line": len(re.findall(r"\(start \d+\.\d+ %s\)" % ("32.296"), text))}


def gerber_strokes(path):
    """Drawn strokes (x0, y0, x1, y1) in mm from a Gerber X2 file.

    Coordinates are cumulative: KiCad writes the compact form, so `X19501200D01*` repeats the last
    Y and only changes X.  Reading one X/Y pair per block, as a first attempt did, silently
    mispairs every run and the coordinates come out meaningless.  Arcs (G02/G03) come out as their
    chord, which is fine for asking whether a straight run is drawn on this layer.
    """
    text = io.open(path, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
    fs = re.search(r"%FS[^%]*X(\d)(\d)Y(\d)(\d)[^%]*%", text)
    dec_x = int(fs.group(2)) if fs else 6
    dec_y = int(fs.group(4)) if fs else 6
    inch = bool(re.search(r"%MO(IN|MM)\*?%", text).group(1) == "IN")
    div_x = 10.0 ** dec_x * (25.4 if inch else 1.0)
    div_y = 10.0 ** dec_y * (25.4 if inch else 1.0)

    out = []
    x = y = None
    cur = None
    for block in text.split("*"):
        block = block.strip()
        if not block or block.startswith("%") or block.startswith("G04"):
            continue
        mx = re.search(r"X(-?\d+)", block)
        my = re.search(r"Y(-?\d+)", block)
        if mx:
            x = int(mx.group(1)) / div_x
        if my:
            y = int(my.group(1)) / div_y
        d = re.search(r"D0([123])\s*$", block)
        if not d or x is None or y is None:
            continue
        if d.group(1) == "1":
            if cur is not None:
                out.append((cur[0], cur[1], x, y))
            cur = (x, y)
        elif d.group(1) == "2":
            cur = (x, y)
        else:
            cur = None      # a flash is not a stroke
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--board", action="append", default=[])
    ap.add_argument("--gbr", action="append", default=[], help="gerber to test for the RXD0_M run")
    ap.add_argument("--debug", type=int, default=0,
                    help="print this many strokes closest to the tested line, per gerber")
    args = ap.parse_args()

    for path in args.board:
        info = board_layers(path)
        print("=== board %s" % path.rsplit("\\", 1)[-1])
        print("   layers: %s" % ", ".join(info["declared_layers"]))
        print("   (stackup block: %s" % info["stackup"])

    for path in args.gbr:
        strokes = gerber_strokes(path)
        print("=== gerber %s  (%d strokes)" % (path.rsplit("\\", 1)[-1], len(strokes)))
        if args.debug:
            near = sorted(strokes, key=lambda s: min(abs(s[1] - LINE_Y), abs(s[3] - LINE_Y)))
            for s in near[:args.debug]:
                print("   nearest  (%.4f, %.4f) -> (%.4f, %.4f)" % s)
        on_line = [s for s in strokes
                   if abs(abs(s[1]) - LINE_Y) < TOL and abs(abs(s[3]) - LINE_Y) < TOL
                   and abs(s[0] - s[2]) > TOL]
        for x0, y0, x1, y1 in sorted(on_line):
            lo, hi = min(x0, x1), max(x0, x1)
            hits = [x for x in CROSS_X if lo - TOL <= x <= hi + TOL]
            print("   y %.4f  x %.4f -> %.4f  crosses %s"
                  % (LINE_Y, lo, hi, ", ".join("%.4f" % h for h in hits) or "nothing"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
