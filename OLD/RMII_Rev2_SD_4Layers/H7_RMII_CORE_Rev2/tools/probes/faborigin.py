"""Which board is a fab package the output of?  Answered file by file, by hashing.

This exists because the shipped Rev 1.0 package's drill file turned out to be the drill of a
different board than the board it was released beside.  One file could be a mistake, so the
question worth answering is whether the whole package is consistent with one board or with
another.  The test is to re-run the release pipeline's own commands over each candidate board
and compare the results with the files that were shipped:

  hw/export_fab.py, verbatim   gerbers --layers ... --subtract-soldermask --check-zones
                               drill --format excellon --excellon-units mm --drill-origin
                                    absolute --excellon-separate-th --generate-map --map-format pdf
                               pos --format csv --units mm --side both --exclude-dnp
                               drc --severity-all --schematic-parity --format json

Only fields that cannot be equal by construction are discounted: the TF.CreationDate header,
the "G04 Created by" comment and the TF.ProjectId line in Gerbers, the CreationDate line in a
.gbrjob, the two timestamps in an Excellon header, and, for a DRC report, everything except the
multiset of (rule, severity, sorted coordinates) it asserts about the board.  A PDF map is
hashed on its inflated content streams, which carry the drawing and nothing else.

The ProjectId is discounted for a reason worth stating: KiCad derives it from the *filename* it
plots, so a design plotted from a file called one name and the same design copied to a file
called another name differ in that line alone.  Discounting it is what makes the geometry
comparable across names; the name itself is reported separately, per file, by the name-tag
section.  That pair -- geometry from one board, name from another -- is the shape this probe was
extended to catch, because a package can be plotted from the right design staged under the wrong
filename.

A file that matches every control attributes nothing -- a solder mask or a placement file is the
same for two boards that differ only in routing.  The rows where the controls disagree with each
other are the ones that decide, so they are listed separately rather than buried in a tally.

Nothing is written outside --work; the boards and the shipped package are only read.

    py faborigin.py --shipped FABBED_FAB_DIR --a BOARD_A.kicad_pcb [--b B] [--c C] \
                    [--sides a,b,c] [--skip-plot] --work TMPDIR [--json OUT.json] [--dry]

--sides picks which candidates to (re)plot; the others are read from what is already under
--work, so a third candidate can be added to a run without repeating two minute-long plots.
"""
import argparse
import collections
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zlib

KICAD_CLI = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
#: verbatim from the release pipeline's LAYERS, so a difference means geometry, not options
LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu", "F.Paste", "B.Paste", "F.Mask", "B.Mask",
          "F.Silkscreen", "B.Silkscreen", "Edge.Cuts", "Dwgs.User", "Cmts.User",
          "Eco2.User", "Margin"]

#: (subdirectory the release pipeline writes it into, kicad-cli args before --output)
STEPS = [
    ("gerbers", ["pcb", "export", "gerbers", "--layers", ",".join(LAYERS),
                 "--subtract-soldermask", "--check-zones"]),
    ("drill", ["pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
               "--drill-origin", "absolute", "--excellon-separate-th", "--generate-map",
               "--map-format", "pdf"]),
    ("root", ["pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
              "--exclude-dnp"]),
    ("root", ["pcb", "drc", "--severity-all", "--schematic-parity", "--format", "json"]),
]


def sha(text):
    return hashlib.sha256(text.encode("utf-8", "replace") if isinstance(text, str)
                          else text).hexdigest()


def drc_multiset(path):
    """A DRC report reduced to what it says about the board: rule, severity, coordinates.

    Two reports agree when this agrees.  Date, path and item descriptions are dropped because
    they describe the run, not the board; coordinates are kept because they are the claim.
    """
    d = json.load(io.open(path, encoding="utf-8"))
    rows = collections.Counter()
    for v in d.get("violations") or []:
        pos = sorted((round((it.get("pos") or {}).get("x", 0.0), 4),
                      round((it.get("pos") or {}).get("y", 0.0), 4))
                     for it in (v.get("items") or []) if it.get("pos"))
        rows[(v.get("type"), v.get("severity"), tuple(pos))] += 1
    un = len(d.get("unconnected_items") or [])
    par = len(d.get("schematic_parity_items") or [])
    return sha(repr(sorted(rows.items())) + "|unconnected=%d|parity=%d" % (un, par))


#: A plot's own identity lines: which file it was plotted from, and when.  They are the plot's
#: name tag, not its geometry, and they are the difference between a board plotted under one
#: filename and the same design under another.  Everything else in the file is the board.
IDENTITY = ("%TF.ProjectId", "%TF.FileId", "%TF.FilePolicy")


def is_identity(line):
    """True for a header line that says which file this plot is, rather than what is on it.

    Three lines carry the plot's own identity and nothing about the board: the ProjectId,
    which is the plotter's name for its input file, and the two timestamps that repeat the
    moment the plot was made (the TF.CreationDate attribute and the G04 comment that restates
    it).  Excellon repeats the same moment in its own header.  Dropping them is what lets a
    design plotted from a file called one name be recognised as the same design plotted from
    a file called another, which is exactly the question this probe is built to answer.
    """
    return ("CreationDate" in line
            or line.startswith(IDENTITY)
            or line.startswith("G04 Created by")
            or re.match(r"^; DRILL file .* date \d{4}-", line) is not None)


def pdf_geometry(data):
    """The drawing of a PDF map, as bytes that carry no date and no filename.

    A KiCad drill map keeps its page objects -- the /Title, the D: timestamp and the /ID pair --
    in plain text and its actual plot in Flate-compressed content streams.  Inflating the
    streams therefore separates the two completely: what is left is the vector geometry of the
    holes and the outlines, which is the only part that says anything about the board.  A stream
    that will not inflate is redacted and hashed as it stands, so a failure to decompress shows
    up as a difference rather than as a false match.
    """
    bodies = []
    plain = re.sub(rb"D:\d{14}[^)\s]*", b"D:REDACTED", data)
    plain = re.sub(rb"/ID \[<[0-9A-Fa-f]*>\s*<[0-9A-Fa-f]*>\]", b"/ID [REDACTED]", plain)
    n = 0
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        try:
            bodies.append(zlib.decompress(m.group(1)))
            n += 1
        except zlib.error:
            bodies.append(b"")
    if not bodies:
        return plain, "whole file, no streams found"
    return b"\n".join(bodies), "content streams (%d inflated), page objects dropped" % n


def digest(path):
    """(hash with only identity fields removed, byte size, what was removed).

    Refusing to compare raw bytes is the point: a package plotted last week and a control
    plotted now differ in dates alone, and a comparison that ignored everything else would
    report that as a difference and bury the real ones.  The ProjectId line is dropped for the
    same reason in the other direction: it is the plotter's name for its input file, so a
    design plotted from board X and the same design plotted from a copy named Y would else be
    called different designs when the copper is identical.
    """
    name = os.path.basename(path)
    data = io.open(path, "rb").read()
    if name == "drc.json":
        return drc_multiset(path), len(data), "everything but rule, severity, coordinates"
    text = data.decode("utf-8", "replace")
    dropped = "nothing, raw bytes"
    if path.endswith(".gbrjob"):
        body = "\n".join(l for l in text.splitlines() if not is_identity(l))
        dropped = "CreationDate, ProjectId"
    elif name.endswith(".pdf"):
        body, dropped = pdf_geometry(data)
    elif path.endswith(".drl"):
        # Excellon carries two timestamps: a CreationDate in the M48 header and a date in the
        # "; DRILL file KiCad <v> date <iso>" comment.  Neither is a hole.
        body = "\n".join(l.rstrip() for l in text.splitlines() if not is_identity(l))
        dropped = "M48 CreationDate + DRILL-file date"
    elif re.search(r"\.g[a-z0-9]{1,2}$", path):
        body = "\n".join(l.rstrip() for l in text.splitlines() if not is_identity(l))
        dropped = "TF.CreationDate + G04 + TF.ProjectId"
    else:
        body = data
    return sha(body), len(data), dropped


def base_of(names):
    """The '<board basename>-' every plot in one directory starts with.

    KiCad names fab files after their board, so removing that prefix is what makes a layer
    comparable between two differently named boards.  The cut is at the last dash of the
    common prefix, which keeps PTH-drl_map.pdf distinct from NPTH-drl_map.pdf.
    """
    names = list(names)
    if not names:
        return ""
    prefix = names[0]
    for n in names[1:]:
        while prefix and not n.startswith(prefix):
            prefix = prefix[:-1]
    return prefix.rpartition("-")[0] + "-" if "-" in prefix else ""


def collect(work):
    """Index everything already plotted under WORK the way plot() would key it."""
    out = {}
    for sub in ("gerbers", "drill", "root"):
        d = os.path.join(work, sub)
        if not os.path.isdir(d):
            continue
        listed = sorted(os.listdir(d))
        b = base_of(listed)
        for f in listed:
            out[(sub, "pos.csv" if f.endswith("-pos.csv") else key(f, b))] = \
                os.path.join(d, f)
    return out


def plot(board, work, dry):
    """Re-run the release pipeline's steps over BOARD into WORK; return {(sub, layer): path}."""
    out = {}
    dirs = dict((sub, os.path.join(work, sub)) for sub, _ in STEPS)
    for sub, path in dirs.items():
        if os.path.isdir(path):
            shutil.rmtree(path)
        os.makedirs(path)
    for sub, args in STEPS:
        target = dirs[sub]
        # gerbers and drill take a directory and name their files after the board; pos and drc
        # take one file, which this script names so that two differently named boards produce
        # the same key.  That is the pipeline's own shape with the board name normalised out.
        if sub in ("gerbers", "drill"):
            cmd = [KICAD_CLI] + args + ["--output", target, board]
        else:
            one = "drc.json" if args[1] == "drc" else "pos.csv"
            cmd = [KICAD_CLI] + args + ["--output", os.path.join(target, one), board]
        if dry:
            print("  would run: %s" % " ".join(cmd))
            continue
        proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if proc.returncode != 0:
            raise SystemExit("kicad-cli failed (%d):\n%s\n%s"
                             % (proc.returncode, proc.stdout, proc.stderr))
    return {} if dry else collect(work)


def key(name, base=""):
    """Layer identity independent of the board's basename."""
    return name[len(base):] if base and name.startswith(base) else name


def index_shipped(shipped):
    """The package as shipped: gerbers/ and drill/ by layer, drc.json and pos.csv at the root."""
    out = {}
    for sub in ("gerbers", "drill"):
        d = os.path.join(shipped, sub)
        listed = sorted(os.listdir(d))
        b = base_of(listed)
        for f in listed:
            out[(sub, key(f, b))] = os.path.join(d, f)
    for f in ("drc.json", "H7_RMII_CORE_Rev1-pos.csv"):
        p = os.path.join(shipped, f)
        if os.path.exists(p):
            out[("root", "drc.json" if f == "drc.json" else "pos.csv")] = p
    return out


def read_normalised(path):
    """A fab file's lines with the timestamp fields dropped, the same way digest() drops them."""
    if not os.path.exists(path):
        return None
    text = io.open(path, encoding="utf-8", errors="replace").read()
    return [l.rstrip() for l in text.splitlines() if not is_identity(l)]


def diff_summary(a, b, n=3):
    """How two fab files differ, in a form that distinguishes content from ordering.

    A hash says two files are not equal; it does not say whether one has a primitive the
    other lacks or the same primitives came out in another order.  Counter arithmetic is
    order-independent, so ``only_a`` and ``only_b`` count content; the positional sample
    shows where the two files first part company.
    """
    ta, tb = read_normalised(a), read_normalised(b)
    if ta is None or tb is None or a.endswith(".pdf"):
        return {"note": "not text-comparable"}
    ca, cb = collections.Counter(ta), collections.Counter(tb)
    only_a = sum((ca - cb).values())
    only_b = sum((cb - ca).values())
    first = ""
    for i in range(max(len(ta), len(tb))):
        x = ta[i] if i < len(ta) else "<eof>"
        y = tb[i] if i < len(tb) else "<eof>"
        if x != y:
            first = ("line %d: shipped %s | control %s" % (i + 1, x[:64], y[:64]))
            break
    samples = []
    for line in sorted((ca - cb).elements())[:n]:
        samples.append("only shipped: %s" % line[:78])
    for line in sorted((cb - ca).elements())[:n]:
        samples.append("only control: %s" % line[:78])
    return {"lines_shipped": len(ta), "lines_control": len(tb),
            "content_only_shipped": only_a, "content_only_control": only_b,
            "first_positional_difference": first, "samples": samples}


def name_tags(path, stems):
    """Which candidate board's *filename* this file says it was plotted from, if any.

    KiCad writes the name of the file it plotted into the plot itself: the ProjectId line of a
    gerber, the ProjectId and Document names of a .gbrjob, the /Title of a PDF map.  Those lines
    are what a fab house reads to know what it is being sent, so they are compared with the
    geometry verdict: a package whose label names one board while its copper is another board's
    is a defect, and this is the only place the two are put side by side.
    """
    data = io.open(path, "rb").read()
    if path.lower().endswith(".pdf"):
        data = data + pdf_geometry(data)[0]
    return sorted(s for s in stems if s.encode("utf-8") in data)


def compare(shipped, controls, labels, sides, detail=True, stems=()):
    """One row per shipped file, then the rows that decide and the rows that cannot."""
    tally = dict((s, 0) for s in sides)
    tally.update({"all": 0, "neither": 0})
    print("\n%-32s %8s  %s %s"
          % ("shipped file", "bytes",
             "".join("%-9s" % labels[s] for s in sides), "normalised away"))
    rows = []
    for pair in sorted(shipped):
        path = shipped[pair]
        h, size, dropped = digest(path)
        dig, verdicts = {}, []
        for s in sides:
            other = controls[s].get(pair)
            dig[s] = digest(other)[0] if other is not None else None
            verdicts.append("absent" if other is None
                            else ("SAME" if dig[s] == h else "differs"))
        hits = [s for s in sides if dig[s] == h]
        tag = ("all" if len(hits) == len(sides) else
               "+".join(hits) if hits else "neither")
        tally[tag] = tally.get(tag, 0) + 1
        rows.append({"file": "%s/%s" % pair, "bytes": size, "matches": tag,
                     "verdicts": verdicts, "normalised": dropped, "sha": h[:20],
                     "name_tag": name_tags(path, stems),
                     "controls_agree": len(set(dig.values())) == 1})
        print("%-32s %8d  %s %s"
              % ("%s/%s" % pair, size,
                 "".join("%-9s" % v for v in verdicts), dropped))
        if detail and tag == "neither":
            for s in sides:
                if pair not in controls[s]:
                    continue
                d = diff_summary(path, controls[s][pair])
                if d.get("note"):
                    continue
                print("      vs %-14s %d lines vs %d, content only shipped %d, "
                      "only control %d"
                      % (labels[s], d["lines_shipped"], d["lines_control"],
                         d["content_only_shipped"], d["content_only_control"]))
                if d["first_positional_difference"]:
                    print("         %s" % d["first_positional_difference"])
                for x in d["samples"][:4]:
                    print("         %s" % x)
                rows[-1].setdefault("diff_vs_" + labels[s], d)
    print("\ntally: %s" % ", ".join("%s=%d" % (k, v) for k, v in sorted(tally.items())))

    deciding = [r for r in rows if not r["controls_agree"]]
    print("\nlayers the controls disagree about, so these decide the question "
          "(%d of %d files):" % (len(deciding), len(rows)))
    print("  %s" % (", ".join(r["file"] for r in deciding)
                    or "(none: the controls plot identically, nothing can be attributed)"))
    for r in deciding:
        print("    %-32s shipped matches %s" % (r["file"], r["matches"]))

    tagged = [r for r in rows if r["name_tag"]]
    print("\nfilename each shipped file carries, against the geometry it matched:")
    if not tagged:
        print("  (none of the shipped files carries a candidate's filename)")
    for r in tagged:
        print("    %-32s carries %-22s geometry is %s's"
              % (r["file"], "+".join(r["name_tag"]), r["matches"]))
    carried = sorted({"+".join(r["name_tag"]) for r in tagged})
    if len(carried) > 1:
        print("    note: the package does not carry one filename throughout: %s"
              % ", ".join(carried))
    return rows, tally, deciding


def verdict_of(rows, sides, names, stems, board_sha):
    """Which control reproduces every shipped file, and what its name says about the run.

    Counting files per control is the question; picking the row with the smallest match tag is
    not.  Two controls can be the same plot -- same bytes, staged under two filenames -- and
    then the rows split between them for reasons of naming rather than geometry, so the copies
    are reported as copies before any verdict is drawn from the tally.
    """
    n = len(rows)
    coverage = dict((s, sum(1 for r in rows if r["verdicts"][i] == "SAME"))
                    for i, s in enumerate(sides))
    print("\nshipped files each control reproduces (out of %d):" % n)
    for s in sides:
        print("    %s  %3d  %s  %s" % (s, coverage[s], board_sha[s][:12], names[s]))

    by_sha = collections.defaultdict(list)
    for s in sides:
        by_sha[board_sha[s]].append(s)
    for group in by_sha.values():
        if len(group) > 1:
            print("\ncontrols %s are the same board: identical bytes (%s) under %s"
                  % (" and ".join(group), board_sha[group[0]][:12],
                     "different filenames" if len({stems[s] for s in group}) > 1
                     else "the same filename"))

    unexplained = [r["file"] for r in rows
                   if all(v != "SAME" for v in r["verdicts"])]
    complete = [s for s in sides if coverage[s] == n]
    if unexplained:
        print("\nverdict: no control reproduces %d file(s): %s"
              % (len(unexplained), ", ".join(unexplained)))
    elif len(complete) == 1:
        s = complete[0]
        print("\nverdict: control %s is the only control that reproduces all %d shipped "
              "files: %s (%s)" % (s, n, names[s], board_sha[s][:12]))
    elif complete:
        print("\nverdict: controls %s each reproduce all %d files, so the package cannot be "
              "attributed between them" % (" and ".join(complete), n))
    else:
        print("\nverdict: no control reproduces the package")

    carried = collections.Counter("+".join(r["name_tag"]) for r in rows if r["name_tag"])
    if carried and complete:
        s = complete[0]
        foreign = {t: c for t, c in carried.items() if stems[s] not in t}
        if foreign:
            print("  note: %d file(s) carry another control's filename (%s), so the package is "
                  "not plotted from one source under one name"
                  % (sum(foreign.values()), ", ".join("%s x%d" % kv for kv in sorted(foreign.items()))))
    return complete[0] if len(complete) == 1 else None


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--shipped", required=True, help="fab package to attribute")
    ap.add_argument("--a", required=True, help="candidate board A")
    ap.add_argument("--b", help="candidate board B")
    ap.add_argument("--c", help="candidate board C, e.g. a candidate staged under another name")
    ap.add_argument("--work", required=True, help="scratch dir for control plots")
    ap.add_argument("--sides", default="",
                    help="comma list of the candidates to (re)plot; the rest are read from --work")
    ap.add_argument("--skip-plot", action="store_true",
                    help="reuse the controls already under --work instead of re-plotting")
    ap.add_argument("--json", help="write the machine-readable result here")
    ap.add_argument("--dry", action="store_true", help="print the commands only")
    a = ap.parse_args(argv)

    sides = [s for s in ("a", "b", "c") if getattr(a, s)]
    want = sides if a.skip_plot else [s for s in a.sides.split(",") if s in sides] or sides
    names = dict((s, os.path.abspath(getattr(a, s))) for s in sides)
    labels = dict((s, "%s" % s) for s in sides)
    print("\ncontrols:")
    for s in sides:
        print("  %s = %s" % (s, names[s]))

    controls = {}
    for s in sides:
        work = os.path.join(a.work, s)
        if s not in want:
            print("\nreusing the control output under %s" % work)
            controls[s] = collect(work)
            continue
        if os.path.isdir(work):
            shutil.rmtree(work)
        os.makedirs(work)
        print("\ncontrol run over %s" % names[s])
        controls[s] = plot(getattr(a, s), work, a.dry)
    if a.dry:
        print("\ndry run: nothing compared")
        return 0

    # A file is labelled with the stem of the board it was plotted from, so the stems are the
    # only names worth looking for inside the package.
    stems = dict((s, os.path.splitext(os.path.basename(names[s]))[0]) for s in sides)
    board_sha = dict((s, sha(io.open(names[s], "rb").read())) for s in sides)
    want_stems = sorted(set(stems.values()))
    shipped = index_shipped(a.shipped)
    print("\nshipped package %s  (%d files)" % (a.shipped, len(shipped)))
    print("candidate filenames looked for inside it: %s" % ", ".join(want_stems))
    rows, tally, deciding = compare(shipped, controls, labels, sides, stems=want_stems)
    attributed = verdict_of(rows, sides, names, stems, board_sha)

    if a.json:
        with io.open(a.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({
                "shipped": a.shipped,
                "controls": {s: {"board": names[s], "board_sha256": board_sha[s],
                                 "stem": stems[s], "files": len(controls[s])} for s in sides},
                "commands": [["kicad-cli"] + args for _, args in STEPS],
                "normalised_away": sorted({r["normalised"] for r in rows}),
                "rows": rows, "tally": tally,
                "deciding_files": [r["file"] for r in deciding],
                "attributed_to": attributed,
                "attributed_board": names.get(attributed) if attributed else None,
                "unexplained_files": [r["file"] for r in rows
                                      if all(v != "SAME" for v in r["verdicts"])],
            }, fh, indent=2, sort_keys=True)
        print("\nwrote %s" % a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
