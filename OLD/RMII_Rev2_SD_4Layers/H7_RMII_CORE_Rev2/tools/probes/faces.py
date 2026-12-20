"""Where do the remaining "(face ...)" declarations actually live?

The clean-up deletes the face declaration so a text block falls back to the stroke font,
which is what the shipped release does.  A count over the whole board file therefore says
nothing unless it is scoped by layer: footprints legitimately carry Fab-layer text in both
boards.  This prints every text-bearing block per board as
(layer, face-or-stroke, font name, shown-or-hidden) so that "no TrueType font left on
silk" is a statement about shown silk layers only.
"""
import collections
import io
import re
import sys

#: the nodes that can carry a rendered string: a board graphic, a footprint graphic, or a
#: footprint property whose text is shown on a layer.  KiCad 10 puts Reference and Value
#: in properties, which is where every "(face ...)" in this project actually lives.
NODE = r"(?:gr_text|fp_text|property|text)"


def blocks(path):
    t = io.open(path, encoding="utf-8", errors="replace").read()
    out = []
    for m in re.finditer(r"\(" + NODE + r"\b", t):
        depth, i = 0, m.start()
        while i < len(t):
            if t[i] == "(":
                depth += 1
            elif t[i] == ")":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        blk = t[m.start():i + 1]
        lay = re.search(r'\(layer\s+"([^"]+)"', blk)
        face = re.search(r'\(face\s+"([^"]+)"', blk)
        font = re.search(r'\(font\s*\(font\s+"([^"]+)"', blk)
        out.append((lay.group(1) if lay else "?",
                    face.group(1) if face else "stroke",
                    font.group(1) if font else "-",
                    "(hide yes)" in blk))
    return out


def main(argv):
    for path in argv[1:]:
        b = blocks(path)
        print("\n%s\n  %d text-bearing blocks" % (path, len(b)))
        for (lay, kind, font, hide), n in sorted(collections.Counter(b).items()):
            print("    %-16s %-22s %-16s %-6s %d"
                  % (lay, kind, font, "hidden" if hide else "shown", n))
        silk = [x for x in b if "SilkS" in x[0] and not x[3]]
        print("    silk layers, shown: %d blocks, %d still declare a TrueType face, "
              "%d fall back to stroke, %d named KiLib_Generator"
              % (len(silk), sum(1 for x in silk if x[1] != "stroke"),
                 sum(1 for x in silk if x[1] == "stroke"),
                 sum(1 for x in silk if x[2] == "KiLib_Generator")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
