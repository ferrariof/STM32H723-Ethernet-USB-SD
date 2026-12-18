# `released-board/` — state A, the bytes that were delivered

Why this copy exists: the released board file was **overwritten in place** when you saved in
PCB Editor. `RMII_SD_Rev1\hw\H7_RMII_CORE_Rev1.kicad_pcb` is state **B** now, and the only
copy of the delivered bytes was under
`C:\Users\Fabio\AppData\Local\Temp\opencode\h7core_sd\tmp\stage\`, which is a temporary tree
that will not survive. These are those bytes, put somewhere durable.

| file | bytes | sha256 (first 12) | against the release manifest |
|---|---|---|---|
| `H7_RMII_CORE_Rev1.kicad_pcb` | 964 960 | `607410de15c0` | **matches** `hw/H7_RMII_CORE_Rev1.kicad_pcb` |
| `H7_RMII_CORE_Rev1.kicad_sch` | 522 924 | `7bf5c214192c` | **matches** `hw/H7_RMII_CORE_Rev1.kicad_sch` |
| `H7_RMII_CORE_Rev1.kicad_prl` | 2 304 | `58b5846a7fba` | **matches** `hw/H7_RMII_CORE_Rev1.kicad_prl` |
| `H7_RMII_CORE_Rev1.kicad_pro` | 2 832 | `0042b89fa9fe` | **does not match** the manifest's `1351222161a3` / 2 865 B |
| `netlist_rev1.xml` | 144 403 | `ab37a0dd7ee2` | the netlist the board was built from |

The `.kicad_pro` difference is expected and is not a lost artifact: the staged file is the
`proj/sdcore.kicad_pro` template before the build tree's delivery step post-processed it for
release. That step is not a delivered file — the release ships `tools\installed_check.py` to
verify the install, not the installer — so do not go looking for an `install.py`.
The delivered project file in `hw\` is the authoritative copy — it is still on disk (2 865 B in the
manifest; your session saved a 10 608 B version, which is the third stale manifest record).
Use `hw\H7_RMII_CORE_Rev1.kicad_pro` if you want the delivered project settings, and
`install-manifest-refreshed.json` one level up for the records that match today's bytes.

**Never open `released-board\H7_RMII_CORE_Rev1.kicad_pcb` and save it back into `hw\`.** The
project files in `hw\` point at the schematic and netlists in the delivered layout; this
folder is a reference copy. To compare the two board states side by side, open each with
PCB Editor's diff, or compare the DRC results in `..\fixed-board\drc-after-fix.json` against
the numbers in `..\FIXES.md`.
