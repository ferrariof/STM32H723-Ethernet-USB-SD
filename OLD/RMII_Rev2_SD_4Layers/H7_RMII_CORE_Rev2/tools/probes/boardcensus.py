"""Census of every .kicad_pcb in the project: which file is actually which.

Read-only. Walks the project tree, normalises CRLF, and prints the identifying facts
for each board: hash, size, mtime, KiCad format version, copper census, whether the
/TD_P fix exists (a track starting at U4/21's pad), the silk font state, and the
project-side rule state. Nothing here trusts a filename.

Usage: py boardcensus.py ROOT
"""
import hashlib
import io
import os
import re
import sys
from datetime import datetime

ROOT = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\Fabio\Nextcloud\Projects\160_H7_RMII"
TD_P_ANCHOR = "(start 10.13 25.6191)"


def scan(path):
    raw = io.open(path, "rb").read()
    t = raw.decode("utf-8", "replace").replace("\r\n", "\n")
    ver = re.search(r"\(version (\d+)\)", t)
    gen = re.search(r'\(generator "([^"]*)"', t)
    items = {"segment": len(re.findall(r"\(segment[\s(]", t)),
             "via": len(re.findall(r"\(via[\s(]", t)),
             "zone": len(re.findall(r"\(zone[\s(]", t)),
             "footprint": len(re.findall(r"\(footprint ", t))}
    tdp = len(re.findall(r'\(net "/TD_P"\)', t))
    tdp_indexed = len(re.findall(r'"/TD_P"', t))
    nets_table = bool(re.search(r"\(nets\b", t))
    return {
        "bytes": len(raw),
        "sha": hashlib.sha256(raw).hexdigest()[:12],
        "mtime": datetime.fromtimestamp(os.path.getmtime(path)).strftime("%m-%d %H:%M:%S"),
        "version": ver.group(1) if ver else "?",
        "generator": (gen.group(1) if gen else "?")[:26],
        "named_nets": not nets_table,
        "items": items,
        "tdp_net_refs": tdp,
        "tdp_mentions": tdp_indexed,
        "tdp_fixed": TD_P_ANCHOR in t,
        "corbel": t.count("Corbel"),
        "render_cache": t.count("(render_cache"),
        "stackup": "(stackup" in t,
        "net_class": "(net_class" in t,
    }


rows = []
for dirpath, dirnames, filenames in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in (".history", ".git")]
    for f in filenames:
        if f.endswith(".kicad_pcb") and not f.startswith("~"):
            p = os.path.join(dirpath, f)
            rows.append((p, scan(p)))

rows.sort(key=lambda r: (-r[1]["bytes"], r[0]))
for p, r in rows:
    rel = p.replace(ROOT + os.sep, "")
    print("%-58s %9d B  %s  %s" % (rel[:58], r["bytes"], r["sha"], r["mtime"]))
    print("    fmt %s  gen %-26s nets: %s"
          % (r["version"], r["generator"], "named (no index table)" if r["named_nets"] else "indexed table"))
    print("    %d segments  %d vias  %d zones  %d footprints"
          % (r["items"]["segment"], r["items"]["via"], r["items"]["zone"], r["items"]["footprint"]))
    print("    /TD_P: %d net refs, %d mentions, track at U4/21 pad: %s"
          % (r["tdp_net_refs"], r["tdp_mentions"], "YES" if r["tdp_fixed"] else "no"))
    print("    silk: Corbel x%d, render_cache x%d   rules: stackup=%s net_class=%s"
          % (r["corbel"], r["render_cache"], r["stackup"], r["net_class"]))

print("\n%d boards found. Distinct hashes: %d" % (len(rows), len({r["sha"] for _, r in rows})))
