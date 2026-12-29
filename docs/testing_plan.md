# ocr-render-verify — Testing Plan

**Created:** June 2026
**Last updated:** July 2026, v0.16.5 — plan renumbered per decision D-032. One forward
noun ("Step"), flat numbering 1..14 with sub-steps as N.N. The "Phase"/`P-N` scheme from
the v0.16.2 revision (D-027) is retired and mapped into Steps 1-9; completed Stages 0-5
and D-A are frozen under their original names and are NOT renumbered; the pipeline's
internal `[1]`-`[10]` comment numbering is retired in favour of names. See the
"Old → new mapping" section below, which is permanent — roughly 105 references to the old
scheme exist across docs/ and the sealed reports under research/reports/ use it
throughout.
**Scope:** The complete sequence of testing stages for the ocr-render-verify library, and the specific
acceptance criteria (a Pytest criterion and a Dev visual criterion) that define what "done"
means for each stage. This file preserves the plan as originally written. It does not track
live completion status — that is `status.md`'s job, specifically the "Testing plan stages"
table there. This file answers "what does Stage 6.2 require to count as complete?";
`status.md` answers "is Stage 6.2 complete right now?"

---

## Why this file exists

Until June 2026, this plan existed only in conversation history — it had never been saved
as a file anywhere in the project. `docs/status.md` tracked the same stage names and a
COMPLETE/NOT STARTED status for each, but only as a brief summary; the original acceptance
criteria (what specifically must be true, for both an automated check and a human visual
check, before a stage counts as done) were not recoverable from any file. This file fixes
that gap.

---

## Numbering scheme (D-032, July 2026)

This plan uses **one** forward-looking noun: **Step**. Steps are numbered flat — 1, 2, 3 …
— with sub-steps as 1.1, 1.2, 1.3 where a step decomposes. The words "Phase" and the
`P-N` prefix are retired; the words "Stage" and `Stage N` are retired for all *future*
work and survive only as the frozen names of already-completed work (see the next
section).

Three rules that make this scheme work, and the reasons they exist:

1. **Completed work is never renumbered.** Stages 0 through 5 are complete. Their
   artifacts on disk carry those names — 34 files at the time of this revision, including
   `tests/integration/test_stage1.py`, `test_stage2.py`, `test_stage3.py`,
   `test_stage5.py`, `dev/stage3_extract.py`, `dev/stage3_crops.py`, and 26 files under
   `dev/results/` named `stage1_*`, `stage2_*`, `stage3_*`. Renaming them is itself a
   planned Step (Step 8, structural rename), so doing it now would do it twice. History
   keeps its name.
2. **The pipeline's internal steps are named, never numbered.** The code comments inside
   `reconstruct()` in `ocr_render_verify/__init__.py` historically labelled the pipeline `[1]` through
   `[10]`. That numbering is retired because it collides with this plan's Step numbers
   (the collision caused a real misunderstanding in the July 2026 design session, where
   "P-1" the phase and "step [1]" the pipeline stage were confused for each other), and
   because it is unstable: D-030 removes the line pass, which silently shifts every
   pipeline number after it. The pipeline stages are referred to by name instead — *the
   loader, the tbox pass, the orientation pass, the line pass, the hybrid pass, the GCC
   pass, the metrics pass*. Names survive deletion; numbers do not.
3. **Decision IDs (`D-0XX`) and limitation IDs (`L-0XX`) are untouched by this scheme.**
   They are append-only stable identifiers and are never renumbered. Note the historical
   collision this scheme removes: the old plan had documentation stages named `D-A` and
   `D-B`, which shared the `D-` prefix with decision IDs while meaning something entirely
   different.

---

## Completed stages — historical, closed

These are finished. They are recorded here under their original names because those names
are baked into 34 filenames on disk and roughly 105 references across `docs/`. They are
not renumbered, and no further work happens under these names. Step 8 (structural rename)
is where their filenames get cleaned up.

| Stage | Name | Outcome |
|---|---|---|
| 0 | tbox rename | COMPLETE — regression held: 220 words, exact IoU and canvas match |
| 0b | Font policy enforcement | COMPLETE — WEIGHTS absent; 20 bundled fonts verified; platform identity confirmed |
| 1 | Install and smoke test | COMPLETE — 9/9 integration tests; method map panel produced |
| D-A | Documentation foundation | COMPLETE — `docs/` written (README, project, glossary, architecture, decisions, limitations, status) |
| 2 | Synthetic document generation | COMPLETE — ground truth JSON validates; all variations present |
| 3 | Extraction and rasterization | COMPLETE — PyMuPDF 0.9919 agreement (see the criterion-drift note in the Verification log below, and limitation L-022); Tesseract 62% at 72 DPI rising to 84% at 150 DPI (knee) |
| 4 | Foundation unit tests | COMPLETE — 87 tests over `_imaging` and `_rendering` |
| 5 | Word inspector tool | COMPLETE — tool runs clean; five representative words inspected |

---

## The step plan

Each step has two independent acceptance criteria. **Pytest** is an automated, code-level
check. **Dev visual** is a human-reviewed visual artifact — some steps require one, some
require both, a few (where no meaningful visual exists) require neither.

Steps 1 through 6 replace what decision D-027 called "Phase P-1" (reconstruction review).
That phase was defined as covering the reconstruction methods only; in practice the review
was run as a walk through the whole pipeline beginning with document loading, which is
wider than D-027's text. Steps 1 through 6 record the wider scope explicitly rather than
leaving the plan and the practice disagreeing.

| Step | Name | Pytest | Dev visual |
|---|---|---|---|
| **1** | Loading and input contract | Schema validation accepts a conforming file and raises on a malformed one; loader drops all non-contract keys; caller's input dicts are unmodified after `reconstruct()` returns; each of the three adapters produces a conforming file | Adapter output overlaid on the source for one document per adapter |
| **2** | tbox pass | Within 2px of PDF ground truth | Tight-bbox panel for ten words |
| **3** | Orientation pass | All four orientations correct | One word per orientation |
| **4** | Reconstruction methods | Per sub-step below | Per sub-step below |
| 4.1 | Line-pass removal (D-030) | Full suite green after removal; `WordResult.weight` / `.line_idx` resolved or removed | Method map before and after |
| 4.2 | GPA | Run positions within 2px | Segmentation panel for three words |
| 4.3 | GPA_BL | Baseline within 2px | Baseline panel for two words |
| 4.4 | NMw | Convergence criterion (restate in SD terms at Step 9) | Panel for an NMw-winning word |
| 4.5 | NM | Convergence criterion (restate in SD terms at Step 9) | Panel for an NM-winning word |
| **5** | SD metric and quantity retention | SD metric (D-023) implemented as the single internal representation, IoU derived as 1−S−D at presentation only; union and source ink retained (D-024, resolves L-016); regression against the 220-word baseline is bit-identical since the reject rule is unchanged; resolves L-018 (the selecting metric and the reported metric unified) | None |
| **6** | Winner rule | Per sub-step below | Per sub-step below |
| 6.1 | Disagreement experiment | Dev-side re-ranking script over cached results, **zero library changes**; all contenders run over the full available word set; agreement cases skipped | Every disagreement case adjudicated — source crop beside each candidate rendering |
| 6.2 | Adoption | Adopted rule implemented; regression re-run and any baseline shift recorded | Method map after adoption |
| **7** | GCC redesign | Redesigned GCC re-validated on the canonical LLG/LLC case, or its successor criterion recorded in `decisions.md` | Confusability panel for the LLG/LLC case |
| **8** | Structural rename | Rename complete; verification grep is **case-insensitive** (per the D-019 correction lesson); full suite green. Includes the 34 stage-numbered filenames listed in the Numbering scheme section above, and the AMBIGUOUS-vocabulary question if it is ever reopened | None |
| **9** | T_pass and metric finalization | T_pass placed with plateau margin wider than known numerical noise; result-invariance verified by a dual-path run with zero verdict disagreements. All acceptance criteria in Step 10 restated in SD vocabulary here — they are currently written in pre-D-023 terms | Plateau plot |
| **10** | Component validation | Per sub-step below | Per sub-step below |
| 10.1 | Background detection | 100% polarity accuracy. Note: resolve L-020 first — `dark_bg_mask` is currently allocated and never populated | Panel for six words |
| 10.2 | tbox computation | Within 2px of PDF ground truth | Panel for ten words |
| 10.3 | Line grouping | **Void if D-030 executes** — line grouping is removed at Step 4.1 | — |
| 10.4 | Orientation detection | All four orientations correct. Note: L-023 — the consensus vote violates D-028 and is expected to change | One word per orientation |
| 10.5 | GPA segmentation | Run positions within 2px | Panel for three words |
| 10.6 | GPA_BL baseline | Baseline within 2px | Panel for two words |
| 10.7 | NMw convergence | "IoU improvement > 0.01" — pre-D-023 vocabulary, restated at Step 9 | Panel for NMw-winning word |
| 10.8 | GCC detection | Corrupted word flagged in ≥12 of 20 fonts | Panel for corrupted word |
| 10.9 | GCC false positives | ≤2 across full document | Panel for three clean confusable words |
| 10.10 | Font pool coverage | None | 20-font rendering grid |
| **11** | DPI analysis | 300 DPI regression; 72 DPI sensitivity. Default DPI is 300 and user-selectable (D-037) | Inspector at each DPI for three words |
| **12** | Algorithm review | Stress-case winners; `triple_reject_threshold` guard | Inspector panels for all stress words |
| **13** | `docs/algorithms.md` | None | AI query verification of `algorithms.md`. Waits for Step 12 so failure cases are empirically confirmed rather than speculative |
| **14** | Source-2 continuity | Zero deviation from baseline | LLG inspector — 18/20 GCC confirmed |

**Corpus generation (D-026) runs in parallel** on Kian's side and is not a Step. Step 9
consumes its output.

**`docs/status.md` is updated at the close of every Step.** This is a standing discipline,
not a Step. When a Step completes, `status.md` is the first file touched before moving on.
It carries the authoritative current status of every Step; this file carries the plan.

---

## Old → new mapping

Roughly 105 references to the old scheme exist across `docs/`, and the sealed historical
reports under `research/reports/` use it throughout. This table exists so those references
stay resolvable. It is permanent — do not delete it when the old references are eventually
cleaned up.

| Old identifier | New identifier |
|---|---|
| Stage 0, 0b, 1, 2, 3, 4, 5 | unchanged — completed, frozen (see "Completed stages") |
| Stage D-A | unchanged — completed, frozen |
| Phase P-1 (reconstruction review) | Steps 1–6 — scope widened; D-027 covered the reconstruction methods only, the walk in practice began at document loading |
| Phase P-2 (GCC redesign) | Step 7 |
| Phase P-3 (structural file rename) | Step 8 |
| Phase P-4 (T_pass and metric finalization) | Step 9 |
| Stage 6.1 … 6.10 | Step 10.1 … 10.10 |
| Stage 7 (DPI analysis) | Step 11 |
| Stage 8 (algorithm review) | Step 12 |
| Stage D-B (`algorithms.md`) | Step 13 |
| Stage 9 (source-2 continuity) | Step 14 |
| Pipeline steps `[1]`–`[10]` in `reconstruct()` | retired — the pipeline is referred to by name: the loader, the tbox pass, the orientation pass, the line pass, the hybrid pass, the GCC pass, the metrics pass |

D-027's dependency logic is preserved exactly: reconstruction settles (Steps 1–6) before
the GCC redesign (Step 7), before the rename (Step 8), before T_pass (Step 9), before
validation (Step 10 onward).

---

## Verification log

Entries here record specific instances where a stage's stated acceptance criteria were
independently checked against what actually exists, beyond the routine pytest run that
produced the COMPLETE marking in `status.md`. This section exists because two early dev
visual criteria (Stage 1 and Stage D-A) had no recorded confirmation anywhere, which is what
prompted this file's creation in the first place.

**Stage 1 dev visual — confirmed June 2026.** Criterion: "Method map panel — all 220 words
have coloured boxes." `dev/results/stage1_method_map.png` exists (generated before the
Stage 3–5 work in this session). Visually confirmed: every word on `source-2.png` (title,
body paragraphs, table, regulatory section, footer, address block, and the rotated
left-margin text) has a coloured bounding box, with a method legend (GPA/GPA_BL/NM/NMw)
in the bottom-left corner. Cross-checked against the underlying data in
`dev/results/replay_output.json`: exactly 220 words, method distribution
GPA=138, NM=37, NMw=42, GPA_BL=3 — summing to 220 and matching the Linux baseline recorded
in `status.md`. Criterion met.

**Stage D-A dev visual — performed June 2026 (later than the stage itself).** Criterion:
"AI query verification of each file." No record of this check existed prior to June 2026.
Performed retroactively: each of the seven `docs/` files existing at the time
(`README.md`, `project.md`, `glossary.md`, `architecture.md`, `decisions.md`,
`limitations.md`, `status.md`) was checked specifically for the failure modes
`docs/README.md` itself warns against — cross-file dependency phrases ("as discussed",
"see architecture.md" used as a substitute for content rather than a pointer to more
detail), and acronyms used without local resolution. Found and fixed four genuine
self-containment gaps, all involving GCC (Glyph Confusability Check):
`architecture.md` used GCC, GPA, GPA_BL, NM, NMw, and SDCP throughout without ever
expanding any of them — fixed by adding a short acronym key after the module tree.
`decisions.md` used GCC ten or more times across D-004/D-014/D-015/D-016 without
expanding it anywhere in the file — fixed by expanding at first use in D-004.
`glossary.md` itself had a forward-reference problem introduced earlier the same session:
the "Display rotation (word inspector)" entry under Core Concepts used "GCC votes" before
the file's own GCC definition, which sits later under Algorithms and Methods — fixed
in place. `limitations.md` had a bare "## GCC limitations" section header, inconsistent
with `status.md`'s "## GCC (Glyph Confusability Check)" pattern — fixed for consistency.

A narrower judgement call, not acted on: `GPA`, `NMw`, `GPA_BL`, `SDCP`, and `RRS` are
also used without local expansion in `decisions.md` and `limitations.md`. These were not
changed, because every one of them already has a complete, correctly-placed definition in
`glossary.md`'s "Algorithms and methods" section, and these particular acronyms function
throughout the project (including in `project.md` and `status.md`, the two files an AI
reader is likeliest to start from) as established shorthand rather than rare jargon. GCC was
treated differently because, unlike the others, it had zero expansion anywhere in two entire
files despite heavy use, including inside the one decision (D-014) that is specifically
about GCC's own configuration. If stricter treatment is wanted — expanding every algorithm
acronym at first use in every file, with no exceptions — that is a deliberate, larger
editing pass that has not been done and should be discussed before being applied broadly.

**Stage 3 acceptance-criterion drift — recorded July 2026, not corrected.** The stage
table above states Stage 3's Pytest criterion as "PyMuPDF perfect match". The actual
assertion in `tests/integration/test_stage3.py` (`test_pymupdf_text_agreement`) is
`assert rate >= 0.95`, documented in that file as "PyMuPDF reading its own generated PDF
achieves ≥ 95% text agreement." The recorded result is 0.9919
(`dev/results/stage3_comparison.json`), and `status.md` marks Stage 3 COMPLETE. So the
criterion was relaxed from *perfect* to *95%* somewhere between this plan and the test
code, with no record in `docs/decisions.md`. Stage 3 genuinely passes the weaker bar; the
plan still advertises the stronger one. This entry records the discrepancy rather than
resolving it — the correct value of the criterion is a live question, because PyMuPDF is
the ground-truth oracle for the entire corpus (D-026) and it demonstrably does not
achieve a perfect match even on a PDF this project generated (250 ground-truth words vs
253 extracted; see limitation L-022 in `docs/limitations.md`). Deciding whether the
criterion should be 0.95, some other number, or restated in terms that separate
segmentation error from text error is deferred to the corpus work.
