"""Run the release's own debt gate over several DRC reports, and report what each board gets.

``RMII_SD_Rev1/hw/release.py`` is the Rev 1.0 project's own statement of what its board is
allowed to look like: which pads may be unrouted, and how many silk rows it carries.  It is also
the release's own authority on whether a DRC report belongs to the board it declared, which
makes it the cheapest possible test of whether two reports describe the same board: run the gate
over both and read where it stops agreeing.

It is loaded by path, not imported from a package, and bytecode is switched off first because
the release directory is read-only and an ordinary import would drop ``__pycache__`` in it.

Three different things come out of a refusal and are reported apart: an error row (the board is
wrong), an undeclared open pad (the board is ungated), and a declared pad that is no longer open
(the board is better than the declaration, and release.py refuses it anyway until the entry is
deleted -- its own docstring calls closing debt "never a failure", its ``gate`` does not).

    py relgate.py --release RMII_SD_Rev1/hw/release.py [--label NAME] REPORT.json [...]

A report is named on the command line and given a name of its own with ``--label``, in the order
the reports are given: two of the reports this probe is pointed at are both called ``drc.json``
inside a directory called ``fab``, so the path alone would not say which board asserted what.
"""
import argparse
import io
import json
import os
import sys

sys.dont_write_bytecode = True          # the release tree must not gain __pycache__
import importlib.util                   # noqa: E402


def load(path):
    spec = importlib.util.spec_from_file_location("declared_release_debt", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def counts(report):
    """(rows, errors, warnings) of a kicad-cli DRC report, by severity, plus unrouted rows."""
    d = json.load(io.open(report, encoding="utf-8"))
    vios = d.get("violations") or []
    err = sum(1 for v in vios if v.get("severity") == "error")
    warn = sum(1 for v in vios if v.get("severity") == "warning")
    kinds = {}
    for v in vios:
        kinds[v.get("type") or "?"] = kinds.get(v.get("type") or "?", 0) + 1
    return {
        "violations": len(vios), "errors": err, "warnings": warn,
        "unconnected": len(d.get("unconnected_items") or []),
        "schematic_parity": len(d.get("schematic_parity_items") or []),
        "by_type": dict(sorted(kinds.items())),
    }


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", required=True, help="path to the release's hw/release.py")
    ap.add_argument("reports", nargs="+", help="kicad-cli DRC JSON reports to grade")
    ap.add_argument("--label", action="append", default=[],
                    help="name for a report, in the order the reports are given; the filename "
                         "is used for any report left unlabelled")
    ap.add_argument("--json", help="write the machine-readable result here")
    a = ap.parse_args(argv)

    mod = load(a.release)
    print("declaration %s" % os.path.abspath(a.release))
    print("  declared unrouted pads : %d (%s)"
          % (mod.MAX_UNROUTED,
             ", ".join("%s %s" % ("/".join(e["pads"]), e["net"]) for e in mod.DECLARED)
             or "none"))
    print("  declared silk rows     : %s" % json.dumps(mod.SILK_DEBT, sort_keys=True))

    out = {"release_py": os.path.abspath(a.release),
           "declared": {"unrouted": mod.MAX_UNROUTED,
                        "pads": ["/".join(e["pads"]) + " " + e["net"] for e in mod.DECLARED],
                        "silk_rows": dict(mod.SILK_DEBT)},
           "reports": []}
    refused = retired = matched = 0
    # The label travels with the row: two of these reports are both called drc.json in a
    # directory called fab, so the path alone would not tell the reader which board said what.
    for i, report in enumerate(a.reports):
        label = a.label[i] if i < len(a.label) else os.path.basename(report)
        res = mod.grade(report)
        c = counts(report)
        # The gate's own first rule is "zero violations of any non-DRC_OK category", which lives
        # in build_pcb.gate_drc rather than in grade(), so it is applied here from the same numbers.
        #
        # grade() puts three different things in `problems` and gate() raises on all of them, and
        # they are not the same finding: a board with an error row is a bad board, a board with an
        # undeclared open pad is an ungated board, and a board with no open pad left is a board
        # that is BETTER than the declaration.  release.py's own docstring says closing the debt
        # "is never a failure", yet gate() still refuses it until the entry is deleted, so the
        # three are separated here rather than reported as one verdict.
        hard = list(res["problems"])
        if c["errors"]:
            hard.append("%d DRC error row(s): the release accepts zero violations of any "
                        "non-declared category" % c["errors"])
        closed = hard and all(p.startswith("declared release debt is closed") for p in hard)
        print("\n%s  (%s)" % (label, os.path.abspath(report)))
        print("  %d violation rows (%d error, %d warning), %d unrouted, %d schematic parity"
              % (c["violations"], c["errors"], c["warnings"], c["unconnected"],
                 c["schematic_parity"]))
        print("  by type      : %s" % json.dumps(c["by_type"], sort_keys=True))
        print("  gate: open=%s undeclared=%s retire=%s"
              % (res["open"] or "none", res["undeclared"] or "none", res["retire"] or "none"))
        for p in hard:
            print("  %s: %s" % ("NOTE" if closed else "PROBLEM", p))
        if not hard:
            print("  verdict      : matches the declaration as it stands")
            matched += 1
        elif closed:
            print("  verdict      : nothing is wrong with this board; the declaration is what "
                  "has to change (delete %s from DECLARED)" % ", ".join(res["retire"]))
            retired += 1
        else:
            print("  verdict      : refused by the declaration")
            refused += 1
        out["reports"].append({"report": os.path.abspath(report), "label": label, "counts": c,
                               "grade": {k: res[k] for k in ("open", "undeclared", "retire")},
                               "hard_problems": [p for p in hard if not p.startswith(
                                   "declared release debt is closed")],
                               "debt_closed_on_this_board": res["retire"],
                               "declared_closes_in": [e.get("closes_in") for e in mod.DECLARED],
                               "verdict": ("matches" if not hard else
                                           ("debt_closed" if closed else "refused"))})
    print("\n%d report(s) match the declaration as written, %d are the declaration's debt "
          "closed on a better board, %d are refused" % (matched, retired, refused))
    if a.json:
        with io.open(a.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(out, fh, indent=2, sort_keys=True)
        print("wrote %s" % a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
