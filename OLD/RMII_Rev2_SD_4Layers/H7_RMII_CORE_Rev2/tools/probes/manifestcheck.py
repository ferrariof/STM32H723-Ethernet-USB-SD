"""Re-hash every file a package manifest lists and say whether the manifest still tells the truth.

    py manifestcheck.py MANIFEST.json [--root DIR]

A manifest is a claim: "this folder holds these files with these hashes".  Reading it is not
checking it.  This walks the folder the manifest lives in (or --root), hashes what is on disk, and
reports the three ways a manifest can be wrong - a file whose bytes changed, a file listed but
absent, a file present but unlisted (which is what a stray __pycache__ or a scratch file looks
like).  The manifest's own hash-field naming is discovered rather than assumed, so it checks a
manifest this script has never seen.

Editor and OS droppings (`.history/`, KiCad `~*.lck`, LibreOffice `.~lock.*#`, `Thumbs.db`) are
counted and printed on their own line rather than as unlisted files: they say someone has the
folder open, not that the manifest lies. Bytecode does not get that excuse.

Read-only.  Exit 0 when the manifest and the folder agree, 1 when they do not.
"""
import argparse
import fnmatch
import hashlib
import io
import json
import os
import sys


def sha(path, nbytes=0):
    """sha256 of a file, truncated to `nbytes` hex characters when asked."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()[:nbytes] if nbytes else h.hexdigest()


#: Files an editor or an OS drops into a folder that no manifest is expected to list: KiCad's
#: `~*.lck`, LibreOffice's `.~lock.*#`, VS Code Local History, per-machine junk.  They are counted
#: and printed apart from genuinely unlisted files: "a lock file is here" means someone has a file
#: open in this folder right now, which is worth saying, but it is not the package lying about
#: itself.  `__pycache__` is deliberately absent from this list - bytecode inside a delivered
#: package is a build defect, and it should cost an exit code.
DROPPINGS = ("~*.lck", ".~lock.*#", ".~lock.*", ".history/*", ".DS_Store", "Thumbs.db",
             "desktop.ini")


def is_dropping(rel):
    """True for editor and OS droppings, matched on '/'-separated relative paths."""
    posix = rel.replace(os.sep, "/")
    return any(fnmatch(posix, pat) for pat in DROPPINGS)


def find_hash_row(node, at=""):
    """Yield (relative path, recorded hash) for every dict carrying both a path and a hash."""
    if isinstance(node, dict):
        path = None
        digest = None
        for k, v in node.items():
            if isinstance(v, str):
                if k in ("path", "file", "name") and path is None:
                    path = v
                if k in ("sha256", "sha", "hash") and digest is None:
                    digest = v
        if path and digest and len(digest) >= 12:
            yield path, digest
        for k, v in node.items():
            if isinstance(v, (dict, list)) and k not in ("head", "gates", "measurements"):
                for pair in find_hash_row(v, "%s.%s" % (at, k)):
                    yield pair
    elif isinstance(node, list):
        for i, v in enumerate(node):
            for pair in find_hash_row(v, "%s[%d]" % (at, i)):
                yield pair


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest")
    ap.add_argument("--root", help="folder the manifest describes (default: its own folder)")
    ap.add_argument("--quiet", action="store_true", help="print only the summary and problems")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root or os.path.dirname(os.path.abspath(a.manifest)))
    doc = json.load(io.open(a.manifest, encoding="utf-8"))

    listed = {}
    for path, digest in find_hash_row(doc):
        rel = path.replace("\\", os.sep).replace("/", os.sep).lstrip(os.sep)
        if rel.lower().endswith("manifest.json"):
            continue  # a manifest cannot carry its own hash
        listed.setdefault(rel, digest)

    on_disk = set()
    for base, _dirs, files in os.walk(root):
        for name in files:
            rel = os.path.relpath(os.path.join(base, name), root)
            on_disk.add(rel)
    #: The manifest is on disk by definition and carries no self-hash, so its absence from the
    #: list is not a discrepancy.  Every other file has to be listed to be accounted for.
    self_rel = os.path.relpath(os.path.abspath(a.manifest), root)
    on_disk.discard(self_rel)

    differ, missing = [], []
    for rel, digest in sorted(listed.items()):
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            missing.append(rel)
        elif not sha(path).startswith(digest):
            differ.append(rel)
    unlisted = sorted(on_disk - set(listed))
    droppings = [r for r in unlisted if is_dropping(r)]
    unlisted = [r for r in unlisted if not is_dropping(r)]

    print("manifest: %s" % a.manifest)
    print("root:     %s" % root)
    print("listed %d, on disk %d" % (len(listed), len(on_disk)))
    print("changed since recorded : %d %s" % (len(differ), differ[:6]))
    print("listed but absent      : %d %s" % (len(missing), missing[:6]))
    print("present but unlisted   : %d %s" % (len(unlisted), unlisted[:6]))
    if droppings:
        locks = [r for r in droppings if r.endswith(".lck") or "~lock" in r]
        print("editor / OS droppings  : %d %s" % (len(droppings), droppings[:4]))
        if locks:
            print("   %d lock file(s): an editor has this folder open. If it is the board, its next "
                  "save changes a hashed file and the manifest will disagree." % len(locks))
    if not a.quiet:
        for rel in unlisted:
            print("   unlisted: %s" % rel)
    ok = not differ and not missing and not unlisted
    print("manifest and folder agree" if ok else "MANIFEST AND DISAGREE")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
