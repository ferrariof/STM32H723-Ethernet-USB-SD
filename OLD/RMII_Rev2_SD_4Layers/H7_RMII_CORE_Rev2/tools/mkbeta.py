r"""Build, gate and deliver the H7_RMII_CORE Rev 1.1 package (beta stage and release stage).

Why this file exists rather than a run of ``hw/export_fab.py``: that script imports the
release generator (whose module scope writes files) and gates the package against the
*release's* declared debt -- one unrouted /TD_P pad and the release's own silk list.
This board carries neither, so its gates are its own, and each one names the measurement
that fixed its expected value.  Every kicad-cli invocation is copied from
``hw/export_fab.py`` of the read-only release (LAYERS and BOM columns from its lines 43-58, plots
from lines 118-160, the renders from 198-202) so the beta package and the shipped release
package can be compared file for file.

Nothing here writes into the read-only release (``RELEASE``, 162_SD\\RMII_SD_Rev1 since the
2026-12-17 reorganisation): it is read for the reference fab set, the netlist comparison, and
``hw/release.py``, the release's own statement of the debt its board may carry.
Two probes answer questions about that release before this script runs -- ``faborigin.py`` on
where the shipped fab package came from, ``relgate.py`` on whether the release's own gate accepts
its own board -- and their JSON is gated below, so a missing answer fails the build rather than
quietly narrowing what this package proves.

Modes::

    py mkbeta.py --dry        print the plan and the head census, run no KiCad
    py mkbeta.py --export     run kicad-cli into OUT (fresh directory) plus the reports
    py mkbeta.py --gate       measure everything and compare with EXPECT; writes only
                              kicad-cli DRC/ERC reports, and only when they are older
                              than the head they describe
    py mkbeta.py --deliver    copy head, fab set, reports, tools and evidence into DEST
    py mkbeta.py --manifest   sha256 every delivered file and embed the gate table

The same script built both folders this project has; the flags are the only difference:

    py mkbeta.py --gate --deliver --manifest
                              # -> RMII_SD_Rev1_1_BETA, the beta stage
    py mkbeta.py --gate --deliver --manifest --dest "C:\Users\Fabio\Nextcloud\Projects\160_H7_RMII\162_SD\RMII_SD_RevII" --docs rev2-docs --stage release --supersedes RMII_SD_Rev1_1_BETA --label "H7_RMII_CORE Rev 1.1 release (RMII_SD_RevII)"
                              # -> RMII_SD_RevII, the release stage: same head, same 93 gates

--gate reads the staged head in HEAD and the read-only release, never DEST: it measures bytes,
not folders.  So the release stage passes or fails on exactly the numbers the beta stage was
measured on, and --dest cannot be used to make a gate greener.

The build folder and a delivered package are two layouts, and ``evidence()`` is how this script
finds its probe JSON in either: probes write beside it, deliver() ships them into ``evidence/``
under names that read better in a package.  A shipped ``tools/mkbeta.py --gate`` therefore
re-measures the package it lives in and passes, while ``--deliver`` from that copy is refused
unless ``--force`` is given, because its --dest and --docs defaults still point at the build
workspace and would rewrite a published stage.
"""
import argparse
import collections
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time


def evidence(built, shipped=None):
    """Locate a probe's JSON: beside this script while building, in ../evidence once delivered.

    The build folder and a delivered package are two layouts.  Probes write their JSON next to
    this script; deliver() ships it into evidence/, renaming the ones that read better there
    (relgate.out.json becomes release-debt-gate.json).  Both names are spelled out instead of
    searched for, so a missing answer stays a missing answer rather than matching a file that
    happens to be nearby.  The build layout is tried first, so a build in the scratch folder
    reads exactly the files it always read.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, built),
                 os.path.join(here, os.pardir, "evidence", shipped or built)):
        if os.path.exists(cand):
            return cand
    return os.path.join(here, built)


def shipped_copy():
    """The package this copy of the builder was delivered inside, or None if this is the build.

    The build holds mkbeta.py in the scratch folder; deliver() puts a copy of it in tools/ inside
    a package, whose root carries a manifest.json naming that package.  The distinction matters
    because a shipped copy's defaults still point at the build workspace: --dest names the beta,
    --docs names a notes folder that only exists where it was built.  Re-measuring with --gate is
    safe from anywhere; --deliver from a shipped copy would rewrite a stage that is published.
    """
    parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(parent, "manifest.json")
    if not os.path.exists(path):
        return None
    try:
        doc = json.load(io.open(path, encoding="utf-8"))
    except (ValueError, OSError):
        return path
    return doc.get("package") or path


TEMP = r"C:\Users\Fabio\AppData\Local\Temp\opencode"
KICAD_CLI = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
HEAD = os.path.join(TEMP, "beta11")
OUT = os.path.join(TEMP, "beta11", "fab")
BOARD = os.path.join(HEAD, "H7_RMII_CORE_Rev1.kicad_pcb")
SCH = os.path.join(HEAD, "H7_RMII_CORE_Rev1.kicad_sch")
PRO = os.path.join(HEAD, "H7_RMII_CORE_Rev1.kicad_pro")
KONNECT_DRC = os.path.join(HEAD, "H7_RMII_CORE_Rev1_drc_betahead.json")
KONNECT_ERC = os.path.join(HEAD, "H7_RMII_CORE_Rev1_erc_betahead.json")
#: the three artifacts the release keeps beside its sources (its own hw\), named as
#: it names them, so a diff of the two packages is a diff of like for like
ROOT_ERC = os.path.join(HEAD, "H7_RMII_CORE_Rev1-erc.json")
ROOT_DRC = os.path.join(HEAD, "H7_RMII_CORE_Rev1-drc.json")
ROOT_PDF = os.path.join(HEAD, "H7_RMII_CORE_Rev1-schematic.pdf")
#: written by the Konnect netlist comparison (tools/mknetdiff.py), proof that the head's
#: netlist still matches the shipped release after the schematic clean-up
NETLIST_DIFF = os.path.join(HEAD, "netlist-vs-release.json")
#: pads.py output: the per-hole reconciliation of board against drill, done with pcbnew.
#: The builder cannot load pcbnew itself (it runs on plain python), so the census is run as
#: a separate probe and gated here; deliver() ships both files as evidence.
RECONCILE_BETA = os.path.join(HEAD, "drill-reconcile.json")
RECONCILE_RELEASE = evidence(
                             "drill-reconcile-release.json", "drill-reconcile-shipped-release.json")
#: Where the shipped package came from, and whether the release passes its own gate.  Both
#: are separate probes (faborigin.py, relgate.py): one re-runs KiCad over three boards, the
#: other loads a module out of the read-only release tree.  Their JSON is gated below, so a
#: missing answer fails the build instead of quietly narrowing what this package proves.
FAB_ORIGIN = evidence("fab-origin.json")
REL_GATE = evidence("relgate.out.json", "release-debt-gate.json")
PROJECT = r"C:\Users\Fabio\Nextcloud\Projects\160_H7_RMII"
#: Where the read-only Rev 1.0 release lives.  The project was reorganised on 2026-12-17: the SD
#: boards moved under 162_SD\ and the non-SD ones under 161_NoSD\, so the release that used to be
#: at RMII_SD_Rev1\ is now at 162_SD\RMII_SD_Rev1\.  The move carried no byte changes - the gated
#: board file is still 16c246d71c91 and relclean still reports 52 of 52 hw/ files identical to the
#: install manifest - but these rows read real files, so every path here had to be re-anchored and
#: the gate re-run.  One constant for the root, so the next move is one edit and not four.
RELEASE = os.path.join(PROJECT, "162_SD", "RMII_SD_Rev1")
REF_FAB = os.path.join(RELEASE, "hw", "fab")
RELEASE_BOARD = os.path.join(RELEASE, "hw", "H7_RMII_CORE_Rev1.kicad_pcb")
#: the pack's own fixed board, the file the release's board file should have become
FIXED_BOARD = os.path.join(PROJECT, "RMII_SD_Rev1_FIX", "fixed-board",
                           "H7_RMII_CORE_Rev1.kicad_pcb")
#: the release's own statement of the debt its board may carry, graded by relgate.py
REL_MODULE = os.path.join(RELEASE, "hw", "release.py")
#: Konnect's own run_drc over a staged copy of the released board file and over this head,
#: taken 2026-12-17 with limit=400 and read by measure().  Konnect writes no `type` on a row
#: but does write `rule`, so the histogram is built on `rule`.
KONNECT_REL_DRC = evidence(
                           "konnect-release-board-drc.json", "released-board-konnect-drc.json")
KONNECT_HEAD_DRC_TODAY = evidence(
                                  "konnect-beta-head-drc-today.json", "beta-head-konnect-drc-recheck.json")
#: the segment both tools blame, named by its own UUID in Konnect's rows and read back out of
#: each board file's text by uuid_layer()
RXD0M_SEG_UUID = "de05c791-f76f-403f-bd65-21ea591c5883"
#: RMII_SD_Rev1_FIX's record of what the project looked like when the pack was installed.  Its
#: "hw/" entries are the release file by file, so they are what `release_clean` hashes to show
#: this build wrote nothing into the read-only release.
PACK_MANIFEST = os.path.join(PROJECT, "RMII_SD_Rev1_FIX", "install-manifest-refreshed.json")
#: Where --deliver writes.  One script and one gate table built both stages of this board:
#: --dest retargets the folder, --docs the folder the notes are copied from, --label and --stage
#: what manifest.json records about which stage a folder is, --supersedes what it replaces.
#: Nothing else differs between the stages, which is the point: the release head is the same
#: bytes the beta head was measured on, so a release that fails a gate the beta passed is a bug.
DEST = os.path.join(PROJECT, "RMII_SD_Rev1_1_BETA")
DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "beta-docs")
LABEL = "H7_RMII_CORE Rev 1.1 beta"
STAGE = "beta"
SUPERSEDES = ""

#: from export_fab.py:43-49 -- named on the command line, never taken from the project
LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu", "F.Paste", "B.Paste", "F.Mask", "B.Mask",
          "F.Silkscreen", "B.Silkscreen", "Edge.Cuts", "Dwgs.User", "Cmts.User",
          "Eco2.User", "Margin"]
#: from export_fab.py:55-58
BOM_FIELDS = "Item,Reference,Value,Footprint,MPN,MF,DNP,Description".split(",")
BOM_LABELS = ["Item", "Refs", "Value", "Footprint", "Manufacturer Part",
              "Manufacturer", "DNP", "Description"]

#: Every expected value below is a measurement, and says so.  None of them is a wish.
EXPECT = {
    "segments": 1237,            # boardcensus.py on a735f8e08498 after +9 tracks
    "vias": 130,                 # boardcensus.py: 129 + the /TD_P via
    "zones": 3,
    "footprints": 73,
    "tdp_track_at_u4_21": True,  # segnet11.py: track starting (10.13, 25.6191)
    # faces.py on the three boards, 2026-12-16, shown text only:
    #   Rev 1.1 as saved  73 F.SilkS blocks all declaring "Corbel Light"
    #   beta head         73 F.SilkS blocks, 0 faces, 73 stroke; 146 F.Fab faces left in
    #   shipped release   73 F.SilkS blocks, 0 faces, 73 stroke; 0 F.Fab faces
    # The clean-up touches silk, so F.Fab keeps the user's font; it is not in LAYERS and
    # never reaches a plot, which the identical F_Silkscreen.gto below proves.
    "silk_shown_faces": 0,
    "silk_shown_stroke": 73,
    "silk_shown_blocks": 73,
    "fab_shown_faces": 146,
    "korbel_total": 146,         # the F.Fab fields only; nothing fabricated
    "release_silk_shown_faces": 0,
    "release_silk_shown_stroke": 73,
    "release_silk_shown_blocks": 73,
    "konnect_drc_errors": 0,
    "konnect_drc_warnings": 148,
    "konnect_drc_hist": {"silk_overlap": 48, "silk_over_copper": 100},
    "konnect_unconnected": 0,
    "konnect_parity": 0,
    "konnect_erc_rows": 1,
    "cli_drc_errors": 0,
    "cli_drc_hist": {"silk_overlap": 48, "silk_over_copper": 100},
    # probe_erc.json on the head schematic, 2026-12-16: kicad-cli reports two rows, both
    # pin_to_pin on U2 pin 48 / pin 73.  The project's ERC exclusion (kicad_pro, key
    # pin_to_pin|173990|138430|7ca4293b...|ba973d05...) is honoured for the "Conflict
    # problem between pins" row, which comes back excluded with the VCAP comment, and is
    # not honoured for the "Pins of type Power output and Power output are connected" row.
    # Konnect suppresses excluded rows, which is why its report has one row, not two.
    "cli_erc_rows": 2,
    "cli_erc_severities": {"error": 1, "warning": 1},
    "cli_erc_types": {"pin_to_pin": 2},
    "cli_erc_items": ["Symbol U2 Pin 48 [VCAP, Power output, Line]",
                      "Symbol U2 Pin 73 [VCAP, Power output, Line]"],
    "cli_erc_waived_rows": 1,
    "silk_regions_under_0p08mm": 0,
    "silk_min_stroke_mm": 0.12,  # the thinnest stroked width the layer draws with
    # drillwhy.py 2026-12-16: the two PTH files differ by exactly one line.  The Rev 1.1
    # routing moved two vias -- (9.268, 31.448) -> (8.8, 31.311) and (10.124, 24.704) ->
    # (10.135, 24.711) -- and deleted the via at (25.63, 32.74): 131 vias -> 130 (viafind.py).
    # As drilled, the beta gains the hole at (10.135, 24.711) and loses none; pads.py names the
    # objects behind that, and its output is quoted in BETA-NOTES rather than here.  This is
    # not the pack's story that Rev 1.1 routing "cleared the release's two shorts": the released
    # board file measures 7 error rows, two of them tracks_crossing on /RXD0_M, and relgate.py's
    # "released-board-file" row is where that is measured.
    "drill_pth_delta_vs_release": 1,
    "drill_pth_only_beta": [[10.135, 24.711]],
    "drill_pth_only_release": [],
    "drill_npth_delta_vs_release": 0,   # 4 unplated holes, untouched
    "drill_npth_only": [],
    # board_drill_audit(): does a board agree with the drill file exported from it?
    # The beta reconciles: 130 vias, every one of them drilled.  The shipped release does
    # not, and that is a finding about the release, not about the beta: its fab drill was
    # exported from the rebuild board 607410de15c0 (129 vias, 0 undrilled, and its own 61
    # pad holes), which is also the board the pack's stale 149/1 DRC and 129-via numbers
    # came from.  Drilled as released, three plated holes would be missing.
    "beta_vias_undrilled": [],
    "beta_holes_beyond_vias": 61,       # 53 pad holes + 8 slot ends from 4 oval-drill pads
    "release_vias_undrilled": [
        "/RXD0_M @ (25.63, 32.74)",
        "/TD_P @ (10.123613, 24.703823)",
        "3V3 @ (9.267655, 31.448306)",
    ],
    "release_holes_beyond_vias": 62,    # the same 61 plus 3V3 at (8.8005, 31.3115)
    # pads.py under pcbnew 10.0.8, 2026-12-17: every hole matched to the object that makes
    # it, in both directions, slot midpoints against pad centres.
    #   beta head    130 vias + 57 plated pad holes = 187 plated features, all matched,
    #                4 of them routed slots; 4 unplated holes, all matched
    #   release      131 vias + 57 = 188 features against 186 drilled: three vias have no
    #                hole and one hole has no via
    "reconcile_beta_objects_pth": 187,
    "reconcile_npth_objects": 4,
    "reconcile_beta_slots": 4,
    "reconcile_release_no_hole": [
        "via /RXD0_M @ (25.63, 32.74)",
        "via /TD_P @ (10.123613, 24.703823)",
        "via 3V3 @ (9.267655, 31.448306)",
    ],
    "reconcile_release_no_object": [[8.8, 31.311]],
    "pos_refs_vs_release": 0,    # placement is not part of this change
    #: the shipped package's provenance (faborigin.py).  22 is every file in the package; the
    #: counts are how many of those each control board reproduces when re-plotted with the
    #: release pipeline's own commands.  A control at 22 with the released board at 15 is what
    #: says the shipped copper is not the released board's.
    "fab_origin": {"files": 22, "controls": {"a": 15, "b": 21, "c": 22},
                   "unexplained": 0, "deciding": 8},
    #: the release's own declaration (its hw/release.py) applied to four DRC reports by
    #: relgate.py.  Verdicts: "matches" is the declared state, "debt_closed" is a board better
    #: than the declaration, "refused" is a board the declaration will not accept.
    "release_gate": {"declared_unrouted": 1, "declared_silk": 148, "max_unrouted": 1,
                     "verdicts": {"shipped-release-fab-package": "matches",
                                  "released-board-file": "refused",
                                  "rebuild-board": "matches",
                                  "beta-head": "debt_closed"},
                     "released_board_errors": 7},
    #: the read-only release, hashed against RMII_SD_Rev1_FIX/install-manifest-refreshed.json.
    #: Every entry it lists under hw/ still hashes as the pack recorded it, which is the proof
    #: this build never wrote into the release tree -- including the __pycache__ an early probe
    #: produced when it first imported release.py, because a manifest cannot see a file that was
    #: created and then deleted.  The newest mtime is recorded for that reason too: it predates
    #: this work, so nothing was left behind either.
    "release_clean": {"listed": 52, "identical": 52, "differ": [], "missing": []},
    #: track_crossings() and stroke_spanning(), measured 2026-12-17.  The released board file's two
    #: error rows that a zone refill does not remove (refillsrc.py: 155/7 to 150/2) are two hard
    #: shorts: its /RXD0_M run is routed on B.Cu and crosses the B.Cu runs of /PB7 and /PB9 at the
    #: points below.  The same nine segments with the same coordinates on In2.Cu cross nothing, and
    #: that is what the pack's fixed board, the rebuild board, this head and both fab packages
    #: carry -- the shipped gerbers are right, the shipped board file is not.
    "crossings": {"beta_head": [],
                  "release_board": [["/PB7", "/RXD0_M", "B.Cu", 21.6722, 32.296],
                                    ["/PB9", "/RXD0_M", "B.Cu", 22.4459, 32.296]]},
    #: strokes drawn along y 32.296 between x 19.5012 and 24.1211: the run is on the inner layer
    #: in the copper the fab was given, in the released package and in this one alike.
    "rxd0m_plot": {"beta_b_cu": 0, "beta_in2_cu": 1,
                   "release_b_cu": 0, "release_in2_cu": 1},
    #: Konnect's own run_drc, limit=400, over a staged copy of the released board file, measured
    #: 2026-12-17: row for row what kicad-cli's plain run says.  An earlier run of mine recorded
    #: 150 rows / 2 errors here and BETA-NOTES 9 published that; it does not reproduce, so the
    #: section keeps the correction.  What does survive the re-measurement, gated from the report
    #: file Konnect wrote, is that its rows carry no `type` (so a histogram has to be built on
    #: `rule`), that the two crossing rows name the same nets, layer and segment UUID kicad-cli
    #: blames, and that its row `pos` is the first offending item's position rather than the
    #: intersection.  Its `limit` defaults to 50, and `truncated`, `zones_refilled` and `source` are
    #: response-only: the file keeps just the four keys gated below, so those three cannot be
    #: re-checked from evidence and are described as response values, not asserted as ones.
    "konnect_release": {"rows": 155, "errors": 7, "warnings": 148, "unconnected": 0,
                        "top_keys": ["schematic_parity", "schematic_parity_diagnostic",
                                     "unconnected_items", "violations"],
                        "parity_checked": False, "parity_diagnostic": True,
                        "hist": {"clearance": 4, "hole_clearance": 1, "tracks_crossing": 2,
                                 "silk_overlap": 48, "silk_over_copper": 100},
                        "cross_rows": [["/PB7", "/RXD0_M", "B.Cu", 21.6722, 23.3057],
                                       ["/PB9", "/RXD0_M", "B.Cu", 22.4459, 24.4572]],
                        "cross_shared_uuids": [RXD0M_SEG_UUID]},
    #: the same head measured twice by Konnect on the same day as the release board above, so the
    #: agreement in BETA-NOTES 9 cannot be a difference in when one of the two was run.  Its report
    #: has no diagnostic key and parity is [], the checked zero: the schematic was beside it.
    "konnect_head_recheck": {"rows": 148, "errors": 0, "warnings": 148,
                             "top_keys": ["schematic_parity", "unconnected_items", "violations"],
                             "parity_checked": True, "parity_diagnostic": False,
                             "hist": {"silk_overlap": 48, "silk_over_copper": 100}},
    #: uuidlayer.py: the object KiCad itself names, read out of each file's own text by UUID alone.
    #: One object, identical endpoints, B.Cu in the release and In2.Cu in the pack's fixed board -
    #: the layer move proven per object rather than by counting.  It is absent from this head and
    #: from the rebuild board, whose re-routing gave that run new objects: the identity proof is
    #: release against fixed board, the crossing proof is the geometry in `crossings` above.
    "rxd0m_object": {"release": [["/RXD0_M", "B.Cu", 19.5012, 32.296, 24.1211, 32.296]],
                     "fixed": [["/RXD0_M", "In2.Cu", 19.5012, 32.296, 24.1211, 32.296]],
                     "beta_head": [], "control": []},
    "bom_ref_delta_vs_release": 0,
}


def sha(path, n=12):
    return hashlib.sha256(io.open(path, "rb").read()).hexdigest()[:n]


def read(path):
    return io.open(path, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")


def run(args, what):
    proc = subprocess.run(args, capture_output=True, text=True)
    out = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode:
        raise RuntimeError("%s failed rc %d:\n%s" % (what, proc.returncode, out))
    return out.strip()


def text_faces(path):
    """Face declarations per layer, counting only text that is actually shown.

    The clean-up deletes a "(face ...)" declaration so the block falls back to the stroke
    font.  Whether that worked is a question about *silk*: the same board carries F.Fab
    text, which is not plotted by this package (F.Fab is not in LAYERS), and a whole-file
    count of "(face" therefore says nothing about the fix.  Blocks are read
    parenthesis-balanced because the face lives inside (effects (font ...)) of a
    (property "Reference" ...), which a per-line regex cannot see.
    """
    t = read(path)
    out = {"silk_shown_faces": 0, "silk_shown_stroke": 0, "fab_shown_faces": 0,
           "silk_shown_blocks": 0, "hidden_blocks": 0}
    for m in re.finditer(r"\((?:gr_text|fp_text|property|text)\b", t):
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
        lay = lay.group(1) if lay else ""
        face = re.search(r'\(face\s+"([^"]+)"', blk)
        if "(hide yes)" in blk:
            out["hidden_blocks"] += 1
            continue
        if "SilkS" in lay:
            out["silk_shown_blocks"] += 1
            out["silk_shown_faces" if face else "silk_shown_stroke"] += 1
        elif "Fab" in lay and face:
            out["fab_shown_faces"] += 1
    return out


def board_census(path):
    t = read(path)
    c = {
        "bytes": os.path.getsize(path), "sha": sha(path),
        "segments": len(re.findall(r"\(segment[\s(]", t)),
        "vias": len(re.findall(r"\(via[\s(]", t)),
        "zones": len(re.findall(r"\(zone[\s(]", t)),
        "footprints": len(re.findall(r"\(footprint ", t)),
        "tdp_track_at_u4_21": "(start 10.13 25.6191)" in t,
        "korbel_total": t.count("Corbel"),
    }
    c.update(text_faces(path))
    return c


def drill_hits(path):
    """(hole positions, Counter of (x, |y|)) as drilled.

    Every X..Y.. pair counts, including both ends of a G85 routed slot.  Those are not
    double-counted holes: four pads here are drilled oval -- (drill oval 0.6 1.2) twice and
    (drill oval 0.6 1.7) twice -- and Excellon routes a slot as Xstart Ystart G85 Xend Yend,
    so 191 positions belong to 187 drilled features and 183 board objects plus 4 slot ends.
    pads.py names every one of them with pcbnew; the earlier one-line-one-hole reading
    under-counted both boards by four.  Y is compared as an absolute value because the
    Excellon output negates the board's Y axis (measured: the beta via at (10.135, +24.711)
    drills as X10.135Y-24.711).
    """
    n, coords = 0, collections.Counter()
    for line in read(path).splitlines():
        for m in re.finditer(r"X(-?[\d.]+)Y(-?[\d.]+)", line):
            n += 1
            coords[(round(float(m.group(1)), 3), round(abs(float(m.group(2))), 3))] += 1
    return n, coords


def via_positions(path):
    """[(x, y, net)] for every (via ...) block, parenthesis-balanced.

    Nets are read here because the fab question is never "is there a hole" but "which net
    loses it": this generator's boards write (net "NAME"), KiCad's own writer (net N "NAME").
    """
    t = read(path).replace("\r\n", "\n")
    out = []
    for m in re.finditer(r"\(via[\s(]", t):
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
        at = re.search(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)", blk)
        net = re.search(r'\(net\s+(?:\d+\s+)?"([^"]*)"', blk)
        if at:
            out.append((float(at.group(1)), abs(float(at.group(2))),
                        net.group(1) if net else "?"))
    return out


def drill_positions(path):
    """Every drilled position, both ends of a G85 routed slot included."""
    pts = []
    for line in read(path).splitlines():
        for m in re.finditer(r"X(-?[\d.]+)Y(-?[\d.]+)", line):
            pts.append((float(m.group(1)), abs(float(m.group(2)))))
    return pts


TOL_MM = 0.0025  # the drill file rounds to the micrometre, so 1 um is the same hole


def board_drill_audit(board, pth):
    """Do a board and the drill file exported from it agree about the plated holes?

    The one-directional test a fab cares about is "does every via on the board get a hole",
    which needs no pad geometry at all.  The other direction is reported as a count: the
    holes that are not vias are pad holes, plus the two ends of each routed slot, which
    pads.py names object by object with pcbnew.
    """
    vias, pts = via_positions(board), drill_positions(pth)

    def same(a, b):
        return abs(a[0] - b[0]) <= TOL_MM and abs(a[1] - b[1]) <= TOL_MM

    undrilled = sorted("%s @ (%s, %s)" % (n, x, y) for x, y, n in vias
                       if not any(same((x, y), p) for p in pts))
    return {"board": sha(board), "pth": sha(pth), "vias": len(vias),
            "positions": len(pts), "undrilled_vias": undrilled,
            "holes_beyond_vias": sum(1 for p in pts
                                     if not any(same(p, (x, y)) for x, y, _ in vias))}


def read_reconcile(path):
    """The pcbnew hole census from pads.py, keyed by plating kind, or None.

    None is not a pass: gate() fails on it, because a package whose holes nobody counted
    with the same API the drill generator uses is a package whose holes were never counted.
    """
    if not os.path.exists(path):
        return None
    by_kind = {}
    for entry in json.loads(read(path)):
        by_kind[entry["kind"]] = entry
    return by_kind


def release_clean():
    """Hash the read-only release's hw tree against the pack's install manifest.

    RMII_SD_Rev1_FIX/install-manifest-refreshed.json records the project as the pack installed
    it, file by file.  Its "hw/" entries are the release and resolve inside RELEASE - since the
    2026-12-17 reorganisation, 162_SD\\RMII_SD_Rev1: the project also has a root hw\\ belonging to
    the earlier H7_RMII_CORE design, whose generators differ from the release's, so resolving
    those entries against the project root would hash a different design and prove nothing.  Only
    the hw/ entries are used here -- they are the tree this build must not touch, and one changed
    byte in any of them fails the gate.  A wrong root does not pass quietly either: every entry
    comes back missing, which is how the folder move showed up as a failure rather than a green
    row.
    """
    if not os.path.exists(PACK_MANIFEST):
        return None
    man = json.load(io.open(PACK_MANIFEST, encoding="utf-8"))
    out = {"manifest": PACK_MANIFEST.replace(PROJECT + os.sep, ""),
           "manifest_sha256": sha(PACK_MANIFEST),
           "listed": 0, "identical": 0, "differ": [], "missing": [], "newest": ""}
    for rel, row in sorted(man["files"].items()):
        if not rel.startswith("hw/"):
            continue
        out["listed"] += 1
        path = os.path.join(RELEASE, rel.replace("/", os.sep))
        if not os.path.exists(path):
            out["missing"].append(rel)
            continue
        when = datetime.datetime.fromtimestamp(os.stat(path).st_mtime)
        out["newest"] = max(out["newest"], when.isoformat(timespec="seconds"))
        if sha(path, 64) == row["sha256"]:
            out["identical"] += 1
        else:
            out["differ"].append(rel)
    return out


def csv_refs(path):
    """{ref: (x, y, rot, side)} from a KiCad position file, columns found by header."""
    lines = read(path).splitlines()
    head = [h.strip('"').lower() for h in lines[0].split(",")]

    def col(*names):
        for n in names:
            if n in head:
                return head.index(n)
        raise KeyError("%s not in %s" % (names, head))

    i_ref, i_x, i_y = col("ref", "designator"), col("posx", "mid x"), col("posy", "mid y")
    i_rot, i_side = col("rot", "rotation"), col("side")
    out = {}
    for line in lines[1:]:
        cells = [c.strip('"') for c in line.split(",")]
        if len(cells) > i_side:
            out[cells[i_ref]] = (cells[i_x], cells[i_y], cells[i_rot], cells[i_side])
    return out


def bom_refs(path):
    """The set of designators a grouped BOM row expands to, plus its value and footprint."""
    lines = read(path).splitlines()
    head = [h.strip('"').lower() for h in lines[0].split(",")]
    i_refs = head.index("refs")
    i_val = head.index("value")
    i_fp = head.index("footprint")
    seen = {}
    for line in lines[1:]:
        cells = [c.strip('"') for c in line.split(",")]
        if len(cells) <= i_fp:
            continue
        for tok in cells[i_refs].split(","):
            tok = tok.strip()
            if not tok:
                continue
            if "-" in tok and tok.split("-")[0].isalpha():
                a, b = tok.split("-")
                stem = "".join(c for c in a if c.isalpha())
                for i in range(int(a[len(stem):]), int(b[len(stem):]) + 1):
                    seen["%s%d" % (stem, i)] = (cells[i_val], cells[i_fp])
            else:
                seen[tok] = (cells[i_val], cells[i_fp])
    return seen


def gerber_events(path):
    """Draw/flash/region census plus feature sizes -- the printability numbers."""
    text = read(path)
    defs = {}
    for am in re.finditer(r"%ADD(\d+)([A-Za-z][^*]*)\*%", text):
        dims = [float(v) for v in re.findall(r"-?\d+\.?\d*", am.group(2))]
        defs[am.group(1)] = (am.group(2).split(",")[0], dims)
    cur = None
    in_region, pts = False, []
    widths, thick = {}, []
    draws = flashes = regions = 0

    def close():
        """Mean thickness of a filled ring: 2 * area / perimeter.

        For a long thin outline that is the width of the line it encloses, which is the
        quantity DRC's min_text_thickness is about.  Deriving it as abs(cross) / perimeter
        is the same thing with the area halves cancelled -- written out wrong here it
        over-reports glyph thickness by a factor of two.
        """
        if len(pts) < 3:
            return
        a = p = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            a += x1 * y2 - x2 * y1
            p += ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        if p:
            thick.append(abs(a) / p)

    x = y = 0.0
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("G36"):
            in_region, pts, regions = True, [(x, y)], regions + 1
            continue
        if s.startswith("G37"):
            close()
            in_region = False
            continue
        sel = re.fullmatch(r"D(\d{2,})\*", s)
        if sel:
            cur = sel.group(1)
            continue
        mx, my = re.search(r"X(-?[\d.]+)", s), re.search(r"Y(-?[\d.]+)", s)
        nx = float(mx.group(1)) if mx and "." in mx.group(1) else (
            int(mx.group(1)) / 1e6 if mx else x)
        ny = float(my.group(1)) if my and "." in my.group(1) else (
            int(my.group(1)) / 1e6 if my else y)
        if s.endswith("D03*"):
            flashes += 1
        elif s.endswith("D01*"):
            draws += 1
            if in_region:
                pts.append((nx, ny))
            elif cur in defs:
                tpl, dims = defs[cur]
                d = dims[0] if tpl == "C" and dims else (min(map(abs, dims)) if dims else 0)
                if d:
                    widths[round(d, 3)] = widths.get(round(d, 3), 0) + 1
        x, y = nx, ny
    return {"bytes": os.path.getsize(path), "draws": draws, "flashes": flashes,
            "regions": regions, "stroke_widths": widths,
            "min_stroke": min(widths) if widths else None,
            "regions_under_0p08": sum(1 for t in thick if t < 0.08),
            "thinnest_region": round(min(thick), 4) if thick else None}


def _block_end(t, start):
    """Index just past the parenthesised block beginning at `start`."""
    depth, i = 0, start
    while i < len(t):
        if t[i] == "(":
            depth += 1
        elif t[i] == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(t)


def _cross(p1, p2, p3, p4):
    """The point where segments p1-p2 and p3-p4 meet, or None when they do not."""
    d = (p2[0] - p1[0]) * (p4[1] - p3[1]) - (p2[1] - p1[1]) * (p4[0] - p3[0])
    if abs(d) < 1e-12:
        return None
    t = ((p3[0] - p1[0]) * (p4[1] - p3[1]) - (p3[1] - p1[1]) * (p4[0] - p3[0])) / d
    u = ((p3[0] - p1[0]) * (p2[1] - p1[1]) - (p3[1] - p1[1]) * (p2[0] - p1[0])) / d
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return (round(p1[0] + t * (p2[0] - p1[0]), 4), round(p1[1] + t * (p2[1] - p1[1]), 4))
    return None


def track_crossings(path):
    """Same-layer, different-net track intersections: the shorts DRC calls tracks_crossing.

    Segments that only share an endpoint are skipped, because that is a butt joint the netlist may
    authorise.  This is the one error class a stale zone fill cannot manufacture, so the beta head's
    own copper is measured here instead of taken from a report.  crosschk.py 2026-12-17: the
    released board file measures 2, the beta head, the pack's fixed board and the rebuild board
    measure 0.
    """
    t = read(path)
    tracks = []
    for m in re.finditer(r"\(segment[\s(]", t):
        blk = t[m.start():_block_end(t, m.start())]
        lay = re.search(r'\(layer "([^"]*)"\)', blk)
        net = re.search(r'\(net (?:\d+ )?"([^"]*)"\)', blk)
        pts = re.findall(r"\((?:start|end)\s+(-?[\d.]+)\s+(-?[\d.]+)\)", blk)
        if lay and net and len(pts) == 2:
            tracks.append((net.group(1), lay.group(1), [(float(a), float(b)) for a, b in pts]))
    hits = []
    for i, (na, la, (a1, a2)) in enumerate(tracks):
        for nb, lb, (b1, b2) in tracks[i + 1:]:
            if na == nb or la != lb or a1 in (b1, b2) or a2 in (b1, b2):
                continue
            p = _cross(a1, a2, b1, b2)
            if p:
                # Nets sorted, so the result describes the short and not the order the two tracks
                # happen to be stored in.
                hits.append(sorted([na, nb]) + [la, p[0], p[1]])
    return sorted(hits)


#: the /RXD0_M run the layer question is about: y, and the x extent of its long horizontal segment
RXD0_M_RUN = (32.2960, 19.5012, 24.1211)


def stroke_spanning(path, y_mm, x_from, x_to, tol=0.0025):
    """How many strokes a gerber draws along y_mm covering x_from..x_to.

    Coordinates in a Gerber are cumulative -- KiCad writes the compact form, so a block may change
    only X -- and a stroke must be read as previous point to current point.  Asking this of the
    plotted copper says which layer the fab was told about, which is not the same question as what
    the board file says (layerchk.py: the run is on In2_Cu.g2, not on B_Cu.gbl).
    """
    text = read(path)
    x = y = cur = None
    hits = 0
    for block in text.split("*"):
        s = block.strip()
        if not s or s.startswith("%") or s.startswith("G04"):
            continue
        mx, my = re.search(r"X(-?\d+)", s), re.search(r"Y(-?\d+)", s)
        if mx:
            x = int(mx.group(1)) / 1e6
        if my:
            y = int(my.group(1)) / 1e6
        if x is None or y is None:
            continue
        if s.endswith("D01") and cur is not None:
            if (abs(abs(cur[1]) - y_mm) < tol and abs(abs(y) - y_mm) < tol
                    and min(cur[0], x) - tol <= x_from and max(cur[0], x) + tol >= x_to):
                hits += 1
        cur = (x, y) if s.endswith(("D01", "D02")) else cur
    return hits


def uuid_layers(path, want):
    """Every track segment in a board with a given UUID, as net, layer and endpoints.

    A UUID is KiCad's own object identity, and its DRC rows name the objects they blame by it, so
    this answers "the track the checker points at - which copper is it on?" without any inference
    from geometry.  Two boards, one UUID, one differing field is the strongest form the layer
    question has (uuidlayer.py 2026-12-17).
    """
    t = read(path)
    hits = []
    for m in re.finditer(r"\(segment[\s(]", t):
        blk = t[m.start():_block_end(t, m.start())]
        if want not in blk:
            continue
        lay = re.search(r'\(layer "([^"]*)"\)', blk)
        net = re.search(r'\(net (?:\d+ )?"([^"]*)"\)', blk)
        pts = re.findall(r"\((?:start|end)\s+(-?[\d.]+)\s+(-?[\d.]+)\)", blk)
        if lay and net and len(pts) == 2:
            hits.append([net.group(1), lay.group(1)]
                        + [float(c) for p in pts for c in p])
    return sorted(hits)


def konnect_report(path):
    """Konnect's own DRC JSON as rows, a histogram, and how it got them.

    Its rows carry no `type`, so the histogram is keyed on `rule`; `truncated` and `limit` say
    whether the list is complete (the default limit is 50, so a naive call truncates);
    `zones_refilled` and `source` say whether it re-poured copper or read what was saved.  The
    crossing rows are reduced to nets, layer and the position the row itself reports, which turns
    out to be the first offending item's position, not the intersection.
    """
    d = json.load(io.open(path, encoding="utf-8"))
    rows = d.get("violations") or []
    hist = collections.Counter(r.get("rule") or "NO-RULE" for r in rows)
    cross, shared = [], collections.Counter()
    for r in rows:
        if r.get("rule") != "tracks_crossing":
            continue
        items = r.get("items") or []
        nets = sorted((re.match(r"Track \[([^\]]+)\]", i.get("description") or "").group(1)
                       for i in items if (i.get("description") or "").startswith("Track [")))
        layers = sorted({i.get("layer") or "?" for i in items})
        pos = r.get("pos") or {}
        cross.append(nets + [layers[0] if len(layers) == 1 else layers,
                             round(pos.get("x", 0), 4), round(pos.get("y", 0), 4)])
        for i in items:
            shared[i.get("uuid") or "?"] += 1
    return {
        "rows": len(rows),
        "errors": sum(1 for r in rows if r.get("severity") == "error"),
        "warnings": sum(1 for r in rows if r.get("severity") == "warning"),
        # What the report file itself contains.  Note the asymmetry this exposes: `limit`,
        # `truncated`, `zones_refilled` and `source` are in Konnect's response but are not written
        # into the file it outputs, so they cannot be re-checked from the evidence kept here - only
        # the rows below can.  A checked zero and an unchecked one are distinguishable in the file:
        # schematic_parity is [] with no diagnostic when the netlist was read, null with a
        # diagnostic when it was not.
        "top_keys": sorted(d.keys()),
        "parity_checked": isinstance(d.get("schematic_parity"), list),
        "parity_diagnostic": bool(d.get("schematic_parity_diagnostic")),
        "truncated": d.get("truncated"),
        "zones_refilled": d.get("zones_refilled"),
        "source": d.get("source"),
        "unconnected": len(d.get("unconnected_items") or []),
        "categories_not_reported": sorted(d.get("categories_not_reported") or []),
        "hist": dict(sorted(hist.items())),
        "cross_rows": sorted(cross),
        "cross_shared_uuids": sorted(u for u, n in shared.items() if n > 1),
    }


def normalized_sha(path):
    """Plot identity ignoring only the two lines that record when the plot was made."""
    keep = [l.rstrip() for l in read(path).splitlines()
            if not (l.startswith("%TF.CreationDate") or l.startswith("G04 Created by"))]
    return hashlib.sha256("\n".join(keep).encode("utf-8")).hexdigest()[:12]


def kicad_report(path):
    """Read a kicad-cli JSON report by its real shape: DRC rows sit at the top level,
    ERC rows are nested one per sheet, and a waived row carries excluded=true."""
    d = json.load(io.open(path, encoding="utf-8"))
    rows = list(d.get("violations") or [])
    for sheet in d.get("sheets") or []:
        rows += sheet.get("violations") or []
    by_type, by_sev, items = {}, {}, []
    waived = 0
    for r in rows:
        kind = r.get("type") or r.get("rule") or "?"
        by_type[kind] = by_type.get(kind, 0) + 1
        sev = r.get("severity", "?")
        by_sev[sev] = by_sev.get(sev, 0) + 1
        if r.get("excluded"):
            waived += 1
        for it in r.get("items") or []:
            items.append(it.get("description") or "")
    return {
        "rows": len(rows), "by_type": by_type, "by_severity": by_sev,
        "waived_rows": waived,
        "unconnected": len(d.get("unconnected_items") or []),
        "parity_rows": len(d.get("schematic_parity") or []),
        "item_texts": sorted(set(items)) if len(rows) <= 8 else [],
        "comments": sorted({r.get("comment") for r in rows if r.get("comment")}),
        "ignored_checks": sorted(i.get("key") for i in d.get("ignored_checks") or []),
        "included_severities": d.get("included_severities"),
        "kicad_version": d.get("kicad_version"), "schema": d.get("$schema"),
    }


def paths():
    return {"gerbers": os.path.join(OUT, "gerbers"),
            "drill": os.path.join(OUT, "drill"),
            "render": os.path.join(OUT, "render")}


#: the two report commands measure() needs, spelled once here so --gate can re-run a
#: report whose artifact is older than the board or schematic it describes
drc_args = ["pcb", "drc", "--severity-all", "--schematic-parity", "--format", "json",
            "--output", ROOT_DRC, BOARD]
erc_args = ["sch", "erc", "--severity-all", "--format", "json", "--output", ROOT_ERC, SCH]


def pick_report(preferred, generated, args, what):
    """Use a kicad-cli report from this run if it is there, otherwise run kicad-cli.

    A gate that reads a report file it did not just make can pass against a stale plot,
    which is the failure mode this whole package is built to avoid, so the artifact has
    to be at least as new as the board or schematic it was made from.
    """
    if os.path.exists(preferred) and os.path.getmtime(preferred) >= max(
            os.path.getmtime(BOARD), os.path.getmtime(SCH)):
        return preferred
    run([KICAD_CLI] + args, what)
    return generated


def steps():
    """The package recipe: one entry per kicad-cli call, shared by --dry and --export."""
    p = paths()
    out = [
        (["pcb", "export", "gerbers", "--layers", ",".join(LAYERS),
          "--subtract-soldermask", "--check-zones", "--output", p["gerbers"], BOARD],
         "gerbers"),
        (["pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
          "--drill-origin", "absolute", "--excellon-separate-th", "--generate-map",
          "--map-format", "pdf", "--output", p["drill"], BOARD], "drill"),
        (["pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
          "--exclude-dnp", "--output", os.path.join(OUT, "H7_RMII_CORE_Rev1-pos.csv"),
          BOARD], "position"),
        (["sch", "export", "bom", "--fields", ",".join(BOM_FIELDS), "--labels",
          ",".join(BOM_LABELS), "--group-by", "Value,MPN,MF,Footprint",
          "--sort-field", "Reference",
          "--output", os.path.join(OUT, "H7_RMII_CORE_Rev1-bom.csv"), SCH], "bom"),
        (["pcb", "drc", "--severity-all", "--schematic-parity", "--format", "json",
          "--output", os.path.join(OUT, "drc.json"), BOARD], "drc"),
    ]
    for side in ("top", "bottom"):
        out.append((["pcb", "render", "--side", side, "--width", "2000", "--output",
                     os.path.join(p["render"], "H7_RMII_CORE_Rev1-%s.png" % side),
                     BOARD], "render %s" % side))
    return out


def root_steps():
    """The two artifacts the release keeps beside the sources rather than in fab/
    (the release's own hw folder has H7_RMII_CORE_Rev1-erc.json and -schematic.pdf next to
    build_pcb.py; fab/ holds only drc.json, the plots, drill, pos, bom and renders)."""
    return [
        (["sch", "erc", "--severity-all", "--format", "json", "--output", ROOT_ERC, SCH],
         "erc report"),
        (["sch", "export", "pdf", "--output", ROOT_PDF, SCH], "schematic pdf"),
    ]


def export():
    started = datetime.datetime.now().timestamp() - 2
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for d in paths().values():
        os.makedirs(d)
    for args, what in steps():
        print("  kicad-cli %-22s ..." % what, end="", flush=True)
        run([KICAD_CLI] + args, what)
        print(" ok")
    for args, what in root_steps():
        print("  kicad-cli %-22s ..." % what, end="", flush=True)
        run([KICAD_CLI] + args, what)
        print(" ok")
    #: the release keeps the same DRC report twice (hw/drc.json and hw/fab/drc.json,
    #: both 123 747 B of the shipped package); copying it is how that stays true here
    shutil.copyfile(os.path.join(OUT, "drc.json"), ROOT_DRC)
    return started


def measure(started=None):
    m = {}
    m["board"] = board_census(BOARD)
    m["sch"] = {"bytes": os.path.getsize(SCH), "sha": sha(SCH)}
    k = json.load(io.open(KONNECT_DRC, encoding="utf-8"))
    hist = {}
    for v in k["violations"]:
        hist[v["rule"]] = hist.get(v["rule"], 0) + 1
    m["konnect"] = {"rows": len(k["violations"]), "hist": hist,
                    "errors": sum(1 for v in k["violations"] if v["severity"] == "error"),
                    "warnings": sum(1 for v in k["violations"]
                                    if v["severity"] == "warning"),
                    "unconnected": len(k.get("unconnected_items") or []),
                    "parity": len(k.get("schematic_parity") or []),
                    "categories_not_reported": k.get("categories_not_reported")}
    ke = json.load(io.open(KONNECT_ERC, encoding="utf-8"))
    krows = ke.get("violations") or []
    m["konnect_erc"] = {
        "rows": len(krows),
        "by_type": {r.get("rule"): sum(1 for x in krows if x.get("rule") == r.get("rule"))
                    for r in krows},
        "by_severity": {r.get("severity"): sum(1 for x in krows
                                               if x.get("severity") == r.get("severity"))
                        for r in krows},
        "item_texts": sorted({it.get("description") or ""
                              for r in krows for it in r.get("items") or []}),
        "coordinates": ke.get("coordinates", {}).get("status"),
    }
    m["cli_drc"] = kicad_report(pick_report(os.path.join(OUT, "drc.json"), ROOT_DRC,
                                            drc_args, "kicad-cli drc"))
    m["cli_erc"] = kicad_report(pick_report(ROOT_ERC, ROOT_ERC, erc_args, "kicad-cli erc"))
    m["root_artifacts"] = {}
    for name, p in (("erc json", ROOT_ERC), ("drc json", ROOT_DRC), ("sch pdf", ROOT_PDF)):
        m["root_artifacts"][name] = {"bytes": os.path.getsize(p) if os.path.exists(p) else 0}
    m["drc_reports_identical"] = (
        os.path.exists(ROOT_DRC) and os.path.exists(os.path.join(OUT, "drc.json"))
        and sha(os.path.join(OUT, "drc.json")) == sha(ROOT_DRC))
    silk = os.path.join(OUT, "gerbers", "H7_RMII_CORE_Rev1-F_Silkscreen.gto")
    m["silk"] = gerber_events(silk)
    m["silk_matches_release"] = (
        normalized_sha(silk) ==
        normalized_sha(os.path.join(REF_FAB, "gerbers",
                                    "H7_RMII_CORE_Rev1-F_Silkscreen.gto")))
    rel_silk = gerber_events(os.path.join(REF_FAB, "gerbers",
                                          "H7_RMII_CORE_Rev1-F_Silkscreen.gto"))
    m["silk_release"] = rel_silk

    def drill_pair(sub):
        """Hit counts and the hole coordinates that differ, as drilled.

        A count delta alone would have hidden what actually happened here: the Rev 1.1
        routing moved two vias and deleted one against the release, so the hole sets
        overlap almost completely and only one coordinate is new.
        """
        p = os.path.join(OUT, "drill", sub)
        r = os.path.join(REF_FAB, "drill", sub)
        nb, cb = drill_hits(p)
        nr, cr = drill_hits(r)
        return {"beta": nb, "release": nr,
                "only_beta": sorted(list(c) for c in (cb - cr)),
                "only_release": sorted(list(c) for c in (cr - cb)),
                "g85_slots": len(re.findall(r"^G85", read(p), re.M))}

    m["pth"] = drill_pair("H7_RMII_CORE_Rev1-PTH.drl")
    m["npth"] = drill_pair("H7_RMII_CORE_Rev1-NPTH.drl")
    m["release_board"] = board_census(RELEASE_BOARD)
    # Which shorts are in the copper, as distinct from which rows a stale zone fill produces.  The
    # released board file routes the /RXD0_M run on B.Cu, where it crosses the B.Cu runs of /PB7 and
    # /PB9; the identical geometry on In2.Cu crosses nothing, which is what every other board here
    # carries.  The gerbers are asked the same question, because the gerber is what gets built.
    y_run, x_lo, x_hi = RXD0_M_RUN
    m["crossings"] = {"beta_head": [list(h) for h in track_crossings(BOARD)],
                      "release_board": [list(h) for h in track_crossings(RELEASE_BOARD)]}
    m["rxd0m_plot"] = {}
    for which, root in (("beta", os.path.join(OUT, "gerbers")),
                        ("release", os.path.join(REF_FAB, "gerbers"))):
        for layer, name in (("b_cu", "H7_RMII_CORE_Rev1-B_Cu.gbl"),
                            ("in2_cu", "H7_RMII_CORE_Rev1-In2_Cu.g2")):
            m["rxd0m_plot"]["%s_%s" % (which, layer)] = stroke_spanning(
                os.path.join(root, name), y_run, x_lo, x_hi)
    # Two more authorities on the same two shorts, so the finding does not rest on this script's
    # regexes: Konnect's own run_drc over the released board file and over this head, and the
    # object the checker names by UUID read back out of each board file's own text.  The Konnect
    # files are shipped in evidence/, which is why they are gated rather than quoted.
    m["konnect_release"] = konnect_report(KONNECT_REL_DRC)
    m["konnect_head_recheck"] = konnect_report(KONNECT_HEAD_DRC_TODAY)
    m["rxd0m_object"] = {
        "release": uuid_layers(RELEASE_BOARD, RXD0M_SEG_UUID),
        "fixed": uuid_layers(FIXED_BOARD, RXD0M_SEG_UUID),
        "beta_head": uuid_layers(BOARD, RXD0M_SEG_UUID),
        "control": uuid_layers(os.path.join(TEMP, "h7core_sd", "proj", "sdcore.kicad_pcb"),
                               RXD0M_SEG_UUID)}
    # The beta's own board against the beta's own drill, and the same test on the shipped
    # release, which is where the interesting answer is.  Both are measured, not assumed.
    m["reconcile_beta"] = board_drill_audit(
        BOARD, os.path.join(OUT, "drill", "H7_RMII_CORE_Rev1-PTH.drl"))
    m["reconcile_release"] = board_drill_audit(
        RELEASE_BOARD, os.path.join(REF_FAB, "drill", "H7_RMII_CORE_Rev1-PTH.drl"))
    # The positive control for where that drill came from: the rebuild board the pack's
    # other stale numbers are traced to reconciles with it exactly.  Scratch copy, so this
    # is evidence when present and absent when not, never a gate on a temp file.
    source = os.path.join(TEMP, "h7core_sd", "proj", "sdcore.kicad_pcb")
    m["reconcile_drill_source"] = (
        board_drill_audit(source, os.path.join(REF_FAB, "drill",
                                               "H7_RMII_CORE_Rev1-PTH.drl"))
        if os.path.exists(source) else None)
    # The same question asked of pcbnew, which is the API the drill generator itself uses.
    # Two authorities on one fact, so neither the builder's regexes nor a stale probe can
    # carry the argument alone.
    m["hole_census"] = {"beta": read_reconcile(RECONCILE_BETA),
                        "release": read_reconcile(RECONCILE_RELEASE)}
    m["hole_census_fresh"] = {
        "beta": (os.path.exists(RECONCILE_BETA)
                 and os.path.getmtime(RECONCILE_BETA)
                 >= os.path.getmtime(os.path.join(OUT, "drill",
                                                  "H7_RMII_CORE_Rev1-PTH.drl"))),
        "release": os.path.exists(RECONCILE_RELEASE)}
    pos = csv_refs(os.path.join(OUT, "H7_RMII_CORE_Rev1-pos.csv"))
    rpos = csv_refs(os.path.join(REF_FAB, "H7_RMII_CORE_Rev1-pos.csv"))
    m["pos"] = {"beta_refs": len(pos), "release_refs": len(rpos),
                "moved_or_missing": sorted(k_ for k_ in set(pos) | set(rpos)
                                           if pos.get(k_) != rpos.get(k_))}
    bom = bom_refs(os.path.join(OUT, "H7_RMII_CORE_Rev1-bom.csv"))
    rbom = bom_refs(os.path.join(REF_FAB, "H7_RMII_CORE_Rev1-bom.csv"))
    m["bom"] = {"beta_refs": len(bom), "release_refs": len(rbom),
                "beta_only": sorted(set(bom) - set(rbom)),
                "release_only": sorted(set(rbom) - set(bom)),
                "value_or_fp_changed": sorted(k_ for k_ in set(bom) & set(rbom)
                                              if bom[k_] != rbom[k_])}
    def fab_tree(root):
        """Relative paths of every artifact in a fab directory, the release's manifest
        excluded because this package writes its own."""
        out = []
        for dirpath, _, files in os.walk(root):
            for f in files:
                rel = os.path.relpath(os.path.join(dirpath, f), root).replace("\\", "/")
                if rel != "manifest.json":
                    out.append(rel)
        return sorted(out)

    ger = os.path.join(OUT, "gerbers")
    m["gerber_set"] = {"beta": sorted(os.listdir(ger)),
                       "release": sorted(os.listdir(os.path.join(REF_FAB, "gerbers")))}
    m["gerber_set"]["missing_vs_release"] = sorted(set(m["gerber_set"]["release"])
                                                   - set(m["gerber_set"]["beta"]))
    m["fab_set"] = {"beta": fab_tree(OUT), "release": fab_tree(REF_FAB)}
    m["fab_set"]["missing_vs_release"] = sorted(set(m["fab_set"]["release"])
                                                - set(m["fab_set"]["beta"]))
    m["fab_set"]["extra_vs_release"] = sorted(set(m["fab_set"]["beta"])
                                              - set(m["fab_set"]["release"]))
    # An artifact older than the sources it was plotted from is stale, and that is true
    # whether or not this very run plotted it.  With --export the run's own start is the
    # stricter bound; without it the head sources are, so the check never has to be skipped.
    stale = []
    empty = []
    origin = max(os.path.getmtime(BOARD), os.path.getmtime(SCH))
    bound = started - 1 if started else origin
    for dirpath, _, files in os.walk(OUT):
        for f in files:
            p = os.path.join(dirpath, f)
            if os.path.getsize(p) == 0:
                empty.append(p)
            elif os.path.getmtime(p) < bound:
                stale.append(p)
    m["audit"] = {"empty": empty, "stale": stale,
                  "files": sum(len(f) for _, _, f in os.walk(OUT)),
                  "bound": datetime.datetime.fromtimestamp(bound).isoformat(timespec="seconds"),
                  "bound_from": ("this export" if started
                                 else "head sources, newest of board and schematic")}
    # ---- where the shipped package came from, and the release's verdict on its own board.
    # Both answers were measured by their own probe before this script ran; what happens here is
    # reading that JSON and deriving the numbers the gate compares, so a missing or truncated
    # answer fails a gate row instead of going quiet.
    m["fab_origin"] = None
    if os.path.exists(FAB_ORIGIN):
        o = json.load(io.open(FAB_ORIGIN, encoding="utf-8"))
        # A row's "matches" says which controls reproduced that file: "all", a combination such
        # as "b+c", or "neither".  Counting the rows per control is what turns 22 rows into the
        # sentence the package needs: the released board reproduces 15 of them, the rebuild board
        # staged under the release's own filename reproduces all 22.
        per = dict((k, 0) for k in "abc")
        for row in o["rows"]:
            for ctl in (["a", "b", "c"] if row["matches"] == "all" else
                        [] if row["matches"] == "neither" else row["matches"].split("+")):
                per[ctl] += 1
        m["fab_origin"] = {
            "shipped": o["shipped"],
            "files": len(o["rows"]),
            "reproduced_by": per,
            "tally": o["tally"],
            "attributed_to": o["attributed_to"],
            "attributed_board": o["attributed_board"],
            "boards": dict((k, "%s %s" % (v["stem"], v["board_sha256"][:12]))
                           for k, v in o["controls"].items()),
            "deciding_files": o["deciding_files"],
            "unexplained_files": o["unexplained_files"],
            "normalised_away": o["normalised_away"],
        }
    m["release_gate"] = None
    if os.path.exists(REL_GATE):
        g = json.load(io.open(REL_GATE, encoding="utf-8"))
        m["release_gate"] = {
            "release_py": g["release_py"],
            "release_py_is_reference": (os.path.normcase(os.path.abspath(g["release_py"]))
                                        == os.path.normcase(REL_MODULE)),
            "release_py_sha256": (sha(g["release_py"])
                                  if os.path.exists(g["release_py"]) else None),
            "declared": g["declared"],
            "verdicts": dict((r["label"], r["verdict"]) for r in g["reports"]),
            "reports": [{"label": r["label"], "rows": r["counts"]["violations"],
                         "errors": r["counts"]["errors"],
                         "unrouted": r["counts"]["unconnected"],
                         "by_type": r["counts"]["by_type"],
                         "verdict": r["verdict"],
                         "debt_closed_on": r["debt_closed_on_this_board"],
                         "problems": r["hard_problems"]} for r in g["reports"]],
        }
    #: Whether the release is still byte-for-byte what RMII_SD_Rev1_FIX recorded it as.  This is
    #: measured rather than asserted: the claim that building a beta never touched the read-only
    #: release is worth nothing until something checks it, and this check reads the pack's own
    #: manifest instead of a list of files this script picked.
    m["release_clean"] = release_clean()
    return m


def gate(m):
    e, fails, notes = EXPECT, [], []

    def census(side, kind, key, default=None):
        """One number out of the pads.py census, None when the census is missing."""
        return ((m["hole_census"].get(side) or {}).get(kind) or {}).get(key, default)

    def relgate(label, key, default=None):
        """One field of one relgate row, by the label relgate was given; None when missing."""
        for r in ((m.get("release_gate") or {}).get("reports") or []):
            if r["label"] == label:
                return r.get(key, default)
        return default

    def origin(key, default=None):
        """One field of the fab-package provenance, None when the probe has not run."""
        return (m.get("fab_origin") or {}).get(key, default)

    checks = [
        ("board segments", m["board"]["segments"], e["segments"]),
        ("board vias", m["board"]["vias"], e["vias"]),
        ("board zones", m["board"]["zones"], e["zones"]),
        ("board footprints", m["board"]["footprints"], e["footprints"]),
        ("/TD_P routed at U4 pin 21", m["board"]["tdp_track_at_u4_21"],
         e["tdp_track_at_u4_21"]),
        ("TrueType faces on shown silk", m["board"]["silk_shown_faces"],
         e["silk_shown_faces"]),
        ("shown silk text blocks on stroke", m["board"]["silk_shown_stroke"],
         e["silk_shown_stroke"]),
        ("shown silk text blocks, count",
         (m["board"]["silk_shown_blocks"], m["release_board"]["silk_shown_blocks"]),
         (e["silk_shown_blocks"], e["release_silk_shown_blocks"])),
        ("Corbel faces left on Fab (not plotted)", m["board"]["fab_shown_faces"],
         e["fab_shown_faces"]),
        ("release Fab faces, for contrast", m["release_board"]["fab_shown_faces"], 0),
        ("release silk faces, same rule", m["release_board"]["silk_shown_faces"],
         e["release_silk_shown_faces"]),
        ("Corbel mentions (F.Fab only)", m["board"]["korbel_total"], e["korbel_total"]),
        ("Konnect DRC errors", m["konnect"]["errors"], e["konnect_drc_errors"]),
        ("Konnect DRC warnings", m["konnect"]["rows"], e["konnect_drc_warnings"]),
        ("Konnect DRC histogram", m["konnect"]["hist"], e["konnect_drc_hist"]),
        ("Konnect unconnected items", m["konnect"]["unconnected"], e["konnect_unconnected"]),
        ("Konnect schematic parity", m["konnect"]["parity"], e["konnect_parity"]),
        ("kicad-cli DRC errors", m["cli_drc"]["by_severity"].get("error", 0),
         e["cli_drc_errors"]),
        ("kicad-cli DRC histogram", m["cli_drc"]["by_type"], e["cli_drc_hist"]),
        ("kicad-cli DRC unrouted", m["cli_drc"]["unconnected"], e["konnect_unconnected"]),
        ("kicad-cli DRC parity rows", m["cli_drc"]["parity_rows"], e["konnect_parity"]),
        ("DRC reports byte-identical", m["drc_reports_identical"], True),
        ("Konnect ERC rows", m["konnect_erc"]["rows"], e["konnect_erc_rows"]),
        ("Konnect ERC is the U2 VCAP tie", m["konnect_erc"]["item_texts"],
         e["cli_erc_items"]),
        ("kicad-cli ERC rows", m["cli_erc"]["rows"], e["cli_erc_rows"]),
        ("kicad-cli ERC severities", m["cli_erc"]["by_severity"], e["cli_erc_severities"]),
        ("kicad-cli ERC rules", m["cli_erc"]["by_type"], e["cli_erc_types"]),
        ("ERC is the U2 VCAP tie", m["cli_erc"]["item_texts"], e["cli_erc_items"]),
        ("ERC rows waived", m["cli_erc"]["waived_rows"], e["cli_erc_waived_rows"]),
        ("silk regions under 0.08 mm", m["silk"]["regions_under_0p08"],
         e["silk_regions_under_0p08mm"]),
        ("silk thinnest stroke (mm)", m["silk"]["min_stroke"], e["silk_min_stroke_mm"]),
        ("silk layer identical to release", m["silk_matches_release"], True),
        # Does the package's drill file match the package's own board?  This is the check
        # that the shipped release would have failed, and a fab cannot: three plated holes
        # are simply absent from its drill, on 3V3, /RXD0_M and /TD_P.
        ("beta: board vias its own drill misses", m["reconcile_beta"]["undrilled_vias"],
         e["beta_vias_undrilled"]),
        ("beta: drilled holes that are not vias", m["reconcile_beta"]["holes_beyond_vias"],
         e["beta_holes_beyond_vias"]),
        ("release: board vias its own drill misses",
         m["reconcile_release"]["undrilled_vias"], e["release_vias_undrilled"]),
        ("release: drilled holes that are not vias",
         m["reconcile_release"]["holes_beyond_vias"], e["release_holes_beyond_vias"]),
        # The same reconciliation from the other authority: pads.py asks pcbnew, which is
        # what KiCad's own drill generator asks, and matches every hole to the object that
        # makes it, slot midpoints included.
        ("hole census present, both sides",
         [bool(m["hole_census"]["beta"]), bool(m["hole_census"]["release"])],
         [True, True]),
        ("hole census evidence fresh", m["hole_census_fresh"],
         {"beta": True, "release": True}),
        ("beta: plated holes counted by pcbnew",
         census("beta", "PTH", "board_objects"), e["reconcile_beta_objects_pth"]),
        ("beta: unplated holes counted by pcbnew",
         census("beta", "NPTH", "board_objects"), e["reconcile_npth_objects"]),
        ("beta: every hole reconciles with an object",
         [census("beta", "PTH", "reconciles"), census("beta", "NPTH", "reconciles")],
         [True, True]),
        ("beta: slot-drilled pads", census("beta", "PTH", "pads_slot_drilled"),
         e["reconcile_beta_slots"]),
        ("beta: the two authorities agree on holes that are not vias",
         census("beta", "PTH", "pads_plated") - census("beta", "PTH", "pads_slot_drilled")
         + 2 * census("beta", "PTH", "pads_slot_drilled"),
         e["beta_holes_beyond_vias"]),
        ("release: board objects with no hole",
         sorted(census("release", "PTH", "board_objects_with_no_hole") or []),
         e["reconcile_release_no_hole"]),
        ("release: holes with no board object",
         census("release", "PTH", "holes_with_no_board_object"),
         e["reconcile_release_no_object"]),
        ("release: unplated holes reconcile", census("release", "NPTH", "reconciles"),
         True),
        ("PTH holes delta vs release", m["pth"]["beta"] - m["pth"]["release"],
         e["drill_pth_delta_vs_release"]),
        ("PTH holes only in beta", m["pth"]["only_beta"], e["drill_pth_only_beta"]),
        ("PTH holes only in release", m["pth"]["only_release"],
         e["drill_pth_only_release"]),
        ("NPTH holes delta vs release", m["npth"]["beta"] - m["npth"]["release"],
         e["drill_npth_delta_vs_release"]),
        ("NPTH holes only in one board", m["npth"]["only_beta"] + m["npth"]["only_release"],
         e["drill_npth_only"]),
        ("placers moved vs release", len(m["pos"]["moved_or_missing"]),
         e["pos_refs_vs_release"]),
        ("BOM designator delta vs release",
         len(m["bom"]["beta_only"]) + len(m["bom"]["release_only"]),
         e["bom_ref_delta_vs_release"]),
        # Two claims about the release, re-measured at every build instead of quoted from notes.
        # faborigin.py re-plots three candidate boards with the release pipeline's own kicad-cli
        # commands and compares each output file with what the release's hw/fab ships; counts
        # per control are what shows the shipped package is not the released board's output.
        ("fab pkg: files compared", origin("files"), e["fab_origin"]["files"]),
        ("fab pkg: released board matches", origin("reproduced_by", {}).get("a"),
         e["fab_origin"]["controls"]["a"]),
        ("fab pkg: rebuild board matches", origin("reproduced_by", {}).get("b"),
         e["fab_origin"]["controls"]["b"]),
        ("fab pkg: rebuild board as Rev1 matches",
         origin("reproduced_by", {}).get("c"), e["fab_origin"]["controls"]["c"]),
        ("fab pkg: one control explains all", origin("attributed_to"), "c"),
        ("fab pkg: files nothing explains", origin("unexplained_files"), []),
        ("fab pkg: deciding files", len(origin("deciding_files", [])), e["fab_origin"]["deciding"]),
        # relgate.py loads the release's own hw/release.py -- the release's statement of the debt
        # its board may carry -- and runs its grade() over four DRC reports.  The release is
        # judging itself here, so anywhere it stops agreeing is a finding about the release.
        ("release gate: declared open pads",
         len((m["release_gate"] or {}).get("declared", {}).get("pads", [])),
         e["release_gate"]["declared_unrouted"]),
        ("release gate: declared silk rows",
         sum((m["release_gate"] or {}).get("declared", {}).get("silk_rows", {}).values()),
         e["release_gate"]["declared_silk"]),
        ("release gate: MAX_UNROUTED",
         (m["release_gate"] or {}).get("declared", {}).get("unrouted"),
         e["release_gate"]["max_unrouted"]),
        ("release gate: declaration file",
         (m["release_gate"] or {}).get("release_py_is_reference"), True),
        ("release gate: verdict per report",
         (m["release_gate"] or {}).get("verdicts"), e["release_gate"]["verdicts"]),
        ("release gate: errors, released board", relgate("released-board-file", "errors"),
         e["release_gate"]["released_board_errors"]),
        ("release gate: shipped fab report verdict",
         relgate("shipped-release-fab-package", "verdict"), "matches"),
        ("release gate: beta debt closed on", relgate("beta-head", "debt_closed_on"),
         ["U4/21 /TD_P"]),
        ("release gate: beta open pads", relgate("beta-head", "unrouted"), 0),
        # The release is read for reference and must not change.  Its own install manifest, written
        # when RMII_SD_Rev1_FIX was installed, lists its hw tree file by file, so hashing those
        # entries catches any byte this build wrote there -- and a file that went missing.
        ("release tree: manifest entries hashed",
         (m["release_clean"] or {}).get("listed"), e["release_clean"]["listed"]),
        ("release tree: files changed since install",
         (m["release_clean"] or {}).get("differ"), e["release_clean"]["differ"]),
        ("release tree: files gone since install",
         (m["release_clean"] or {}).get("missing"), e["release_clean"]["missing"]),
        ("fab set complete vs release", m["fab_set"]["missing_vs_release"], []),
        # Copper rather than reports: the shorts a DRC calls tracks_crossing, counted out of the
        # track geometry itself.  A zone refill moves the five release rows and cannot move these
        # (refillsrc.py: 155/7 to 150/2), so these numbers are the electrical state of a board.
        # The beta's own zero is measured here, not inherited from the report it ships with.
        ("cross-net track shorts, beta head", m["crossings"]["beta_head"],
         e["crossings"]["beta_head"]),
        ("cross-net track shorts, released board", m["crossings"]["release_board"],
         e["crossings"]["release_board"]),
        ("/RXD0_M run on B_Cu, beta plot", m["rxd0m_plot"]["beta_b_cu"],
         e["rxd0m_plot"]["beta_b_cu"]),
        ("/RXD0_M run on In2_Cu, beta plot", m["rxd0m_plot"]["beta_in2_cu"],
         e["rxd0m_plot"]["beta_in2_cu"]),
        ("/RXD0_M run on B_Cu, released plot", m["rxd0m_plot"]["release_b_cu"],
         e["rxd0m_plot"]["release_b_cu"]),
        ("/RXD0_M run on In2_Cu, released plot", m["rxd0m_plot"]["release_in2_cu"],
         e["rxd0m_plot"]["release_in2_cu"]),
        # One defect, measured three independent ways: this script's own geometry, Konnect's
        # run_drc over the same bytes, and the object the checker itself names by UUID read back
        # out of each board file.  The tool differences are gated too, so BETA-NOTES 9 states what
        # was measured rather than what a report happens to print.
        ("Konnect DRC rows, released board", m["konnect_release"]["rows"],
         e["konnect_release"]["rows"]),
        ("Konnect DRC errors, released board", m["konnect_release"]["errors"],
         e["konnect_release"]["errors"]),
        ("Konnect DRC histogram by rule, released board", m["konnect_release"]["hist"],
         e["konnect_release"]["hist"]),
        ("Konnect crossing rows, released board", m["konnect_release"]["cross_rows"],
         e["konnect_release"]["cross_rows"]),
        ("Konnect's segment named in both crossing rows",
         m["konnect_release"]["cross_shared_uuids"], e["konnect_release"]["cross_shared_uuids"]),
        ("what Konnect's report file keeps, released board", m["konnect_release"]["top_keys"],
         e["konnect_release"]["top_keys"]),
        ("parity checked, staged release copy",
         (m["konnect_release"]["parity_checked"], m["konnect_release"]["parity_diagnostic"]),
         (e["konnect_release"]["parity_checked"], e["konnect_release"]["parity_diagnostic"])),
        ("Konnect DRC re-run on this head, same day",
         {k: m["konnect_head_recheck"][k] for k in
          ("rows", "errors", "warnings", "hist", "top_keys", "parity_checked",
           "parity_diagnostic")},
         e["konnect_head_recheck"]),
        ("the blamed segment's layer, released board", m["rxd0m_object"]["release"],
         e["rxd0m_object"]["release"]),
        ("the blamed segment's layer, pack's fixed board", m["rxd0m_object"]["fixed"],
         e["rxd0m_object"]["fixed"]),
        ("that UUID absent from this head and the rebuild board",
         m["rxd0m_object"]["beta_head"] + m["rxd0m_object"]["control"],
         e["rxd0m_object"]["beta_head"] + e["rxd0m_object"]["control"]),
        ("no root artifacts missing",
         sorted(k for k, v in m["root_artifacts"].items() if not v["bytes"]), []),
    ]
    checks += [("no empty artifacts", m["audit"]["empty"], []),
               ("no stale artifacts", m["audit"]["stale"], [])]
    if m["audit"]["bound_from"] != "this export":
        notes.append("artifact freshness measured against the head sources, newest bound "
                     "%s: this run did not pass --export, so the artifacts were plotted by "
                     "the run before it, which is what the freshness gate is for"
                     % m["audit"]["bound"])
    print("\n%-38s %-22s %s" % ("gate", "measured", "expected"))
    rows = []
    for name, got, want in checks:
        ok = got == want
        rows.append({"gate": name, "measured": str(got)[:400],
                     "expected": str(want)[:400], "pass": ok})
        if not ok:
            fails.append("%s: measured %s, expected %s" % (name, got, want))
        print("%-38s %-22s %s   %s"
              % (name[:38], str(got)[:22], str(want)[:22], "PASS" if ok else "FAIL"))
    if m["bom"]["value_or_fp_changed"]:
        notes.append("BOM value/footprint changed on: %s"
                     % ", ".join(m["bom"]["value_or_fp_changed"][:12]))
    # Both findings are about the Rev 1.0 release rather than this board, so they go into the
    # manifest notes instead of being left behind in a probe log.
    if origin("attributed_to") == "c":
        notes.append("the shipped Rev 1.0 fab package is not the output of the board file that "
                     "sits beside it: re-plotted, all %d files come from 607410de15c0 (the bytes "
                     "RMII_SD_Rev1_FIX calls the released board, byte-identical to "
                     "h7core_sd/proj/sdcore.kicad_pcb) staged under the release filename, while "
                     "hw/H7_RMII_CORE_Rev1.kicad_pcb reproduces only %d of them. The deciding "
                     "rows are copper and drill: %s"
                     % (origin("reproduced_by", {}).get("c"),
                        origin("reproduced_by", {}).get("a"),
                        ", ".join(origin("deciding_files", [])[:4])))
    if relgate("released-board-file", "verdict") == "refused":
        notes.append("the release's own hw/release.py refuses the board file shipped in hw: %d "
                     "error rows, and the /TD_P debt it declares as open is already closed there, "
                     "so the declaration describes the plotted board (148 rows, 1 unrouted) and "
                     "not the file beside it"
                     % relgate("released-board-file", "errors"))
    if m["crossings"]["release_board"] and not m["crossings"]["beta_head"]:
        notes.append("%d cross-net short(s) on the released board file, none on this head: the "
                     "/RXD0_M run is routed on B.Cu and crosses %s; the same coordinates on "
                     "In2.Cu cross nothing, and the plotted copper already uses that inner layer "
                     "(strokes along y 32.296 between x 19.5012 and 24.1211: beta B_Cu %s / In2_Cu "
                     "%s, released B_Cu %s / In2_Cu %s). So it is the board file that disagrees "
                     "with its own gerbers, and refilling zones does not remove these two rows - "
                     "see evidence/release-zone-fill-refillsrc.json"
                     % (len(m["crossings"]["release_board"]),
                        ", ".join("%s at (%s, %s)" % (h[0], h[3], h[4])
                                  for h in m["crossings"]["release_board"]),
                        m["rxd0m_plot"]["beta_b_cu"], m["rxd0m_plot"]["beta_in2_cu"],
                        m["rxd0m_plot"]["release_b_cu"], m["rxd0m_plot"]["release_in2_cu"]))
    if m["rxd0m_object"]["release"] and m["rxd0m_object"]["fixed"]:
        notes.append("the short is one object, not a coincidence of geometry: segment %s, "
                     "(19.5012, 32.296) -> (24.1211, 32.296), reads %s in the released board and "
                     "%s in the pack's fixed board - identical endpoints, matched by UUID alone "
                     "(tools\\probes\\uuidlayer.py), so the layer is what changed. Konnect names that "
                     "UUID in both of its crossing rows; its row position is the first offending "
                     "item's (y %s) rather than the intersection (y %s), so read the item's own "
                     "coordinates off the row"
                     % (RXD0M_SEG_UUID, m["rxd0m_object"]["release"][0][1],
                        m["rxd0m_object"]["fixed"][0][1],
                        ", ".join(str(r[4]) for r in m["konnect_release"]["cross_rows"]),
                        ", ".join(str(h[4]) for h in m["crossings"]["release_board"])))
    if m["release_clean"]:
        rc = m["release_clean"]
        # The counts are printed rather than a sentence about them: "none is missing" written
        # unconditionally is a note that keeps saying the right thing after the tree moves, and a
        # note that cannot be wrong is not evidence.  The rows above gate the same three numbers.
        verdict = ("so the release was read, never written"
                   if not rc["differ"] and not rc["missing"] and rc["identical"] == rc["listed"]
                   else "SO THE RELEASE TREE IS NOT AS THE PACK INSTALLED IT")
        notes.append("%s lists the release tree as %d files; %d of them still hash exactly as "
                     "recorded, %d differ, %d missing, newest mtime %s, which predates this work "
                     "-- %s"
                     % (rc["manifest"], rc["listed"], rc["identical"], len(rc["differ"]),
                        len(rc["missing"]), rc["newest"], verdict))
    return fails, notes, rows


#: --- staging, then a delivery that survives an editor having the folder open -------
#:
#: --deliver used to shutil.rmtree(DEST) and rewrite the folder.  That is the design that fails
#: on a live workspace: the first file an editor holds open - KiCad on a board, an office suite
#: or a viewer on a note - aborts the delete half-way, and a published folder that has lost most
#: of its files is worse than one that was never touched.  Measured 2026-12-18: the delivery
#: deleted RMII_SD_RevII down to three files, then died on RELEASE-NOTES.md.
#:
#: So the package is built in scratch first, where nothing can be held open, and then written in
#: file by file, skipping files whose bytes already match.  A folder with a note open in a viewer
#: can still be re-delivered, as long as that note has not changed.  What remains is a pre-flight
#: that names the files this build genuinely must change, and refuses before touching anything.

DELETE_ACCESS = 0x00010000
GENERIC_WRITE = 0x40000000
FILE_SHARE_ALL = 0x00000007
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x00000080


def openable(path, access):
    """(ok, win32_error): can `access` be taken on `path` now, without touching its bytes?

    CreateFileW with DELETE access is the precise test for whether os.unlink() will work: it
    succeeds only if every handle another process holds on that file was opened with
    FILE_SHARE_DELETE, which is exactly what a delete needs.  Renaming the file aside and back is
    NOT that test - on 2026-12-18 a note held by a viewer renamed aside and back without error
    while every delete and rewrite of it failed, so a rename-based pre-flight promised a delivery
    that then died half-way through deleting the folder.
    """
    if not sys.platform.startswith("win"):
        return True, 0
    import ctypes
    kern = ctypes.windll.kernel32
    kern.CreateFileW.restype = ctypes.c_void_p
    kern.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                 ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                                 ctypes.c_void_p]
    kern.GetLastError.restype = ctypes.c_uint32
    handle = kern.CreateFileW(path, access, FILE_SHARE_ALL, None, OPEN_EXISTING,
                              FILE_ATTRIBUTE_NORMAL, None)
    invalid = (1 << (8 * ctypes.sizeof(ctypes.c_void_p))) - 1
    if handle is None or handle in (0, invalid):
        return False, kern.GetLastError()
    kern.CloseHandle(handle)
    return True, 0


def files_under(root):
    """{destination-relative path: absolute path} for every file under `root`."""
    return {os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/"):
            os.path.join(base, name)
            for base, _dirs, files in os.walk(root) for name in files}


def held_files(root, sources):
    """Files under `root` this delivery cannot finish with, each named with the reason.

    `sources` maps a destination-relative path to the file that would replace it.  A file the
    map does not mention has to be pruned, so it has to be deletable.  A file the map does
    mention only has to be writable when its bytes differ from what this build carries - an open
    file nobody changed must not stop a delivery that would write the same bytes into it.
    """
    blocked = []
    for rel, f in sorted(files_under(root).items()):
        src = sources.get(rel)
        try:
            same = src is not None and sha(src, 64) == sha(f, 64)
        except OSError as exc:
            blocked.append("%s (cannot be hashed: %s)" % (f, exc.strerror or exc))
            continue
        if same:
            continue
        ok, err = openable(f, GENERIC_WRITE if src else DELETE_ACCESS)
        if not ok:
            blocked.append("%s (%s, win32 error %d)"
                           % (f, "would be rewritten" if src else "not part of this build", err))
    return blocked


#: how long a delivery waits for a held file to be let go before it refuses.  A sync client, an
#: antivirus scan or a search indexer holds a note for a fraction of a second, and the write
#: should simply proceed; a program that is holding a file because someone is reading it does not
#: let go, and that is the case worth naming.  20 s is long enough to outlast the first kind.
HOLD_WAIT = 20.0


def wait_for_release(dest, sources, seconds=None):
    """held_files(dest, sources), retried until nothing is held or `seconds` has passed."""
    deadline = time.monotonic() + (HOLD_WAIT if seconds is None else seconds)
    while True:
        blocked = held_files(dest, sources)
        if not blocked or time.monotonic() >= deadline:
            return blocked
        time.sleep(0.5)


def sync_into(staged, dest):
    """Make `dest` hold exactly what `staged` holds, writing files rather than deleting a folder.

    Returns (written, already identical, stale removed).  Leftovers are pruned after the payload
    is in place: a file locked at pre-flight time but freed during the copy is removed in the
    same run instead of surviving as a stray no manifest can explain.
    """
    sources = files_under(staged)

    blocked = wait_for_release(dest, sources) if os.path.isdir(dest) else []
    if blocked:
        raise SystemExit(
            "cannot deliver into %s: %d file(s) are held by another program and this build has\n"
            "to change them, so nothing in the published folder has been touched.  The package is\n"
            "complete in %s; close the program holding them (KiCad for a board, an office suite\n"
            "or a viewer for a note) and run the same command again:\n  %s\n"
            "To ask which process has one of them: py tools\\probes\\whoholds.py <that file>.\n"
            "Note that a file held WITHOUT read sharing cannot even be hashed here, so this build\n"
            "cannot prove it already carries the right bytes - it has to be released, not skipped."
            % (dest, len(blocked), staged, "\n  ".join(blocked)))

    os.makedirs(dest, exist_ok=True)
    written = skipped = 0
    for rel, src in sorted(sources.items()):
        dst = os.path.join(dest, *rel.split("/"))
        if os.path.exists(dst) and sha(dst, 64) == sha(src, 64):
            skipped += 1
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        written += 1

    gone = 0
    for base, _dirs, files in os.walk(dest, topdown=False):
        for name in files:
            f = os.path.join(base, name)
            rel = os.path.relpath(f, dest).replace(os.sep, "/")
            if rel not in sources:
                os.unlink(f)
                gone += 1
        if os.path.normpath(base) != os.path.normpath(dest):
            try:
                os.rmdir(base)          # only succeeds on a directory this build left empty
            except OSError:
                pass
    return written, skipped, gone


def deliver():
    #: scratch, never beside DEST: a shipped copy runs this from inside its own tools\ folder,
    #: and a staging directory dropped into a published package is a stray file by definition
    staged = os.path.join(tempfile.gettempdir(), "mkbeta-" + os.path.basename(DEST))
    if os.path.isdir(staged):
        shutil.rmtree(staged)
    stage(staged)
    if not files_under(staged):
        raise SystemExit("refusing to deliver: staging produced nothing in %s" % staged)
    written, skipped, gone = sync_into(staged, DEST)
    shutil.rmtree(staged, ignore_errors=True)
    print("staged in %s, then %d written, %d already identical, %d stale removed"
          % (staged, written, skipped, gone))
    return DEST


def stage(sink):
    os.makedirs(sink)
    for f in ("H7_RMII_CORE_Rev1.kicad_pcb", "H7_RMII_CORE_Rev1.kicad_sch",
              "H7_RMII_CORE_Rev1.kicad_pro", "H7_RMII_CORE_Rev1.kicad_prl"):
        shutil.copy2(os.path.join(HEAD, f), os.path.join(sink, f))
    for src in (ROOT_ERC, ROOT_DRC, ROOT_PDF):
        if not os.path.exists(src):
            raise SystemExit("refusing to deliver without %s: run --export first" % src)
        shutil.copy2(src, os.path.join(sink, os.path.basename(src)))
    shutil.copytree(OUT, os.path.join(sink, "fab"))
    tools = os.path.join(sink, "tools")
    os.makedirs(tools)
    #: the builder travels with the package: every number in the notes and the manifest
    #: comes out of this script, so a reader can re-run it instead of trusting the copy
    shutil.copy2(os.path.abspath(__file__), os.path.join(tools, "mkbeta.py"))
    #: the probes the numbers were taken with.  Anything in the notes a reader could doubt
    #: was produced by one of these, and each takes a board path as an argument, so the
    #: doubt can be settled rather than taken on trust.
    here = os.path.dirname(os.path.abspath(__file__))
    probes = os.path.join(tools, "probes")
    os.makedirs(probes)
    shipped = []
    for probe in ("pads.py", "drillsrc.py", "vianet.py", "faces.py", "viafind.py",
                  "mknetdiff.py", "gerbcmp.py", "boardcensus.py", "provenance.py",
                  # faborigin.py re-plots candidate boards to say where a fab package came from;
                  # relgate.py runs a release's own hw/release.py over a DRC report, taking the
                  # path of that file as --release; relclean.py hashes a release tree against the
                  # install manifest written beside it.  All three take paths as arguments, so all
                  # three answers are reproducible against any copy, not only this machine's.
                  "faborigin.py", "relgate.py", "relclean.py",
                  # The copper questions, asked of the board text rather than of a report:
                  # pcbcmp.py diffs two boards including the layer each track is on, crosschk.py
                  # counts same-layer different-net intersections (the shorts), layerchk.py asks a
                  # plotted gerber which layer drew a given run, and refillsrc.py separates a stale
                  # saved zone fill from copper by refilling zones on a scratch copy.  uuidlayer.py
                  # answers the layer question for one object by its UUID, which is how the release's
                  # short is pinned to a single track rather than to a coincidence of geometry.
                  "pcbcmp.py", "crosschk.py", "segsame.py", "layerchk.py", "refillsrc.py",
                  "uuidlayer.py",
                  # padnet.py answers "is this one pad connected?" out of a single board file.  It
                  # resolves the pad's absolute position through its footprint first: a pad's
                  # (at ...) is local to the footprint, and comparing local coordinates against
                  # track endpoints is how this probe first reported "0 connections" on a pad that
                  # has copper on it.  It prints the nearest copper on the pad's net either way, so
                  # a reader can measure the distance rather than take the yes or no.
                  "padnet.py",
                  # jsonsame.py compares two probe outputs with named fields dropped, which is what
                  # a re-run after a folder move needs: the recorded paths change because the tree
                  # moved, and everything else has to be provably untouched.  "identical apart from
                  # the dropped keys" is a measurement, not a reassurance.
                  "jsonsame.py",
                  # manifestcheck.py re-hashes a delivered folder against its own manifest.json -
                  # the three ways a manifest can lie are a changed file, a listed file that is
                  # gone, and an unlisted file that turned up (a stray __pycache__, a scratch).
                  # Shipping the checker with the manifest is the point: the folder can be audited
                  # by a reader who trusts none of these notes.
                  "manifestcheck.py",
                  # whoholds.py names the process holding one file open, through the Windows
                  # Restart Manager.  It ships because --deliver can only promise to refuse
                  # cleanly: when a file is held without read sharing the build cannot even hash
                  # it to ask whether it needs writing, and "close the program that has it open"
                  # needs a name before it is something a reader can act on.
                  "whoholds.py"):
        src = os.path.join(here, probe)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(probes, probe))
            shipped.append(probe)
    ev = os.path.join(sink, "evidence")
    os.makedirs(ev)
    for src, name in ((KONNECT_DRC, "drc-konnect.json"), (KONNECT_ERC, "erc-konnect.json"),
                      (NETLIST_DIFF, "netlist-vs-release.json"),
                      (RECONCILE_BETA, "drill-reconcile-beta-head.json"),
                      (RECONCILE_RELEASE, "drill-reconcile-shipped-release.json"),
                      # The two answers about the release: which board its fab package was
                      # plotted from, and what its own debt gate says about its own board.
                      (FAB_ORIGIN, "fab-origin.json"),
                      (REL_GATE, "release-debt-gate.json"),
                       # What refilling zones on a scratch copy of the released board does to its
                       # DRC: 155/7 as saved, 150/2 refilled.  The five rows that go are a stale
                       # saved fill; the two that stay are copper, and layerchk.py says which layer.
                       (os.path.join(here, "release-zone-fill.json"),
                        "release-zone-fill-refillsrc.json"),
                      # Konnect's own run_drc, over the released board file and over this head, on
                      # the same day: the raw reports behind BETA-NOTES 9, including the two
                      # crossing rows that name the same segment UUID this package's uuidlayer.py
                      # then reads back out of each board file.
                      (KONNECT_REL_DRC, "released-board-konnect-drc.json"),
                      (KONNECT_HEAD_DRC_TODAY, "beta-head-konnect-drc-recheck.json"),
                      # Named with the hash it carries: "the released board" means two different
                      # files in this project, so the hash is what says which one this copy is.
                      (RELEASE_BOARD, "REFERENCE-Rev1.0-hw-board-file-16c246d71c91.kicad_pcb")):
        if not os.path.exists(src):
            raise SystemExit("refusing to deliver without evidence %s" % src)
        shutil.copy2(src, os.path.join(ev, name))
    # The notes are written from gated measurements and travel with the package.  They are copied
    # before manifest() walks the folder, so a stale note ships hashed like any artifact.
    #: Every markdown file in DOCS ships: the beta stage carried README.md + BETA-NOTES.md, the
    #: release stage carries README.md + RELEASE-NOTES.md, and neither stage should have to know
    #: the other's filenames.  An empty notes folder is refused -- notes that silently went
    #: missing would leave a manifest that says nothing is wrong.
    notes_md = sorted(f for f in os.listdir(DOCS) if f.lower().endswith(".md"))
    if not notes_md:
        raise SystemExit("refusing to deliver: no notes to ship in %s" % DOCS)
    for name in notes_md:
        shutil.copy2(os.path.join(DOCS, name), os.path.join(sink, name))
    print("probes shipped: %s" % ", ".join(shipped))
    print("notes shipped: %s" % ", ".join(notes_md))


def manifest(m, notes, gates):
    artifacts = []
    for dirpath, dirnames, files in os.walk(DEST):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for f in sorted(files):
            if f == "manifest.json":
                continue
            p = os.path.join(dirpath, f)
            artifacts.append({"path": os.path.relpath(p, DEST).replace("\\", "/"),
                              "bytes": os.path.getsize(p), "sha256": sha(p, 64),
                              "mtime": datetime.datetime.fromtimestamp(
                                  os.path.getmtime(p)).isoformat(timespec="seconds")})
    doc = {
        "package": LABEL,
        "stage": STAGE,
        "supersedes": SUPERSEDES,
        "notes_from": os.path.basename(DOCS),
        "built": datetime.datetime.now().isoformat(timespec="seconds"),
        "kicad": run([KICAD_CLI, "version"], "version"),
        "head": {
            "board": {"path": "H7_RMII_CORE_Rev1.kicad_pcb", "sha256": sha(BOARD, 64)},
            "schematic": {"path": "H7_RMII_CORE_Rev1.kicad_sch", "sha256": sha(SCH, 64)},
            "project": {"path": "H7_RMII_CORE_Rev1.kicad_pro", "sha256": sha(PRO, 64),
                        "note": "the user's own project file, unmodified; the ERC "
                                "exclusion for the U2 VCAP tie lives in it"},
            "project_local": {"path": "H7_RMII_CORE_Rev1.kicad_prl",
                              "sha256": sha(os.path.join(HEAD, "H7_RMII_CORE_Rev1.kicad_prl"),
                                            64)},
        },
        "derived_from": {
            "board": "RMII_SD_Rev1_FIX/released-board a735f8e08498 + 73 silk faces "
                     "removed (measured: 73 lines changed, all containing '(face')",
            "schematic": "RMII_SD_Rev1_FIX/released-board 02f74ad899ce + 14 stranded "
                         "wires and 12 stranded junctions deleted (measured: 26 uuids, "
                         "no other change)",
            "project": "RMII_SD_Rev1_FIX/released-board H7_RMII_CORE_Rev1.kicad_pro, "
                       "byte-identical",
        },
        "reference_release": {
            "board_sha256": sha(RELEASE_BOARD, 64),
            "path": RELEASE_BOARD.replace(PROJECT + os.sep, ""),
            "note": "copy in evidence/, read-only, for diffing only.  Measured here rather than "
                    "quoted from the pack: this file gives 155 DRC rows of which 7 are errors "
                    "(2 tracks_crossing, /PB9 x /RXD0_M and /PB7 x /RXD0_M, plus 4 clearance and "
                    "1 hole_clearance against the GND zone at the /TD_P via and the /RXER_M "
                    "track) and 0 unrouted, where this head gives 148 rows, 0 errors, 0 unrouted. "
                    "The release's own fab/drc.json is not this file's report either - it is the "
                    "plotted board's, and evidence/fab-origin.json says which board that was.",
            "fab_package_provenance": m["fab_origin"],
            "release_debt_gate": m["release_gate"],
            "install_manifest_verified": m["release_clean"],
        },
        "measurements": {
            "board_census": m["board"],
            "release_board_census": m["release_board"],
            "konnect_drc": m["konnect"], "konnect_erc": m["konnect_erc"],
            "kicad_cli_drc": {k: m["cli_drc"][k] for k in
                              ("rows", "by_type", "by_severity", "unconnected",
                               "parity_rows", "ignored_checks", "kicad_version")},
            "kicad_cli_erc": {k: m["cli_erc"][k] for k in
                              ("rows", "by_type", "by_severity", "waived_rows",
                               "item_texts", "comments", "ignored_checks")},
            "silk": m["silk"], "silk_release_reference": m["silk_release"],
            "silk_layer_identical_to_release": m["silk_matches_release"],
            "drill_hits_beta_vs_release": {"PTH": m["pth"], "NPTH": m["npth"]},
            "board_drill_reconcile": {"beta_head": m["reconcile_beta"],
                                      "shipped_release": m["reconcile_release"],
                                      "release_drill_source_board":
                                          m["reconcile_drill_source"]},
            "hole_census_pcbnew": m["hole_census"],
            "placement": m["pos"], "bom": m["bom"],
            "fab_set": m["fab_set"], "root_artifacts": m["root_artifacts"],
        },
        "gates": gates,
        "notes": notes,
        "artifacts": artifacts,
    }
    with open(os.path.join(DEST, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    print("manifest: %d files, %s"
          % (len(artifacts), os.path.join(DEST, "manifest.json")))
    return artifacts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--deliver", action="store_true")
    ap.add_argument("--manifest", action="store_true")
    ap.add_argument("--dest", help="folder --deliver and --manifest write (default: DEST)")
    ap.add_argument("--docs", help="folder the shipped notes are copied from (default: DOCS)")
    ap.add_argument("--label", help="package string for manifest.json (default: LABEL)")
    ap.add_argument("--stage", help="stage string for manifest.json: beta, release (default: STAGE)")
    ap.add_argument("--supersedes", help="manifest.json: the folder this package replaces")
    ap.add_argument("--force", action="store_true",
                    help="allow --deliver from a copy that was shipped inside a package")
    a = ap.parse_args()
    global DEST, DOCS, LABEL, STAGE, SUPERSEDES
    if a.dest:
        DEST = os.path.abspath(a.dest)
    if a.docs:
        DOCS = os.path.abspath(a.docs)
    if a.label:
        LABEL = a.label
    if a.stage:
        STAGE = a.stage
    if a.supersedes:
        SUPERSEDES = a.supersedes
    inputs = [BOARD, SCH, PRO, KONNECT_DRC, KONNECT_ERC,
              os.path.join(REF_FAB, "H7_RMII_CORE_Rev1-pos.csv"),
              os.path.join(REF_FAB, "H7_RMII_CORE_Rev1-bom.csv"),
              os.path.join(REF_FAB, "gerbers", "H7_RMII_CORE_Rev1-F_Silkscreen.gto"),
              KICAD_CLI]
    if a.deliver or a.manifest:
        inputs += [NETLIST_DIFF, ROOT_ERC, ROOT_DRC, ROOT_PDF,
                   RECONCILE_BETA, RECONCILE_RELEASE]
    missing = [p for p in inputs if not os.path.exists(p)]
    print("head board   %s  %s" % (sha(BOARD), BOARD))
    print("head sch     %s  %s" % (sha(SCH), SCH))
    print("release ref  %s  %s" % (sha(RELEASE_BOARD), RELEASE_BOARD))
    print("deliver to   %s" % DEST)
    if missing:
        raise SystemExit("missing inputs:\n  " + "\n  ".join(missing))
    if a.dry:
        plan = steps() + root_steps()
        print("\nplanned kicad-cli invocations (%d):" % len(plan))
        for args, what in plan:
            print("  %-14s %s" % (what, " ".join([os.path.basename(KICAD_CLI)] + args)))
        print("\nno files written, no KiCad invoked. census of head: %s"
              % json.dumps(board_census(BOARD), sort_keys=True))
        return 0
    started = None
    if a.export:
        started = export()
    if a.gate or a.deliver or a.manifest:
        if not os.path.isdir(OUT):
            raise SystemExit("no fab set at %s: gate measures artifacts, it does not plot "
                             "them.  Run --export --gate together." % OUT)
        m = measure(started if a.export else None)
        with open(os.path.join(HEAD, "measure.json"), "w", encoding="utf-8") as fh:
            json.dump(m, fh, indent=1, sort_keys=True, default=str)
        print("\nmeasurements written to %s" % os.path.join(HEAD, "measure.json"))
        fails, notes, gates = gate(m)
        for n in notes:
            print("note: %s" % n)
        if fails:
            print("\n%d GATE FAILURES:\n  %s" % (len(fails), "\n  ".join(fails)))
            return 1
        print("\nall gates pass")
        if a.deliver:
            inside = shipped_copy()
            if inside and not a.force:
                raise SystemExit(
                    "this copy of the builder was shipped inside %s, so its defaults point at "
                    "the build workspace: --dest would rewrite %s and --docs would read notes "
                    "from %s, neither of which is this package.  --gate re-measures the folder "
                    "this copy lives in and writes nothing to it; pass --force to build from a "
                    "shipped copy anyway." % (inside, DEST, DOCS))
            print("delivered to %s" % deliver())
        if a.manifest:
            manifest(m, notes, gates)
    return 0


if __name__ == "__main__":
    sys.exit(main())
