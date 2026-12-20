"""Prove what a variant file changed and nothing else.

Given a base file and a variant of the same KiCad file, this walks the line diff and
attributes every added or removed line to the enclosing top-level item -- the
``(footprint ...)`` / ``(wire ...)`` / ``(segment ...)`` block it belongs to -- and
reports the census per item kind.  The point is a negative claim: a beta head may
differ from its candidate ONLY in the two approved clean-ups, and a claim like that
needs a token census rather than "I only changed the font".

Read-only.  Usage: py provenance.py BASE VARIANT
"""
import difflib
import hashlib
import io
import re
import sys
from collections import Counter


def load(path):
    raw = io.open(path, "rb").read()
    text = raw.decode("utf-8", "replace").replace("\r\n", "\n")
    return raw, text.split("\n")


def items(lines):
    """Index every top-level item: (start_line, token) and the item each line belongs to.

    KiCad writes top-level items at paren depth 1, one per line, so depth tracking
    over the raw text is enough to know which block a line lives inside.
    """
    depth = 0
    owner = ["preamble"] * len(lines)
    starts = Counter()
    cur = "preamble"
    for i, line in enumerate(lines):
        stripped = line.strip()
        if depth == 1 and stripped.startswith("("):
            tok = re.match(r"\(\s*([A-Za-z_][A-Za-z_0-9.]*)", stripped)
            name = tok.group(1) if tok else "?"
            if name == "property":
                prop = re.match(r'\(\s*property\s+"([^"]*)"', stripped)
                name = "property:" + (prop.group(1) if prop else "?")
            cur = name
            starts[name] += 1
        owner[i] = cur
        depth += line.count("(") - line.count(")")
    return owner, starts


def main():
    base_p, var_p = sys.argv[1], sys.argv[2]
    base_raw, base = load(base_p)
    var_raw, var = load(var_p)
    bowner, bstarts = items(base)
    vowner, vstarts = items(var)

    print("base    %s\n        %d B  sha %s  %d lines  %d top-level items"
          % (base_p, len(base_raw), hashlib.sha256(base_raw).hexdigest()[:12],
             len(base), sum(bstarts.values())))
    print("variant %s\n        %d B  sha %s  %d lines  %d top-level items"
          % (var_p, len(var_raw), hashlib.sha256(var_raw).hexdigest()[:12],
             len(var), sum(vstarts.values())))
    print("item-kind delta (variant - base):")
    kinds = sorted(set(bstarts) | set(vstarts))
    moved = [(k, vstarts[k] - bstarts[k]) for k in kinds
             if vstarts[k] - bstarts[k]]
    for k, d in sorted(moved, key=lambda x: -abs(x[1])):
        print("    %-28s %+5d   (%d -> %d)" % (k, d, bstarts[k], vstarts[k]))
    if not moved:
        print("    (none: identical item-kind census)")

    sm = difflib.SequenceMatcher(None, base, var, autojunk=False)
    removed, added = Counter(), Counter()
    removed_lines, added_lines = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("delete", "replace"):
            for i in range(i1, i2):
                removed[bowner[i]] += 1
                removed_lines.append(base[i].strip())
        if tag in ("insert", "replace"):
            for j in range(j1, j2):
                added[vowner[j]] += 1
                added_lines.append(var[j].strip())

    print("\ndiff: %d lines removed, %d added, %d identical (%.1f%%)"
          % (sum(removed.values()), sum(added.values()),
             sm.ratio() * len(base), 100 * sm.ratio()))
    print("removed lines by enclosing item kind:")
    for k, n in removed.most_common(12):
        print("    %-28s %6d" % (k, n))
    print("added lines by enclosing item kind:")
    for k, n in added.most_common(12):
        print("    %-28s %6d" % (k, n))

    # What the changed lines actually say, tokenised: catches a stray copper or
    # pad edit hiding inside a footprint block that was touched for its font.
    def facts(lines_):
        c = Counter()
        for line in lines_:
            for tok in ("(segment", "(via", "(pad", "(zone", "(net ", "(arc",
                        "(shape", "(start", "(end", "(at ", "(xy", "(wire",
                        "(junction", "(label", "(global_label", "(hierarchical_label",
                        "(pin ", "(symbol ", "(instance", "(lib_id",
                        "(render_cache", "(effects", "(font", "(face",
                        '(thickness', "(stroke", "(width", "(uuid"):
                if tok in line:
                    c[tok] += 1
        return c

    print("\nfacts on removed lines:", dict(facts(removed_lines).most_common(18)))
    print("facts on added lines:  ", dict(facts(added_lines).most_common(18)))

    # A hard check on the claim this file exists to support.
    ALLOW = set(a.strip() for a in (sys.argv[3].split(",") if len(sys.argv) > 3 else []))
    if ALLOW:
        bad = sorted(({k for k in removed} | {k for k in added}) - ALLOW)
        print("\nallowed kinds: %s" % ", ".join(sorted(ALLOW)))
        print("unexpected kinds touched: %s" % (", ".join(bad) if bad else "NONE"))
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
