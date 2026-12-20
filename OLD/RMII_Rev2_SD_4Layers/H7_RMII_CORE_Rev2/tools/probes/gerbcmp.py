"""Compare Gerber files for identity, ignoring the two lines that always differ.

A Gerber plot is only reproducible if you discount when it was made: KiCad writes a
TF.CreationDate header and a matching G04 comment, and nothing else in the file moves
between runs.  Normalising those two lines and hashing the rest answers the question a
fab package actually needs asked -- is this layer the same layer that was reviewed?

Read-only.  Usage: py gerbcmp.py A.gto B.gto [C.gbr ...]
"""
import hashlib
import io
import os
import re
import sys

DROP = (re.compile(r"^%TF\.CreationDate"), re.compile(r"^G04 Created by"))


def normalised(path):
    out = []
    for line in io.open(path, encoding="utf-8", errors="replace").read().splitlines():
        if any(p.match(line) for p in DROP):
            continue
        out.append(line.rstrip())
    body = "\n".join(out)
    return hashlib.sha256(body.encode("utf-8")).hexdigest(), body


def main():
    rows = []
    for p in sys.argv[1:]:
        h, body = normalised(p)
        rows.append((p, h, body))
        print("%s\n    %d B raw, %d lines, normalised sha %s"
              % (p, os.path.getsize(p), body.count("\n") + 1, h[:20]))
    if len(rows) < 2:
        return 0
    base = rows[0]
    print("\nagainst the first file:")
    worst = 0
    for p, h, body in rows[1:]:
        same = h == base[1]
        print("  %-70s %s" % (os.path.basename(os.path.dirname(p)) + "/"
                              + os.path.basename(p)[:40],
                              "IDENTICAL" if same else "DIFFERS"))
        if not same:
            a, b = base[2].splitlines(), body.splitlines()
            n = 0
            for i in range(max(len(a), len(b))):
                x = a[i] if i < len(a) else "<eof>"
                y = b[i] if i < len(b) else "<eof>"
                if x != y:
                    n += 1
                    if n <= 3:
                        print("      line %d:\n        A %s\n        B %s"
                              % (i + 1, x[:110], y[:110]))
            print("      %d differing lines (%d vs %d lines)" % (n, len(a), len(b)))
            worst = 1
    return worst


if __name__ == "__main__":
    sys.exit(main())
