"""Are two JSON documents the same, once the fields named on the command line are dropped?

    py jsonsame.py A.json B.json [--drop DOTTED.KEY ...]

Written for a folder move: a probe's output records the absolute paths it read, so moving the
tree it read from changes those fields and nothing else.  This says so exactly - it reports every
path where the two documents still differ after the drops, and says "identical" only when there
are none.  A re-run of a probe is evidence, not decoration: if it changes a verdict, that has to
be seen before the new file replaces the old one.

Read-only.  Exit 0 when the two agree, 1 when they do not, 2 when a file cannot be read.
"""
import argparse
import io
import json
import sys


def walk(a, b, at, drops, out):
    """Compare two parsed values, recording differences that are not in `drops`.

    Lists are compared position by position: a probe's report list is ordered by its arguments,
    so a re-ordered list is a difference a reader would want to see rather than gloss over.
    """
    key = at.split(".")[-1]
    if key in drops:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append("%s.%s: only in %s" % (
                    at, k, "first" if k not in b else "second"))
            else:
                walk(a[k], b[k], "%s.%s" % (at, k), drops, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append("%s: %d items vs %d" % (at, len(a), len(b)))
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                walk(x, y, "%s[%d]" % (at, i), drops, out)
    elif a != b:
        out.append("%s: %r vs %r" % (at, a, b))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--drop", action="append", default=[],
                    help="leaf key to ignore, e.g. --drop report; repeatable")
    a = ap.parse_args(argv)
    try:
        da = json.load(io.open(a.a, encoding="utf-8"))
        db = json.load(io.open(a.b, encoding="utf-8"))
    except (IOError, OSError, ValueError) as exc:
        print("cannot read: %s" % exc)
        return 2
    out = []
    walk(da, db, "", set(a.drop), out)
    print("A: %s" % a.a)
    print("B: %s" % a.b)
    print("dropped keys: %s" % (", ".join(sorted(a.drop)) or "none"))
    if not out:
        print("identical apart from the dropped keys")
        return 0
    print("differ in %d place(s):" % len(out))
    for line in out[:40]:
        print("   %s" % line)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
