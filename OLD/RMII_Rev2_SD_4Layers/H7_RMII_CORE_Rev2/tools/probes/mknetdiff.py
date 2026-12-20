"""Assemble the netlist-neutrality evidence for the beta package.

The claim the package has to support is narrow and load-bearing: the head schematic drives
the same netlist as the shipped release, so the two clean-ups (silk font, stranded wires)
changed no connectivity.  The comparison itself is made through Konnect's
export_netlist_summary -- pin.net per (reference, pin number), the net name sets, the
reference sets -- and its result is handed to this script as JSON.  What this script adds
is the part a tool result cannot carry on its own: the sha256 of the exact two schematic
files that were compared.  Evidence that does not name its inputs is a number, not proof.

Usage::

    py mknetdiff.py PAYLOAD.json OUT.json SCHEMA_A SCHEMA_B

where PAYLOAD.json is the Konnect comparison result, verbatim.
"""
import hashlib
import io
import json
import os
import sys


def sha(path):
    return hashlib.sha256(io.open(path, "rb").read()).hexdigest()


def main(argv):
    if len(argv) != 5:
        raise SystemExit(__doc__)
    payload_path, out_path, schema_a, schema_b = argv[1:]
    payload = json.load(io.open(payload_path, encoding="utf-8"))
    doc = {
        "what": "netlist of the beta head schematic against the shipped release schematic",
        "method": ("Konnect export_netlist_summary on each file, then compared "
                   "pin-by-pin on (reference, pin number) -> net, plus the sets of net "
                   "names and of references"),
        "inputs": {
            "head_schematic": {"path": schema_a, "sha256": sha(schema_a)},
            "release_schematic": {"path": schema_b, "sha256": sha(schema_b)},
        },
        "result": payload,
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    print("%s\n  head %s\n  release %s\n  identical: %s"
          % (out_path, doc["inputs"]["head_schematic"]["sha256"][:12],
             doc["inputs"]["release_schematic"]["sha256"][:12],
             payload.get("netlist_identical")))
    return 0 if payload.get("netlist_identical") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
