# What the Rev 1.0 release contains, measured on the files

## 0. What this folder is, and what the old stage names in it mean

This is the **Rev 1.1 release**, `RMII_SD_RevII\`. Its head is the board `e76b26a3b903` and
schematic `13d4fe0530f6` that `README.md` describes, byte-identical to the head
`RMII_SD_Rev1_1_BETA\` shipped, so every measurement below describes the board in this folder.

One caveat to read before the tables, because the tool layer was not renamed when the stage
changed: the builder is still `tools\mkbeta.py`, some of its 93 gate rows are still named after
the beta stage (`beta: board vias its own drill misses`, `cross-net track shorts, beta head`),
and two evidence files are still called `beta-head-*`. Those names denote the stage that
**measured** this head, not a second board. There is one head in this folder, `--gate` measures
its bytes rather than a folder, and `manifest.json` records `stage: release`. Renaming them would
rewrite every command quoted below and every hash in `manifest.json` for no measured gain, so they
are disclosed here instead of quietly kept.

A second caveat of the same kind, and this one moves paths rather than bytes: on 2026-12-17 the
project was reorganised into `161_NoSD\` (the non-SD boards) and `162_SD\` (the SD boards), so the
read-only Rev 1.0 release that this page measures moved from `RMII_SD_Rev1\` to
`162_SD\RMII_SD_Rev1\`. Every path in these notes is the new one. The move carried no bytes with
it: the board file is still `16c246d71c91`, `relclean.py --only hw/` re-run against the new root
still reports **52 of 52** release files identical to the pack's install manifest (newest mtime
2026-12-12 19:13:13), and `relgate.py` and `faborigin.py` were re-run over the new paths on
2026-12-17 and reproduced every number in §1 and §3 - `jsonsame.py` says the fresh output differs
from the earlier one only in the recorded paths, which is the statement a folder move should
produce and the reason `evidence\release-debt-gate.json` and `evidence\fab-origin.json` above
name paths that exist today.

This page is about the **Rev 1.0 release**, measured on files - what it contains, and where its
prose and its artifacts disagree. Everything here is measured on files on disk with `kicad-cli`
(KiCad 10.0.8) and KiCad's own `pcbnew`, and the probe that produced each line is named at the
bottom. Where the Rev 1.0 artifacts and any prose disagree, the artifacts win.

Two authorities were used deliberately: `kicad-cli` is the gate, and `pads.py` under KiCad's
python asks the same question the drill generator itself asks. Neither carries an argument alone.

## 1. Three boards share this project, and they are three different DRC states

| which board | DRC rows | errors | unrouted | violation multiset |
|---|---|---|---|---|
| `162_SD\RMII_SD_Rev1\hw\H7_RMII_CORE_Rev1.kicad_pcb` (`16c246d71c91`) | **155** | **7** | 0 | `38b3cb88bcf5` |
| the same file, zones refilled on a scratch copy | 150 | **2** | 0 | `77d2dcef61a0` |
| the same file, refilled **and saved**, re-run plain (now `7aa9149244aa`) | 150 | 2 | 0 | `77d2dcef61a0` |
| `RMII_SD_Rev1_FIX\fixed-board\H7_RMII_CORE_Rev1.kicad_pcb` (`cd404348a1c4`) | 148 | 0 | 1 | `22c6d66bf95f` |
| `162_SD\RMII_SD_Rev1\hw\H7_RMII_CORE_Rev1-drc.json`, the report saved in the release | 148 | 0 | **1** | `22c6d66bf95f` |
| `162_SD\RMII_SD_Rev1\hw\fab\drc.json`, the report shipped to the fab | 148 | 0 | **1** | `22c6d66bf95f` |
| a fresh DRC of `607410de15c0`, the board the fab set was plotted from | 148 | 0 | **1** | `22c6d66bf95f` |
| **this beta head** (`e76b26a3b903`) | 148 | 0 | **0** | `22c6d66bf95f` |

Read the multiset column, not the row counts: the two reports inside the release describe
the **same** board, and it is **not** the board file they sit next to. The 7 rows on that
board file are two unrelated problems, and only one of them is copper.

**Five of them (4 `clearance`, 1 `hole_clearance`) are a stale saved zone fill**, all
against `Zone [GND]` or `Zone [3V3]`. `kicad-cli drc --refill-zones` on a scratch copy
removes all five, and saving that refill makes the new fill permanent: the file hashes
differently (`7aa9149244aa`) and a plain re-run still says 150 / 2
(`tools\probes\refillsrc.py`, output shipped as `evidence\release-zone-fill-refillsrc.json`).
So those rows do not mean the copper needs a repour, they mean the board was saved with an
out-of-date fill.

**The other two (`tracks_crossing`) are two hard shorts**, and they survive the refill.
Counting intersections out of the track geometry itself - not reading a report - finds
exactly those two, at the coordinates DRC does not print (DRC prints a track's first
endpoint, not the crossing):

| short | layer | where |
|---|---|---|
| `/RXD0_M` × `/PB7` | B.Cu | (21.6722, 32.2960) |
| `/RXD0_M` × `/PB9` | B.Cu | (22.4459, 32.2960) |

The cause is a copper **layer**, not a position. The nine `/RXD0_M` segments of the run
`(8.8087, 30.443) → (25.6319, 32.7419)` sit on **B.Cu** in the release's board file; no other
board in this project puts a single `/RXD0_M` segment on B.Cu. Counting the layers of that
net's tracks out of the board text (`tools\probes\crosschk.py --layer-of /RXD0_M`) and the
shorts out of the same text (`--all`):

| file | `/RXD0_M` on B.Cu | on In2.Cu | cross-net shorts |
|---|---|---|---|
| `162_SD\RMII_SD_Rev1\hw\H7_RMII_CORE_Rev1.kicad_pcb` `16c246d71c91` | **9** | 16 | **2** |
| `RMII_SD_Rev1_FIX\fixed-board\` `cd404348a1c4` | 0 | 25 | 0 |
| `RMII_SD_Rev1_FIX\released-board\` `a735f8e08498` (your Rev 1.1) | 0 | 23 | 0 |
| `RMII_SD_Rev1_FIX\FinalPCB\released-board\` `a735f8e08498` | 0 | 23 | 0 |
| `h7core_sd\proj\sdcore.kicad_pcb` `607410de15c0` | 0 | 23 | 0 |
| **this beta head** `e76b26a3b903` | 0 | 23 | 0 |

On B.Cu that run crosses the B.Cu runs of `/PB7` (x 21.6722) and `/PB9` (x 22.4459) at
y 32.296. On In2.Cu nothing else is drawn on that line, so the same coordinates are clean.

And the two files do not merely hold similar geometry, they hold the **same object** on different
copper. A DRC row names the track it blames by UUID, and reading that UUID's own block out of each
board file (`tools\probes\uuidlayer.py`) gives one segment, endpoints
`(19.5012, 32.296) → (24.1211, 32.296)`, on **B.Cu** in the release's file and **In2.Cu** in the
pack's fixed board - `de05c791-f76f-403f-bd65-21ea591c5883`, the one both of Konnect's crossing
rows name. Nothing about its shape differs; its layer does. (It is absent from this head and from
the rebuild board, whose re-routing replaced that run with new objects: the identity proof is
release against fixed board, the crossing proof is the geometry counted above.)

KiCad says the layer itself, in the two rows that survive the refill, so this is not only my
parser's reading:

```
tracks_crossing: Track [/PB7] on B.Cu, length 17.1387 mm  / Track [/RXD0_M] on B.Cu, length 4.6199 mm
tracks_crossing: Track [/PB9] on B.Cu, length 13.0079 mm  / Track [/RXD0_M] on B.Cu, length 4.6199 mm
```

The two counts line up: the release's 16 In2.Cu + 9 B.Cu segments are the fixed board's 25
In2.Cu segments, so those **9 segments are the layer moves** `pcbcmp.py` reports between the
two files - identical geometry and net, different copper layer. Your Rev 1.1 head counts 23
In2.Cu segments rather than 25 because its re-routing changed this run's segmentation; one of
the objects that went with it is a `/RXD0_M` via at (25.63, 32.74) - the stray hole §2 counts
in the drill, and the same net the two shorts are on. What every board but the release's
agrees on is **zero** `/RXD0_M` segments on B.Cu.

**The fab was told the truth; the board file was not.** The release's
`fab\gerbers\...-B_Cu.gbl` draws no stroke along y 32.2960 at all, while `...-In2_Cu.g2`
draws one covering x 19.5012 → 24.1211 - the run is on the inner layer in the plotted
copper (`tools\probes\layerchk.py`; this beta's own package measures the same, 0 and 1).
The board file is what a person opens to design Rev 1.2, and opening it opens a design with
two shorts on it.

The timestamps put the board file last: gerbers, drill and `fab\drc.json` at
2026-12-12 **03:10:40-45**, both DRC copies at **05:33:10 / 05:33:14**, and
`hw\H7_RMII_CORE_Rev1.kicad_pcb` at **11:01:56** - about eight hours after the outputs it is
shipped with. `install-manifest-refreshed.json` cannot see this: it hashed the board file
after that write, so it faithfully records the damaged state. Byte-clean is not the same as
correct, which is why §8 claims only the first.

> **Correction, kept because it was published in this pack's first delivery.** An earlier
> version of `pcbcmp.py` keyed track comparisons on geometry and net and left the layer out,
> so it reported the release board and the pack's fixed board as identical copper differing
> only by one stray via. That error hid the defect. The tool now keys tracks on the layer and
> reports layer moves on their own; the same comparison measures **9 segments with identical
> geometry and net on a different layer** (all `/RXD0_M`) plus that via. Both this builder and
> `crosschk.py` count the shorts with separate parsers and agree on the same two coordinates.

The beta head shares the plotted board's violation multiset exactly - silk ink row for
row - and differs by having nothing unrouted. Its copper is checked by measurement, not by
report: 0 cross-net shorts, and the `/RXD0_M` run plotted on In2_Cu, both gated (§10).

## 2. The whole fab package came from `607410de15c0`, under the release's filename

`tools\probes\faborigin.py` re-plots candidate boards with the **release pipeline's own
commands** (LAYERS and arguments mirrored from `hw\export_fab.py`, lines 43-58 and
118-160), then compares every produced file with the 22 files in `hw\fab\`. To keep it an
honest test it discounts only what changes for a reason - `TF.ProjectId` (KiCad derives
that GUID from the **input filename**), every `CreationDate`, the drill's date comment, and
PDF map page objects (its streams are inflated so the maps compare on geometry) - and it
reports separately which filename each file carries.

Three controls, so the answer cannot come from a name:

| control | board | files it reproduces (of 22) |
|---|---|---|
| a | `162_SD\RMII_SD_Rev1\hw\H7_RMII_CORE_Rev1.kicad_pcb` = `16c246d71c91` | **15** |
| b | `h7core_sd\proj\sdcore.kicad_pcb` = `607410de15c0` | 21 |
| c | a **byte-identical copy** of b, staged as `H7_RMII_CORE_Rev1.kicad_pcb` | **22** |

Tally over the 22 files: 14 matched by all three, 7 by b and c, 1 by a and c, **0 by
nobody**. Only control c explains every file. The 8 deciding rows are `drill/PTH.drl`,
`drill/PTH-drl_map.pdf`, `gerbers/F_Cu.gtl`, `gerbers/B_Cu.gbl`, `gerbers/In1_Cu.g1`,
`gerbers/In2_Cu.g2`, `gerbers/job.gbrjob` and `root/drc.json`.

**In one sentence: the copper, drill and DRC report you shipped are `607410de15c0`
plotted out of a file named `H7_RMII_CORE_Rev1.kicad_pcb`, so the Rev 1.0 fab set and the
Rev 1.0 board file are two different designs - and every shipped file that carries a
filename carries `H7_RMII_CORE_Rev1`, which is why the name never gave it away.**

If boards were ordered from that package, these are the plated holes it never asked for.
They exist as vias on the release's board file and have no entry in
`fab\drill\H7_RMII_CORE_Rev1-PTH.drl`:

| net | position | note |
|---|---|---|
| `3V3` | (9.267655, 31.448306) | via on the board file, no hole |
| `/RXD0_M` | (25.63, 32.74) | via on the board file, no hole |
| `/TD_P` | (10.123613, 24.703823) | via on the board file, no hole |
| `3V3` | (8.8005, 31.3115) | hole in the drill, **no via on the board file** |

The arithmetic closes both ways: the shipped drill has 190 holes = 129 vias + 53 pad holes
+ 8 slot ends of the plotted board; this head's drill has 191 = 130 + 53 + 8. Asked the
other way, with `pcbnew`: the release's board file makes 188 plated features against 186
drilled (3 features with no hole, 1 hole with no feature); **this head reconciles exactly -
130 vias + 57 plated pad holes = 187 features, all matched, 4 of them routed slots
matched at their midpoint, plus 4 unplated holes all matched.**

## 3. The release's own gate refuses the release's own board file

`162_SD\RMII_SD_Rev1\hw\release.py` is the project's own statement of its debt: `DECLARED` =
exactly one open pad, `U4/21` on `/TD_P`, `closes_in "Rev 1.1"`; `MAX_UNROUTED = 1`;
`SILK_DEBT = {silk_over_copper: 100, silk_overlap: 48}`; plus the rule that no violation of
a non-declared category is acceptable. `tools\probes\relgate.py` runs that module - loaded
by path, bytecode switched off so nothing is written into the read-only release - over four
reports:

| report | rows / errors / unrouted | verdict |
|---|---|---|
| the shipped `fab\drc.json` | 148 / 0 / 1 | matches the declaration |
| a fresh DRC of `607410de15c0` | 148 / 0 / 1 | matches the declaration |
| a fresh DRC of the board file in `hw\` | **155 / 7 / 0** | **refused**: 7 errors, and the declared `/TD_P` is already closed there |
| that board file, zones refilled | 150 / 2 / 0 | **still refused**: 2 shorts, and the same closed debt |
| this beta head | 148 / 0 / **0** | the declared debt is **closed** |

So the declaration describes the plotted board. Two consequences, both yours to act on:

1. `hw\release.py` must delete `U4/21 /TD_P` from `DECLARED`. Its docstring says closing
   debt "is never a failure", but `gate()` still refuses a board with nothing open - which
   is now any board as good as this head.
2. The board file in `hw\` cannot pass its own project's rule until those 7 errors are
   fixed, and §1 now says what fixing them means: move the `/RXD0_M` run back to In2.Cu to
   clear the 2 shorts, then refill **and save** to clear the 5 zone rows. Refilling alone
   leaves the 2 shorts; moving the layer alone leaves the 5 rows on a board that was saved
   with an out-of-date fill. Fixing them in that file is not enough either: every board in
   this project is generated from `hw\`'s input, so the change has to be made upstream or
   the next build loses it.

## 4. ERC: this head ships the release's own steady state, documented, not suppressed

| schematic | ERC rows |
|---|---|
| your Rev 1.1 as saved (`02f74ad899ce`) | 16 |
| this head (`13d4fe0530f6`) | **2** |
| the release's saved `hw\H7_RMII_CORE_Rev1-erc.json` | 2 |

The 14 rows the stub deletion removes are the stranded wires talking to themselves. What
remains is the release's own state, and it is byte-for-byte the same finding: the
rule/severity/coordinate multiset of this head's report is `9531fd415fb5`, identical to the
release's saved report - `pin_to_pin` between U2 pin 48 and pin 73, one error and one
warning already waived by the project's own exclusion. No second exclusion was added for
the un-waived row, because the shipped release carries exactly that row too.

## 5. Where the copper moved between Rev 1.0 and your Rev 1.1

Measured from the board files (`tools\probes\viafind.py`, `vianet.py`), 131 vias → 130:

- `3V3` moved (9.2677, 31.4483) → **(8.8005, 31.3115)**
- `/TD_P` moved (10.1236, 24.7038) → **(10.135, 24.711)**
- `via at (25.63, 32.74)` deleted, a `/RXD0_M` via - the stray hole in §2's drill table

And the layer, which is the part §1 turns on (`tools\probes\pcbcmp.py`, which keys tracks on
their layer): the release puts **9** of its 25 `/RXD0_M` segments on **B.Cu**, your Rev 1.1 puts
**0** there with all 23 on In2.Cu, and 5 of those 9 reappear in your head as **identical geometry
on a different layer** - a layer move, not a re-route. Against the pack's fixed board the count is
cleaner still: 1232 segments on each side, 9 different, and **all 9 are layer moves** - that board
is the release's board with the `/RXD0_M` run moved to In2.Cu and one via deleted. The segment that
matters is the long horizontal `(19.5012, 32.296) → (24.1211, 32.296)`: on B.Cu it crosses `/PB7`
and `/PB9`, on In2.Cu it crosses nothing, and it is the segment both fab packages draw on
`In2_Cu.g2`.

Against the shipped drill that means this head **gains** the hole at (10.135, 24.711) and
loses none, and the silk gerber is unchanged: `F_Silkscreen.gto` from this head is
event-identical and normalised-sha-identical to the release's, which is the proof that the
silk clean-up moved no ink.

## 6. Neither defect came out of the generator, so the durable fix is a different one

It would be easy to write "the generator emits Corbel text and stranded wires - fix it in
`hw\`". Measured, that is wrong, and being wrong would send the fix to the wrong place:

| question | measurement |
|---|---|
| Does any generator write a face? | `(face ` and `Corbel` appear in **no** file of `162_SD\RMII_SD_Rev1\hw\` or the project-root `hw\` (`.py` and `.json` alike), and in none of the pack's tools |
| Do generator outputs carry faces? | The release board (`16c246d71c91`) and the rebuild board (`607410de15c0`) both: **0** `(face`, **0** `render_cache`. Your Rev 1.1 (`a735f8e08498`): 219 of each |
| Is the face a project setting? | `.kicad_pro` is byte-identical (`b5cd0cb00bd3`) between a stroke-silk board and a Corbel-silk board, so it cannot be the source; the two `.kicad_prl` files differ only in active/visible layers and class colours |
| Are the stranded wires in the generator's schematic? | `hw\H7_RMII_CORE_Rev1.kicad_sch` (`7bf5c214192c`) fresh-ERCs to **2 rows**; your `released-board\H7_RMII_CORE_Rev1.kicad_sch` (`02f74ad899ce`) to **16** |

Both defects arrived with the 2026-12-16 session that produced `released-board\` - board 15:00,
schematic 15:09, project and logic 15:23. KiCad saved 219 text items with an explicit TrueType
face, and the edit left 26 stranded objects behind. So:

- **There is nothing in `hw\` to change for the silk.** The generators already emit stroke text;
  what has to change is what happens on the next GUI save. Check the board editor's text face
  default before saving this head again: a face set there re-adds all 219 declarations and the
  silk gerber changes with them - which the `silk layer identical to release` gate row catches.
- **The stranded wires cannot come back from `hw\` either**, because the generator's schematic
  never had them. They come back from hand edits, which is what the ERC count is for: 2 rows is
  the steady state, 16 says someone left stubs again.

## 7. Two more places where one name means two different files

- **`hw`.** The project root has one and the release has one. The root's belongs to the earlier
  `H7_RMII_CORE` design: its artifacts are `H7_RMII_CORE.*`, it has no `..._Rev1.*` files, and
  its generators differ from the release's (`build_pcb.py` 88 443 B vs 120 484 B, `netlist.py`
  37 816 B vs 40 847 B, `release.py` 9 608 B vs 12 287 B). The generators whose output the
  release's gates describe are the release's own, in `162_SD\RMII_SD_Rev1\hw\`.
- **`released-board`.** The pack ships two folders of that name. The board file is byte-identical
  in both (`a735f8e08498`), but `RMII_SD_Rev1_FIX\released-board\` carries the Rev 1.1 schematic
  (`02f74ad899ce`, 606 010 B, saved 12-16 15:09) and the newer `.kicad_prl`, while
  `RMII_SD_Rev1_FIX\FinalPCB\released-board\` pairs that same board with the release's schematic
  (`7bf5c214192c`, byte-identical to `hw\`'s) and an older `.kicad_prl`. This head came from
  `released-board\`, the pairing where board and schematic are both Rev 1.1.

## 8. The read-only release is provably unchanged

`RMII_SD_Rev1_FIX\install-manifest-refreshed.json` records the project as the pack installed it.
Hashing its 52 `hw/` entries against `162_SD\RMII_SD_Rev1\hw\` gives **52 identical, 0 differing, 0
missing**, newest mtime 2026-12-12 19:13:13 - before any of this work. Over all 67 entries the
same check says 60 identical, 6 differing, 1 missing, and every one of those 7 is dated 12-09 or
12-12, none from this session: the 6 are `docs\2026-12-04-design-h7-rmii-core.md` and four files
in the project's `tools\`, and the "missing" one is a mixed root in the manifest - the file is
present at `162_SD\RMII_SD_Rev1\docs\2026-12-12-rev1-sd-build-log.md` with exactly the manifest's
17 560 bytes. `mkbeta.py` gates the `hw/` subset on every build (the three `release tree:` rows
of the 93).

What that does and does not prove: it proves **nobody edited the release after the manifest was
refreshed**. It does not prove the files are electrically right, because the manifest hashed
`hw\H7_RMII_CORE_Rev1.kicad_pcb` after the last write to it (2026-12-12 11:01:56, the same day
the manifest's newest entry was recorded), so it records the two-shorts state faithfully. §1
is where that state is measured, and `install-manifest-refreshed.json` cannot see a defect that
was already in the file when it was hashed.

One honest caveat: a hash manifest cannot see a file that was created and then deleted, and an
early probe of mine did create `hw\__pycache__` by importing `release.py`. It is gone, the
newest-mtime figure is what shows nothing was left behind, and every probe since loads that
module with bytecode writing switched off (`relclean.py` re-runs the whole comparison).

## 9. Two tools on one defective board, and what each report can be made to say

The same staged copy of the release's board file, checked by both tools on 2026-12-17:

| check | Konnect (`run_drc`, `limit: 400`) | kicad-cli, `--severity-all --schematic-parity` |
|---|---|---|
| DRC of the release board copy | **155 rows, 7 errors** - `clearance` 4, `hole_clearance` 1, `tracks_crossing` 2, `silk_overlap` 48, `silk_over_copper` 100; **no `type` field on any row**, `rule` populated | **155 rows, 7 errors**, typed |
| DRC of this head | 148 rows, 0 errors, 0 unconnected, parity a checked zero | 148 rows, 0 errors, 0 unrouted, 0 parity; the two kicad-cli reports this package writes (root and `fab\`) come out byte-identical |
| ERC of the schematic this head ships | 1 row (the excluded one is suppressed) | 2 rows, the waived one present with `excluded: true` |

On the defective board the two tools agree row for row, which is the result worth having: no
green run is available from Konnect here either, and the two shorts appear in both. **A claim of
mine in an earlier draft of these notes does not survive that re-run**: I recorded 150 rows / 2
errors from Konnect on this board and wrote that it omitted the five zone rows against
`Zone [GND]`. Re-measured with the same tool over the same bytes it reports the full 155 / 7, so
the difference was in my earlier call and not in the board, and I cannot reproduce it. The
correction stays here rather than being deleted, because what the re-run *does* establish about
Konnect's reports is something a reader needs before trusting a DRC histogram:

- A violation row carries no `type`; `rule` is populated and is what a histogram has to be built
  on. A script grouping on `type` sees one anonymous bucket of 155 rows.
- `limit` defaults to **50 rows**, so a plain call returns a truncated list; the response reports
  `truncated`, and the run above passed `limit: 400` to get all 155.
- The report **file** Konnect writes keeps four keys - `violations`, `unconnected_items`,
  `schematic_parity`, `schematic_parity_diagnostic`. `truncated`, `zones_refilled` and `source`
  exist only in the call's response, so they cannot be re-checked from the copies in `evidence\`;
  this package gates the four keys the file really has, and those three are described below as
  response values rather than asserted as measurements. For the record, the call above answered
  `truncated: false`, `zones_refilled: false`, `source: "saved_file"` - it re-poured nothing and
  read the fill already in the file, exactly as `kicad-cli` does on a plain run.
- `schematic_parity` tells a checked zero from an unchecked one **in the file**: `[]` with no
  diagnostic on this head, `null` plus a diagnostic on the staged release copy, whose text says the
  parity test could not fetch a netlist because the schematic is not beside the board. An empty
  parity result is not a passing parity test - which is also why §1's board was staged with its
  `.kicad_pro` and `.kicad_prl` and graded by `kicad-cli` with `--schematic-parity`.
- Konnect's crossing rows put their position on the **first offending item** - y 23.3057 and
  24.4572 - not on the intersection, which is y 32.2960 in both rows; the item entries do carry the
  right coordinates. Copy the item, not the row.

Both Konnect reports are shipped, so none of the above is a quotation:
`evidence\released-board-konnect-drc.json` (the 155 / 7) and
`evidence\beta-head-konnect-drc-recheck.json` (this head, re-run the same day as the release
board, so the agreement cannot be an artefact of when one of them was taken), beside
`evidence\drc-konnect.json` and `evidence\erc-konnect.json` from the head as built. `kicad-cli`
remains the authority for this package's gates: it types its rows, it honours `--severity-all`,
and its reports are what §1's row counts come from.

## 10. Where every number above came from

| probe | what it answers | how to re-run |
|---|---|---|
| `tools\mkbeta.py` | the 93 gates, all measurements behind them. Runs green from inside this folder: the probe JSON it needs is read from `evidence\` here. `--deliver` from a shipped copy refuses without `--force`, because its `--dest` and `--docs` defaults point at the build workspace | `py tools\mkbeta.py --gate` |
| `tools\probes\faborigin.py` | where a fab package was plotted from | `py ... --shipped DIR --a B1 --b B2 --c B3 --json OUT` |
| `tools\probes\relgate.py` | what a release's own declaration says about a DRC report | `py ... --release hw\release.py --label NAME REPORT...` |
| `tools\probes\relclean.py` | whether a release tree still hashes as its install manifest says; the roots it reads are constants at the top of the file, so moving a tree means editing them | `py tools\probes\relclean.py [--only hw/]` |
| `tools\probes\pads.py` | hole census from `pcbnew`, both directions | KiCad's python, board + PTH.drl |
| `tools\probes\boardcensus.py` | which board file is which, by content | `py ... ROOT` |
| `tools\probes\pcbcmp.py` | do two boards have the same copper, **layer included**; layer moves reported apart | `py ... A.kicad_pcb B.kicad_pcb` |
| `tools\probes\crosschk.py` | same-layer different-net shorts in a board's own geometry, and which layer a named net's run is on | `py ... --all BOARD...` / `py ... --layer-of /RXD0_M BOARD...` |
| `tools\probes\segsame.py` | the track-level symmetric difference between **two** boards, layer included | `py ... A.kicad_pcb B.kicad_pcb --nets /RXD0_M /PB7 /PB9` |
| `tools\probes\layerchk.py` | which **plotted gerber layer** drew a given run, parsed from coordinates | `py ... --board B --gbr GBL --gbr G2 --debug 2` |
| `tools\probes\refillsrc.py` | is a DRC row a stale saved zone fill or copper: refill on a scratch copy, optionally save | `py ... [--refill-zones] [--save] [--json OUT] BOARD` |
| `tools\probes\uuidlayer.py` | which layer **the object a DRC row blames** is on, matched by UUID alone across boards | `py ... UUID BOARD...` |
| `tools\probes\padnet.py` | is **one named pad** connected: its net, its absolute position through its footprint, the nearest copper on that net | `py ... U4 21 BOARD...` |
| `tools\probes\jsonsame.py` | do two probe runs agree once the fields you name are dropped - what "the re-run changed nothing but paths" has to be checked with | `py ... A.json B.json --drop report --drop shipped` |
| `tools\probes\manifestcheck.py` | does this folder still hash as its own `manifest.json` says: changed, absent, unlisted | `py tools\probes\manifestcheck.py manifest.json` |
| `tools\probes\whoholds.py` | **which process has this file open**: the name behind "close the program holding it", which is what a refused `--deliver` needs | `py tools\probes\whoholds.py FILE [--wait 20]` |
| `tools\probes\gerbcmp.py`, `faces.py`, `viafind.py`, `vianet.py`, `drillsrc.py`, `mknetdiff.py`, `provenance.py` | silk events, fonts, vias, nets, stub provenance | each takes a path |

`relgate.py` and `relclean.py` take the release as an argument, so the answers about Rev 1.0
can be re-derived anywhere the release exists; neither is tied to this folder.
`crosschk.py` and `mkbeta.py` count the shorts with two separate parsers and agree on the same
two coordinates; `pcbcmp.py` is the corrected tool whose earlier version missed the layer, and
it is shipped so the correction can be re-run rather than trusted.

`evidence\` holds the raw reports: the Konnect DRC and ERC reports for this head, the two Konnect
DRC reports of 2026-12-17 that §9 rests on (`released-board-konnect-drc.json` for the 155 / 7 and
`beta-head-konnect-drc-recheck.json` for the same-day re-run of this head), the netlist diff, both
hole reconciliations, `fab-origin.json`, `release-debt-gate.json`,
`release-zone-fill-refillsrc.json` (155 / 7 as saved against 150 / 2 refilled on the released
board), and the release's board file as
`REFERENCE-Rev1.0-hw-board-file-16c246d71c91.kicad_pcb`.

## Still yours to decide

Two rulings came on 2026-12-17 and are recorded rather than re-argued, because both are about
files this package does not write. Item 1, the `DECLARED` entry: yours, and you have closed it.
The `p13.py` literals in the Rev 1.0 truth pack: left as they are, for later. What I can tell a
reader of §3 is what the bytes in this tree said when the gate ran on 2026-12-17, since §3 graded
them: `162_SD\RMII_SD_Rev1\hw\release.py` is still `a34668d6d9e2` (mtime 2026-12-12 05:33), its
`DECLARED` still contains the `/TD_P` entry, and `relclean.py --only hw/` still reports 52 of 52
release files identical to the install manifest. Those are one fact twice - your edit is not in the
read-only release - so if it lives in your generator input, as it should, §3's rows describe the
copy above and nothing needs to change here.

1. ~~Delete `U4/21 /TD_P` from `DECLARED` in `hw\release.py` (§3).~~ **Yours, closed.** It was on
   this list because the module's docstring says closing debt "is never a failure" while `gate()`
   still refuses a board with nothing open, so any board as good as this head is refused until the
   declaration is edited. Nothing about the copper waits on it: on this head the pad is connected,
   a `/TD_P` track on `F.Cu` ending on it at (10.13, 25.6191) at 0.0000 mm, and the board's own
   DRC reports 0 unrouted (`tools\probes\padnet.py U4 21 H7_RMII_CORE_Rev1.kicad_pcb`). The same
   0.0000 mm holds on your `a735f8e08498`, on its predecessor `cd404348a1c4` and on the Rev 1.0
   board file `16c246d71c91`, so on those four the declaration called a connected pad open.
   It is not wrong everywhere: on the rebuild board `607410de15c0` the nearest `/TD_P` endpoint is
   **4.6507 mm** away, that net carries 6 segments and 1 via against this head's 14 and 2, and its
   own DRC report is the one §3 grades as 1 unrouted with `/TD_P` still open. The declaration is
   true of that board and stale of this head.
2. Fix the board file in `hw\` (§1) at their source: move the `/RXD0_M` run from B.Cu back to
   In2.Cu to clear the 2 shorts, then refill zones **and save** to clear the 5 stale-fill rows.
   Either half alone leaves the other half's rows. Then make `hw\release.py` grade the board it
   ships rather than only the reports beside it - a report-only gate passed the release that
   was shipped with two shorts in its copper.
3. Decide what to do about boards already produced from the Rev 1.0 fab package: §2 lists the
   three plated holes they would be missing and the one hole they would have that no net wants.
4. Check the board editor's text-face default before saving this head again (§6). That default,
   not the generator, is what put 219 face declarations on the board; the ERC row count is the
   tripwire for new stranded wires.
5. Retire or refresh `RMII_SD_Rev1_FIX\FinalPCB\released-board\` (§7), which pairs the Rev 1.1
   board with the Rev 1.0 schematic. Until then the pack calls two different designs Rev 1.1,
   which is how the fab package came to be attributed to the wrong board in the first place.
