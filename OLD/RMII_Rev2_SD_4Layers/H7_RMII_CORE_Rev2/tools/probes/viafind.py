"""Which board declares the hole at (10.135, -24.711)?

The two PTH drill files differ by exactly one line, so the question is narrow: does the
beta board declare a via there that the release board does not, or is the release's shipped
drill older than the release board it is packaged with?  Vias are read with a nesting-aware
walk -- the earlier regex-per-line readings disagreed with each other, which is exactly the
kind of disagreement this probe exists to settle.
"""
import io
import re
import sys


def walk(text, head):
    """Every "(head ...)" block, balanced-paren, so a block cannot be cut short."""
    out = []
    for m in re.finditer(r"\(" + head + r"\b", text):
        depth, i = 0, m.start()
        while i < len(text):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        out.append(text[m.start():i + 1])
    return out


def vias(path):
    t = io.open(path, encoding="utf-8", errors="replace").read()
    out = []
    for blk in walk(t, "via"):
        at = re.search(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)", blk)
        d = re.search(r"\(drill\s+([\d.]+)", blk)
        net = re.search(r'\(net\s+\d+\s+"([^"]+)"', blk)
        if at:
            out.append((float(at.group(1)), float(at.group(2)),
                        d.group(1) if d else "?", net.group(1) if net else "?"))
    return out


def segs(path):
    t = io.open(path, encoding="utf-8", errors="replace").read()
    return len(re.findall(r"\(segment[\s(]", t))


def main(argv):
    b, r = argv[1], argv[2]
    vb, vr = vias(b), vias(r)
    print("vias: beta %d (%d distinct), release %d (%d distinct); segments beta %d, "
          "release %d" % (len(vb), len(set(vb)), len(vr), len(set(vr)),
                          segs(b), segs(r)))
    cb = [(round(x, 3), round(y, 3)) for x, y, _, _ in vb]
    cr = [(round(x, 3), round(y, 3)) for x, y, _, _ in vr]
    only_b = sorted(set(cb) - set(cr))
    only_r = sorted(set(cr) - set(cb))
    print("via coordinates only in beta:    %s"
          % [c for c in only_b if cb.count(c) or True][:20])
    print("via coordinates only in release: %s" % only_r[:20])
    dup_b = sorted({c for c in cb if cb.count(c) > 1})
    dup_r = sorted({c for c in cr if cr.count(c) > 1})
    print("via coordinates used twice or more -- beta %s, release %s" % (dup_b, dup_r))
    for c in dup_b + dup_r:
        print("    %s: beta %s | release %s"
              % (c, [v for v in vb if (round(v[0], 3), round(v[1], 3)) == c],
                 [v for v in vr if (round(v[0], 3), round(v[1], 3)) == c]))
    target = (10.135, -24.711)
    for label, vs in (("beta", vb), ("release", vr)):
        near = [v for v in vs if abs(v[0] - target[0]) < 0.02
                and abs(v[1] - target[1]) < 0.02]
        print("%s via at %s: %s" % (label, target, near))
        if not near:
            t = io.open({"beta": b, "release": r}[label], encoding="utf-8",
                        errors="replace").read()
            hits = [ln.strip()[:120] for ln in t.splitlines()
                    if "10.135" in ln or "24.711" in ln]
            print("    lines mentioning 10.135 or 24.711 (%d):" % len(hits))
            for ln in hits[:14]:
                print("      " + ln)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
