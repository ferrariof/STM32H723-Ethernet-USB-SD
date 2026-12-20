"""Does a board agree with the Excellon drill file exported from it, hole by hole?

Why this exists: the shipped Rev 1.0 fab package's PTH file does not match the shipped
Rev 1.0 board, and the difference had three separate lies in it, each of which was
believed once and each of which is what this probe is built to refuse.

  - Pad positions have to come from pcbnew, because a footprint's rotation and the pad's
    offset from its origin only compose in the API.  A hand-rolled version of that put
    J3/J4's pads in the wrong place.
  - Via positions must NOT come from pcbnew in this build: KiCad 10's PCB_VIA::GetWidth()
    without a layer argument raises a debug assert, and the Windows build turns that into a
    modal dialog, so the probe hung forever.  A via is a plain board-space point, so the
    board text answers it exactly.
  - HasDrilledHole() is not the test for "this pad makes a hole": the four oval-drilled
    pads here (drill oval 0.6 1.2 twice, 0.6 1.7 twice) return False for it, which made the
    board look like it had four holes fewer than the drill file.  The drill size is asked
    instead, and a pad whose drill is not square is a routed slot.
  - A slot is emitted as Xstart Ystart G85 Xend Yend: one feature, whose owner is the pad at
    its midpoint, not at either end.  Comparing ends against pad centres leaves four pads
    undrilled and eight holes ownerless; comparing midpoints closes it without knowing the
    pad's orientation.

Y is compared as an absolute value because Excellon output negates the board's Y axis
(measured: the via at (10.135285, +24.711038) drills as X10.135Y-24.711).

    "<KiCad>/bin/python.exe" pads.py BOARD.kicad_pcb PTH.drl NPTH.drl [--json OUT.json]
"""
import collections
import io
import json
import re
import sys

import pcbnew

TOL_MM = 0.0025  # the drill file rounds to the micrometre, so 1 um is the same hole


def blocks(text, kind):
    """Parenthesis-balanced blocks of the given token, as written in the board file."""
    for m in re.finditer(r"\(" + kind + r"[\s(]", text):
        depth, i = 0, m.start()
        while i < len(text):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        yield text[m.start():i + 1]


def via_holes(path):
    """[(x, y, net)] for every via.  Nets matter: the question is which net loses a hole."""
    text = io.open(path, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
    out = []
    for blk in blocks(text, "via"):
        at = re.search(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)", blk)
        net = re.search(r'\(net\s+(?:\d+\s+)?"([^"]*)"', blk)
        if at:
            out.append((float(at.group(1)), float(at.group(2)),
                        net.group(1) if net else "?"))
    return out


_CACHE = {}


def pad_holes(path):
    """[(ref, pad, x, y, drill_x, drill_y, plated, slotted)] as KiCad places them."""
    if path in _CACHE:
        return _CACHE[path]
    board = pcbnew.LoadBoard(path)
    out = []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            d = pad.GetDrillSize()
            if not (d.x > 0 and d.y > 0):
                continue
            pos = pad.GetPosition()
            out.append((fp.GetReference(), pad.GetPadName(), pos.x / 1e6, pos.y / 1e6,
                        round(d.x / 1e6, 4), round(d.y / 1e6, 4),
                        pad.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH, d.x != d.y))
    _CACHE[path] = (pcbnew.GetBuildVersion(), out)
    return _CACHE[path]


def drill_features(path):
    """(round positions, slot midpoints, lines read) from an Excellon file."""
    rounds, slots, lines = [], [], 0
    for raw in io.open(path, encoding="utf-8", errors="replace"):
        line = raw.strip()
        pairs = re.findall(r"X(-?[\d.]+)Y(-?[\d.]+)", line)
        if not pairs:
            continue
        lines += 1
        if "G85" in line and len(pairs) >= 2:
            (x1, y1), (x2, y2) = pairs[0], pairs[1]
            slots.append(((float(x1) + float(x2)) / 2.0, abs(float(y1))))
        else:
            rounds += [(float(x), abs(float(y))) for x, y in pairs]
    return rounds, slots, lines


def match(objects, positions):
    """Greedy nearest-within-tolerance matching; returns (unmatched objects, spare holes)."""
    free = list(positions)
    missing = []
    for x, y, who in objects:
        hit = next((i for i, (px, py) in enumerate(free)
                    if abs(px - x) <= TOL_MM and abs(py - abs(y)) <= TOL_MM), None)
        if hit is None:
            missing.append(who)
        else:
            free.pop(hit)
    return missing, free


def audit(board_path, drl, kind):
    """One board file against one drill file, for plating of the given kind."""
    vias = via_holes(board_path)
    version, pads = pad_holes(board_path)
    plated = [p for p in pads if p[6]]
    unplated = [p for p in pads if not p[6]]
    rounds, slots, lines = drill_features(drl)
    mine = plated if kind == "PTH" else unplated
    objects = ([(x, y, "via %s @ (%s, %s)" % (n or "?", x, y)) for x, y, n in vias]
               if kind == "PTH" else [])
    objects += [(p[2], p[3],
                 "pad %s.%s d=%s%s @ (%s, %s)"
                 % (p[0], p[1], p[4], " slot" if p[7] else "", p[2], p[3]))
                for p in mine]
    missing, spare = match(objects, rounds + slots)
    return {
        "board": board_path, "drill": drl, "kind": kind, "kicad": version,
        "board_objects": len(objects), "drill_lines": lines,
        "drill_positions": len(rounds) + len(slots), "drill_slots": len(slots),
        "pads_plated": len(plated), "pads_unplated": len(unplated),
        "pads_slot_drilled": sum(1 for p in pads if p[7]), "vias": len(vias),
        "reconciles": not missing and not spare,
        "board_objects_with_no_hole": missing, "holes_with_no_board_object": spare,
    }


def main(argv):
    board_path, pth_drl, npth_drl = argv[1:4]
    out_json = argv[argv.index("--json") + 1] if "--json" in argv else None
    report = []
    for kind, drl in (("PTH", pth_drl), ("NPTH", npth_drl)):
        r = audit(board_path, drl, kind)
        report.append(r)
        print("\n%s  %s\n  %d board hole objects (%d vias, %d/%d plated/unplated pads, "
              "%d slot-drilled) vs %d drill lines / %d positions / %d slots\n"
              "  reconciles: %s\n    objects with no hole: %s\n"
              "    holes with no object: %s"
              % (r["kicad"], kind, r["board_objects"], r["vias"], r["pads_plated"],
                 r["pads_unplated"], r["pads_slot_drilled"], r["drill_lines"],
                 r["drill_positions"], r["drill_slots"], r["reconciles"],
                 r["board_objects_with_no_hole"], r["holes_with_no_board_object"]))
    if out_json:
        with io.open(out_json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(report, fh, indent=2, sort_keys=True)
        print("\nwrote %s" % out_json)
    return 0 if all(r["reconciles"] for r in report) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
