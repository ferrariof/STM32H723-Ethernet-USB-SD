"""Why does the pack's fixed board report 0 errors while its copper matches the release's?

Compare kicad-cli DRC runs over copies of the release board file, differing only in whether the
zones are refilled first.  A saved zone fill that predates the copper around it shows up as
clearance violations against "Zone [GND]", so --refill-zones is what tells a stale fill apart from
a real one.  Every copy is staged under the name H7_RMII_CORE_Rev1.kicad_pcb with the matching
.kicad_pro and .kicad_prl: KiCad finds the project by basename, so a renamed copy would be
measured against built-in default rules instead of this board's net classes.

Nothing here writes to the release.  Only --save-board copies, inside this scratch directory, are
modified by KiCad.

    py refillsrc.py                 # copy the release board, DRC it plain and refilled
    py refillsrc.py --save          # also save the refilled board and DRC that again
    py refillsrc.py --board PATH    # measure another board the same way (release, fixed, head)
"""
import argparse
import collections
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys

CLI = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
PROJECT = r"C:\Users\Fabio\Nextcloud\Projects\160_H7_RMII"
NAME = "H7_RMII_CORE_Rev1"
WORK = r"C:\Users\Fabio\AppData\Local\Temp\opencode\relrefill"
PRO = os.path.join(PROJECT, "RMII_SD_Rev1", "hw", NAME + ".kicad_pro")
PRL = os.path.join(PROJECT, "RMII_SD_Rev1", "hw", NAME + ".kicad_prl")


def sha(path, n=12):
    return hashlib.sha256(io.open(path, "rb").read()).hexdigest()[:n]


def stage(board, dirname):
    """Copy a board plus its project files into their own directory, under the canonical name."""
    d = os.path.join(WORK, dirname)
    os.makedirs(d, exist_ok=True)
    shutil.copy2(board, os.path.join(d, NAME + ".kicad_pcb"))
    for src, ext in ((PRO, ".kicad_pro"), (PRL, ".kicad_prl")):
        shutil.copy2(src, os.path.join(d, NAME + ext))
    return os.path.join(d, NAME + ".kicad_pcb")


def drc(board, out, refill=False, save=False):
    cmd = [CLI, "pcb", "drc", "--severity-all", "--schematic-parity", "--format", "json",
           "--output", out, board]
    if refill:
        cmd.insert(4, "--refill-zones")
    if save:
        cmd.insert(4, "--save-board")
    subprocess.run(cmd, capture_output=True, timeout=900)
    d = json.load(io.open(out, encoding="utf-8"))
    v = d.get("violations") or []
    kinds = collections.Counter((x.get("type") or "EMPTY") for x in v)
    err_kinds = collections.Counter((x.get("type") or "EMPTY") for x in v
                                    if x.get("severity") == "error")
    rows = sorted((x.get("type"), x.get("severity"),
                   tuple(sorted((round(i.get("x", 0), 4), round(i.get("y", 0), 4))
                                for i in (x.get("items") or []) if isinstance(i, dict))))
                  for x in v)
    return {"rows": len(v), "errors": sum(err_kinds.values()), "kinds": dict(kinds),
            "error_kinds": dict(err_kinds), "refill_zones": refill, "save_board": save,
            "errors_detail": sorted(
                "%s: %s" % (x.get("type"), " / ".join(
                    [(i.get("description") or "")[:56]
                     for i in (x.get("items") or []) if isinstance(i, dict)][:2]))
                for x in v if x.get("severity") == "error"),
            "unrouted": len(d.get("unconnected_items") or []),
            "parity": len(d.get("schematic_parity") or []),
            "multiset": hashlib.sha256(repr(rows).encode()).hexdigest()[:12],
            "board_sha256": sha(board)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--save", action="store_true", help="also save the refilled board and re-run")
    ap.add_argument("--board", help="measure this board too, same project files")
    ap.add_argument("--json", help="write the result here as well as to stdout")
    args = ap.parse_args()

    res = collections.OrderedDict()
    res["cli"] = CLI
    src = os.path.join(PROJECT, "RMII_SD_Rev1", "hw", NAME + ".kicad_pcb")
    plain = stage(src, "plain")
    res["release board, as saved"] = drc(plain, os.path.join(WORK, "plain", "drc.json"))
    rfill = stage(src, "refill")
    res["release board, zones refilled"] = drc(rfill, os.path.join(WORK, "refill", "drc.json"),
                                               refill=True)
    if args.save:
        # --save-board is what a GUI save does: the refilled copper goes into the file.  The next
        # line re-runs that file plain, which is what anyone else measures from now on.
        drc(rfill, os.path.join(WORK, "refill", "save.json"), refill=True, save=True)
        res["release board, refilled then saved, re-run plain"] = drc(
            rfill, os.path.join(WORK, "refill", "saved.json"))
    if args.board:
        fixed = stage(args.board, "subject")
        res[os.path.basename(os.path.dirname(args.board)) + " board, as saved"] = drc(
            fixed, os.path.join(WORK, "subject", "drc.json"))
    text = json.dumps(res, indent=1)
    if args.json:
        io.open(args.json, "w", encoding="utf-8", newline="\n").write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
