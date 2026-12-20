# RMII_SD_RevII - the Rev 1.1 board, released

This is the **release** of the Rev 1.1 board. The fab set is orderable and every number here was
measured on the files in this folder. The two things that were still yours to decide at beta stage
are recorded with your rulings of 2026-12-17 at the end of `RELEASE-NOTES.md`: the `/TD_P`
release-debt declaration is yours and you have closed it - on this head the pad is connected and
the board's own DRC reports 0 unrouted - and the `p13.py` literals in the Rev 1.0 truth pack stay
as they are, for later. Neither one holds up ordering this board: both are about files this package
does not write.

**It supersedes `RMII_SD_Rev1_1_BETA\`, and it is the same board.** Not a re-spin: the head here
is byte-identical to the beta head - board `e76b26a3b903`, schematic `13d4fe0530f6`, `.kicad_pro`
`b5cd0cb00bd3`, `.kicad_prl` `391919273f33` - built by the same script with the same 93 gate rows,
which pass. What changed between the two folders is the status and the notes, not the copper;
`manifest.json` records `stage: release` and `supersedes: RMII_SD_Rev1_1_BETA`. Nothing here
writes into `162_SD\RMII_SD_Rev1\`: that folder is read as a reference only, and it stayed
byte-clean. It sits under `162_SD\` because the project was reorganised on 2026-12-17 into
`161_NoSD\` (non-SD boards) and `162_SD\` (SD boards), which is also why this folder does; the move
carried no bytes with it, and `relclean.py --only hw/` re-run against the new root still reports 52
of 52 release files identical to the install manifest. The head is your Rev 1.1 files from
`RMII_SD_Rev1_FIX\released-board\` plus the two clean-ups you approved, and nothing else.

## The head, and exactly what changed

| file | bytes | SHA-256 (12) | where it comes from |
|---|---|---|---|
| `H7_RMII_CORE_Rev1.kicad_pcb` | 1 806 680 | `e76b26a3b903` | your `a735f8e08498` **minus 73 silk face declarations** |
| `H7_RMII_CORE_Rev1.kicad_sch` | 602 268 | `13d4fe0530f6` | your `02f74ad899ce` **minus 14 stranded wires and 12 stranded junctions** |
| `H7_RMII_CORE_Rev1.kicad_pro` | 10 608 | `b5cd0cb00bd3` | yours, byte-identical |
| `H7_RMII_CORE_Rev1.kicad_prl` | 2 703 | `391919273f33` | yours, byte-identical |

**1. Silk font.** Your board's 73 `F.SilkS` text blocks each declared `(face "Corbel
Light" ...)`, which asks for a TrueType stroke the fab plot cannot honour at silk widths.
Deleting the face declaration *is* the cure - it puts the text back on the stroke font -
and the 73 blocks, their strings, positions and layers are untouched. Proof, not
assertion: this head's `F_Silkscreen.gto` is event-identical and normalised-sha-identical
to the gerber the release shipped (`tools\probes\gerbcmp.py`, and the `silk layer identical
to release` gate row), so the ink on the board did not move.

**2. Stranded wires.** 14 wires and 12 junctions in the schematic had one endpoint only.
They were deleted, not tied down; `tools\probes\provenance.py` reports the diff as 26
uuids and nothing else. ERC goes from **16 rows to 2** - the 14 that disappear are those
stubs talking to themselves.

Measured effect of both, on this head, with kicad-cli as the authority:

| | this head |
|---|---|
| DRC violations | **148 rows, 0 errors** (100 `silk_over_copper` + 48 `silk_overlap`, the release's own declared silk debt, unchanged) |
| Unrouted / schematic parity | **0 / 0** |
| ERC | **2 rows**: 1 error + 1 already-waived warning, U2 pins 48/73 (VCAP) - the release's shipped steady state |
| Netlist vs the release | 209 components, 73 nets, 470 pins, **0 differences** |
| Cross-net track shorts | **0**, counted out of the track geometry itself, not read from a report (`RELEASE-NOTES.md` §1) |

## Two different boards have been called "Rev 1", so this folder names them by hash

| SHA-256 (12) | file | segments / vias | `/TD_P` at U4/21 | silk | DRC |
|---|---|---|---|---|---|
| `607410de15c0` | `RMII_SD_Rev1_FIX\rebuild-glue\proj\sdcore.kicad_pcb` | 1 228 / 129 | not routed | stroke | 148 rows, 0 errors, **1 unrouted** |
| `16c246d71c91` | `162_SD\RMII_SD_Rev1\hw\H7_RMII_CORE_Rev1.kicad_pcb` | 1 232 / 131 | routed | stroke | **155 rows, 7 errors**, 0 unrouted - of which **2 are cross-net shorts** |
| `a735f8e08498` | your Rev 1.1, `RMII_SD_Rev1_FIX\released-board\` | 1 237 / 130 | routed | Corbel ×219 | 148 rows, 0 errors, 0 unrouted |
| `e76b26a3b903` | **this head** | 1 237 / 130 | routed | stroke (silk), Corbel on Fab only | **148 rows, 0 errors, 0 unrouted** |

`RELEASE-NOTES.md` says what that costs. The Rev 1.0 fab package you shipped is the output of
`607410de15c0`, not of the board file that sits next to it, and its drill is short three
plated holes. And that board file has **two cross-net shorts** `607410de15c0` does not: its
`/RXD0_M` run is on **B.Cu**, where it crosses `/PB7` at (21.6722, 32.2960) and `/PB9` at
(22.4459, 32.2960); the same coordinates on **In2.Cu** - which is where the release's own
gerbers plot that run - cross nothing. Five of its other error rows are a stale saved zone
fill, not copper. §1 of `RELEASE-NOTES.md` has the measurements, and the defect is in the
`.kicad_pcb` only: the fab package is the clean state.

## Gates

**93 gate rows, 0 failures.** `manifest.json` embeds the whole table, the measurements behind
it, and a sha256 for every file in this folder; `tools\mkbeta.py`'s `EXPECT` table holds every
expected value and names the measurement that fixed it, so none of them is a wish.

Read the re-runnability precisely, because the two halves differ. `py tools\mkbeta.py --gate`
measures the **staged** head and the read-only Rev 1.0 reference by absolute path, so it only
re-runs on the machine that built this folder: it repeats the measurements, it does not re-derive
this folder's copies from them. It was run from inside this folder on 2026-12-17, after delivery,
and passed with the same 93 rows. Five of the probe JSONs it reads resolve into the `evidence\`
folder shipped here - `fab-origin.json`, `release-debt-gate.json`, the two Konnect DRC runs and
`drill-reconcile-shipped-release.json` - which is what makes that possible; the rest (the staged
DRC and ERC reports, the drill reconciliation of this head, the netlist diff) are read from the
build workspace by absolute path. It describes this folder because those staged bytes are the bytes
this folder holds: the four sources at the root and the 15 gerbers and 4 drills under `fab\` are
exactly what `manifest.json` hashes, and the manifest's `head` block carries the same four hashes
as the table above.

The probes are the portable half: each takes a path, so they run against the copies in this
folder and settle a doubt without trusting any sentence in these notes.

```
py tools\probes\crosschk.py --all H7_RMII_CORE_Rev1.kicad_pcb   # shorts, from track geometry
"C:\Program Files\KiCad\10.0\bin\python.exe" tools\probes\pads.py H7_RMII_CORE_Rev1.kicad_pcb fab\drill\H7_RMII_CORE_Rev1-PTH.drl
py tools\probes\uuidlayer.py de05c791-f76f-403f-bd65-21ea591c5883 <board> <board>
py tools\probes\manifestcheck.py manifest.json                     # folder vs manifest, re-hashed
py tools\probes\whoholds.py RELEASE-NOTES.md                       # which process has it open
```

The `uuidlayer.py` line is the Rev 1.0 defect in a line, and it is the reason the first line above
reads 0: asked for the segment the DRC rows blame, by its own UUID, it reports `B.Cu` in
`162_SD\RMII_SD_Rev1\hw\` and `In2.Cu` in `RMII_SD_Rev1_FIX\fixed-board\`, same endpoints. §1 has the
rest. `manifestcheck.py` is the one to run first if you distrust this page: it re-hashes the folder
and says whether `manifest.json` still tells the truth about it, including an unlisted file that
turned up. `whoholds.py` answers the other question this package provokes, the one about the folder
rather than the board: a build that has to rewrite a file refuses while a program holds it, and
"close the program that has it open" is only actionable once you have a name (exit 0 free, 1 held,
2 the API could not say; `--wait 20` polls until it lets go).

The folder itself was built by one command, so it is reproducible rather than a pile of files, and
that command is run from the scratch folder that holds the builder - not from inside a delivered
package. A shipped copy's defaults point back at the build workspace: its `--dest` is the beta and
its `--docs` is a notes folder that exists only where it was built. So
`py tools\mkbeta.py --gate --deliver` run from here stops with that explanation and asks for
`--force` rather than delete a published stage; `--gate` alone is safe and is what the paragraph
above was measured with.

```
py mkbeta.py --gate --deliver --manifest --dest "C:\Users\Fabio\Nextcloud\Projects\160_H7_RMII\162_SD\RMII_SD_RevII" --docs rev2-docs --stage release --supersedes RMII_SD_Rev1_1_BETA --label "H7_RMII_CORE Rev 1.1 release (RMII_SD_RevII)"
```

## This folder is an artifact, not a working copy

Do not route in here. Two reasons, both mechanical rather than procedural.

`--deliver` rewrites whatever `--dest` names, so a hand edit made inside a delivered package is one
build away from being gone. And the board and `fab\` are two artifacts of one event: the gerbers are
the plotted output of the head hash `manifest.json` records. Edit the board here and the folder
reproduces the Rev 1.0 defect in miniature - a board whose copper the fab set does not carry.

That is not hypothetical. On 2026-12-18 a save at 07:33 re-routed three segments of `/X2_MCU_X2`
on In2.Cu in this folder's board file: `(23.1747, 25.9849)/(23.1747, 26.5422)` became
`(22.59, 25.67)/(22.66, 26.58)`. The edit itself was clean - 1 237 segments, 130 vias, 0 cross-net
shorts, DRC 148 rows / 0 errors / 0 unrouted, identical to the head - but `H7_RMII_CORE_Rev1-In2_Cu.g2`
in the same folder kept drawing the old waypoints (4 coordinate lines at `X23174700`, none at
`X22590000`), and `manifestcheck.py` caught it in one line:

```
changed since recorded : 2  ['H7_RMII_CORE_Rev1.kicad_pcb', 'H7_RMII_CORE_Rev1.kicad_prl']
```

Run that checker after opening anything here. Routing changes belong at the generator source, then
`--export` re-plots the fab set from the saved board, then the gate and `--manifest` re-publish the
folder so board, gerbers and manifest are the same event again.

Restoring this folder the same morning found a second defect, in the builder rather than the board.
`--deliver` used to `shutil.rmtree(DEST)` and then write, and that is how a published folder ends up
half gone: it deleted everything but three files before the delete died on `RELEASE-NOTES.md`, held
by a program the build cannot close. A file held *without read sharing* cannot even be hashed here,
so the build cannot prove it already carries the bytes it would write - it has to be released.
`--deliver` therefore builds the package in scratch first and writes it in file by file: nothing in
the published folder is touched until every file it must change has been tested openable, it waits
`HOLD_WAIT` seconds for a sync client or an indexer to let go, and it names the holder through
`tools\probes\whoholds.py`. What a delivery contains did not change; the order of operations did.

## Ordering

`fab\` holds the 15 plotted layers, the PTH and NPTH drill plus their maps, placement,
BOM, the DRC report and two renders - the same set shape as the Rev 1.0 release, so the
two packages can be compared file for file.

The drill reconciles with this board in both directions: **187 plated features** (130 vias
+ 57 plated pad holes, 4 of them routed slots matched at their midpoint) and **4 unplated
holes**, every one matched to the object that makes it, by two independent authorities -
regexes over the board text in `mkbeta.py`, and KiCad's own `pcbnew` in
`tools\probes\pads.py`.

## Left alone on purpose

- **The `F.Fab` fields keep Corbel** (146 blocks). Fab is not in the 15-layer plot set, so
  that font never reaches an artifact; changing it would have made the head diff bigger for
  no fabricated gain.
- **The ERC state is the release's.** One error and one already-waived warning on the VCAP
  pin pair. No second exclusion was added to quiet the report - the shipped release has
  the identical state, so it ships documented instead of suppressed.
- **No rule-set, stackup or net-class edits.** Your `.kicad_pro` is shipped byte-for-byte,
  and it is byte-identical to the release's `hw\H7_RMII_CORE_Rev1.kicad_pro`
  (`b5cd0cb00bd3`) - so this head was gated with exactly the rule set the release used,
  not a softer one.
- **The durable fix belongs in the generator input.** Rev 1.0 came out of `hw\`, and this
  head is a hand-cleaned copy of your files. Make the same two changes there, or the next
  build loses them.
