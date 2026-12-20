r"""Check the read-only trees against the pack's own hash manifest, file by file.

RMII_SD_Rev1_FIX/install-manifest-refreshed.json is the pack's record of what the project
looked like when the pack was installed.  Every entry in it is hashed here as it stands on
disk, with its mtime, so a difference can be dated.  This is the evidence that building this
package never wrote into the read-only release (or anywhere else the manifest covers).

The manifest mixes roots: "hw/..." is the release's generator-and-output tree inside the release
folder (162_SD\RMII_SD_Rev1\ since the 2026-12-17 reorganisation, see ROOTS below), while "docs/"
and "tools/" are the project root's.  Resolving hw/ against the project root would hash the
project-root hw\, which belongs to the earlier H7_RMII_CORE design and says nothing about the
release.

Read-only.  Run under plain `py`.
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import sys

PROJECT = r"C:\Users\Fabio\Nextcloud\Projects\160_H7_RMII"
MANIFEST = os.path.join(PROJECT, "RMII_SD_Rev1_FIX", "install-manifest-refreshed.json")
#: The release moved on 2026-12-17, when the project was reorganised into 161_NoSD\ (non-SD) and
#: 162_SD\ (SD): RMII_SD_Rev1\ is now 162_SD\RMII_SD_Rev1\.  The manifest entries are relative
#: ("hw/..."), so only the root had to follow the folder.  A stale root here would not silently
#: pass: it would report 52 missing files.
ROOTS = {"hw": os.path.join(PROJECT, "162_SD", "RMII_SD_Rev1"),
         "docs": PROJECT,
         "tools": PROJECT}


def stamp(path):
    return datetime.datetime.fromtimestamp(os.stat(path).st_mtime).strftime("%Y-%m-%d %H:%M:%S")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", metavar="PREFIX",
                    help="only check entries starting with this prefix, e.g. hw/")
    args = ap.parse_args()

    man = json.load(io.open(MANIFEST, encoding="utf-8"))
    files = man["files"]
    if args.only:
        files = {k: v for k, v in files.items() if k.startswith(args.only)}
        print("filtered to %r: %d entries" % (args.only, len(files)))
    same = missing = differ = 0
    newest = ""
    for rel in sorted(files):
        want = files[rel]["sha256"]
        path = os.path.join(ROOTS.get(rel.split("/")[0], PROJECT), rel.replace("/", os.sep))
        if not os.path.exists(path):
            missing += 1
            print("MISSING  %s  (%s)" % (rel, path))
            continue
        when = stamp(path)
        newest = max(newest, when)
        got = hashlib.sha256(io.open(path, "rb").read()).hexdigest()
        if got == want:
            same += 1
        else:
            differ += 1
            print("DIFFERS  %s  manifest %s..  disk %s..  mtime %s"
                  % (rel, want[:12], got[:12], when))
    print("%d files listed: %d identical, %d differ, %d missing"
          % (len(files), same, differ, missing))
    print("newest mtime among the listed files: %s" % newest)
    return 0 if (differ or missing) == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
