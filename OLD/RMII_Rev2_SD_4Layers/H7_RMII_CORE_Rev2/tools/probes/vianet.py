"""Print the whole (via ...) block for given board coordinates, so nets can be named.

Via blocks in this board format are multi-line: the (at ...) is its own line and the (net
...) sits after the layer list, so grepping a coordinate cannot name the net the via
carries.  Coordinates are matched to three decimals, which is what a drill file can express.

    py vianet.py BOARD.kicad_pcb X,Y [X,Y ...]
"""
import io
import sys


def blocks(t, kind):
    for m in __import__("re").finditer(r"\(" + kind + r"[\s(]", t):
        depth, i = 0, m.start()
        while i < len(t):
            if t[i] == "(":
                depth += 1
            elif t[i] == ")":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        yield m.start(), t[m.start():i + 1]


def main(argv):
    path, coords = argv[1], argv[2:]
    want = [(float(c.split(",")[0]), float(c.split(",")[1])) for c in coords]
    t = io.open(path, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
    for _, blk in blocks(t, "via"):
        for x, y in want:
            if ("(at %.3f %.3f)" % (x, y)) in blk or ("(at %s %s)" % (x, y)) in blk:
                print("\n--- %s\n%s" % (path, " ".join(blk.split())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
