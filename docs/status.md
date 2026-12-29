# ocr-render-verify — Status Register

**Created:** June 2026
**Public release, December 2026 (v0.16.20):** the halted project was published with the
library renamed to ocr-render-verify, third-party documents and names removed, and the
tests moved to the synthetic page. No algorithm changed; `CHANGELOG.md` lists the
differences. Everything below is the register as it stood at the halt.
**Last updated:** July 2026, v0.16.19 — **FINAL ARCHIVED VERSION.** The halt evidence is
consolidated into `reasons_of_halt/` at the repository root: `project_halt.md` (moved from
docs/), `final_report.md` (Kian's per-image visual findings from the Syn_01 tbox analysis,
with his assessments of which defects are easy ocr-render-verify fixes and which are inherited
extractor-box problems), and evidence images `image_01`–`image_11`. No library code changed.
The v0.16.18 halt statement follows.

**v0.16.18** — **PROJECT HALTED (D-051).** By Kian's decision the
project is brought to an orderly stop and archived at this version. The halt is a resourcing
decision — the per-document-style cost of edge cases revealed by the Syn_01 analysis,
multiplied by the remaining roadmap, exceeds solo capacity — not a finding of technical
impossibility. The authoritative record is `reasons_of_halt/project_halt.md`: the rationale, the honest
technical reading of the Syn_01 evidence (fixable ocr-render-verify-side highlight-as-ink bug vs. engine
unreliability, which was the founding premise), the complete state inventory (what is
complete, what is mid-review, what was never started), what has enduring value, and the
restart blueprint for a 3–4 person team. All 203 unit tests pass at halt (corrected December
2026: 286 tests are collected: the 203 unit tests pass, and of the 83 integration tests 31 pass, 49 skip and 3 fail because their input files had been moved out (D-050); this sentence used to read "All 286 unit tests pass"). If you are reading
this to resume the project, go to `reasons_of_halt/project_halt.md` Section 6, step 1.

**v0.16.17** — storage policy locked (D-050): `dev/sample_corpus/`
removed (nine-tier scaffold superseded by the docx-master workflow); `tests/assets/` created
as the single frozen home for test inputs, with a README documenting the problem-driven
promotion rule (a working file is copied here only when it exposes a problem, then a test is
written against that copy, and the copy never changes); the whole `dev/source/` folder is now
git-ignored (delivered zips still include it). Engine focus is Tesseract for now — the
`syn_01` preset in `dev/tbox_overlay.py` switched to the tesseract adapter, since Syn_01.pdf
has no text layer. NEXT: the tbox pass itself — visual inspection of Syn_01 shows serious
tbox-detection problems to be diagnosed and fixed (Step 2 proper). No library code changed in
this delivery.

**v0.16.16** — `dev/source/` restructured to Kian's cleaned layout: a
master ground-truth Word doc (`SYNTHETIC OCR GROUND TRUTH.docx`, 120 pages) plus generated
per-sample pairs (`Syn_01.pdf` + `Syn_01.txt`, the born-digital PDF and its plain-text ground
truth), with the historical third-party regression images (source-2.png and sample-4.png,
two vendor certificates) moved into `dev/source/archive/`, which is now git-ignored as a folder. `test_doc_v1.*`
was dropped from source/ (regenerable via `dev/generate_test_doc.py`). Consequence, accepted:
the old asset-pinned integration tests (`test_stage1/2/3/5`) now miss their inputs and will
fail/skip; per decision they are left unmodified and will be rewritten later against a
dedicated frozen test-asset folder. `dev/tbox_overlay.py` presets updated to the new layout
(`syn_01`, `source2`, `sample4`).

Two findings from the first tbox run on Syn_01: (1) `Syn_01.pdf` has NO text layer — its text
was exported as ~1924 vector outline paths (no fonts, no images), so the PyMuPDF adapter
correctly returns 0 units; OCR via Tesseract on the rendered raster yields 322 units. This is
an export-pipeline issue in how the PDF was generated from the docx, not an ocr-render-verify defect. (2)
Tesseract on Syn_01 produced the corpus's first no-ink (magenta) tbox fallbacks — 2 units, both
a hallucinated `|` on white table-column gaps (1px-wide box, mean gray 255); ocr-render-verify's tbox pass
correctly detected no ink and flagged them. Both are correct ocr-render-verify behaviour surfacing input
quirks. Previously v0.16.15: consistency delivery (project.md version fix, sample-4 overlay).

**v0.16.14** — adapters made source-type-agnostic and `Unit` given a
background slot, both while the Step 2 (tbox pass) review continues. All three adapters
(Tesseract, PyMuPDF, EasyOCR) now accept both image and PDF sources through a shared
`ocr_render_verify/adapters/load_raster` helper that rasterises a PDF page via PyMuPDF when needed
(D-048); the OCR adapters recognise either input and PyMuPDF reads a PDF text layer and rejects
images with a clear message. Image-input behaviour is byte-identical to before, so the source-2
baseline (220 units) is unchanged. `Unit` gained a storage-only `dark_background` working-state
field (`Optional[bool]`, D-049), parallel to `tbox`/`orientation_deg` and excluded from
`to_dict()`; it is not yet populated by the running pipeline (that is Step 2 work). `dev/tbox_overlay.py`
now auto-renders a PDF source page (`--dpi`, `--page`) for both drawing and OCR, fixing the
earlier `PIL.UnidentifiedImageError` when a PDF was fed to the Tesseract adapter. All 286 tests
pass; verified PDF→Tesseract end to end (253 units) and source-2→Tesseract unchanged (220).
Previously v0.16.13: added dev tool `dev/tbox_overlay.py` and fixed version-discrepancy
housekeeping. Previously v0.16.12: three launch adapters complete, Step 1 COMPLETE (D-046, D-047).
**Scope:** Current state of every component. This file is replaced in-place at the close
of every work session. Git commit history preserves prior states.

Status values:
- **LOCKED** — algorithm, design, and implementation settled; safe to build on
- **COMPLETE** — a specific task or stage is done; will not be revisited
- **OPEN** — a question or task that must be resolved; blocking or non-blocking noted
- **PLANNED** — decision to do this exists; implementation not started
- **UNDECIDED** — under active consideration; no commitment either way
- **REMOVED** — was present, deliberately taken out; may or may not return

---

## Reconstruction algorithms

| Component | Status | Notes |
|---|---|---|
| NM line method (step [4]) | PLANNED REMOVAL | D-030, July 2026. Optimises (x_start, gaps) *between* units, which requires knowing units are words that compose into lines — violates D-028. Execution deferred to the point in P-1 that reaches it. Takes group_lines, weight_map, `WordResult.weight`, `WordResult.line_idx`, and the `line_method` parameter with it |
| GPA (Variant A) | LOCKED | Direct cp placement, global scale factor, no Nelder-Mead |
| GPA_BL | LOCKED | Baseline-row blob detection, same rendering as GPA |
| NMw | LOCKED | Per-word, all 20 bundled fonts, 1-parameter Nelder-Mead on x_start |
| SDCP | REMOVED | Removed in an earlier refactor (before an earlier rename); restoration pending distribution analysis |
| Hybrid pass ordering | LOCKED — framing only; all four methods open to change | GPA → GPA_BL → NMw; winner = highest IoU passing triple_reject_threshold. Note: the NM line result seeds the race ungated (L-019); comparison is strict `>` so ties favour earlier methods; NMw gets 20 font attempts to GPA's 1. GPA, GPA_BL, NMw and NM are all expected to be modified in P-1 (D-030) |
| triple_reject_threshold | LOCKED at 0.5 | Rejects S or D > 0.5 regardless of IoU; config key: hybrid.triple_reject_threshold |

---

## GCC (Glyph Confusability Check)

| Component | Status | Notes |
|---|---|---|
| GCC core algorithm | LOCKED | cp isolation + 20-font voting per confusable character |
| G/C group | LOCKED | Correctly detects LLG→LLC (18/20 fonts); tested empirically |
| 0/O group | LOCKED | Zero false positives confirmed on source-2 (0/20 fonts for digit 0 → O) |
| 1/l/I group | OPEN — fix planned | Systematic false positives due to font bundle; context filter needed (L-004) |
| All other single-char groups (33) | OPEN | Defined in gcc_config.yaml; not yet validated |
| Multi-character groups (12) | PLANNED | Defined in gcc_config.yaml; implementation not started (L-005) |
| GCC segmentation fallback | PLANNED | When cp fails, use GPA_BL baseline as fallback (L-006) |
| GCC context filter (1/l/I) | PLANNED | Restrict to {1,0} in digit-context words |
| group enable/disable toggle | PLANNED | Add enabled: true/false key to each group in gcc_config.yaml |

---

## Certification and metrics

| Component | Status | Notes |
|---|---|---|
| Two-class output (PASS/AMBIGUOUS) | LOCKED — framing | D-021, July 2026. FLAG removed; every AMBIGUOUS carries a reason. Supersedes the three-class design |
| Precision = 1.0 on PASS | LOCKED — constraint | Hard requirement; never relax. Vocabulary locked in D-021: recall is the single optimization objective |
| T_pass as fast-path routing gate | LOCKED — framing | D-022: routing decision, not verdict; nine required properties incl. the plateau/result-invariance property |
| T_pass operating value | OPEN — blocked by P-2 (GCC redesign) and corpus (L-001) | Cannot be finalized before GCC settles; corpus path now exists (D-026) |
| T_flag | REMOVED | Ceased to exist with FLAG (D-021); L-002 resolved as obsolete |
| SD metric (S, D) as internal representation | PLANNED — locked design, implementation in P-1 | D-023; IoU becomes presentation-only (derived 1−S−D); reject rule unchanged |
| Union + source ink retention | PLANNED — locked design, implementation in P-1 | D-024; third quantity class, never folded into S or D (L-016) |
| Winner-ranking rule | OPEN — decision method locked | D-025: dominance mandatory; scalar rule chosen by disagreement-driven visual experiment inside P-1; source-ink normalization (s,d) is a contender |
| rp r as winner metric | OPEN — promising | Correctly identifies LLC > LLG; unvalidated (L-003); may enter the D-025 experiment as a contender |
| RRS (Randomization Reliability Score) | UNDECIDED | Kian's explicit ruling July 2026: remains undecided until GCC and other functions fully redesigned (D-016, D-027) |
| 10 perturbation types | SHELVED — leaning toward removal | Old lock in report_organised_1.tex is void (D-027); final decision at same point as RRS |

---

## Ground-truth corpus

| Component | Status | Notes |
|---|---|---|
| Solution path | DEFINED | D-026 + docs/corpus.md: born-digital PDFs + txt, PyMuPDF truth, in-pipeline rasterization, Tesseract comparison |
| Folder skeleton (dev/sample_corpus/, 9 tiers) | COMPLETE | Tier READMEs written; .gitignore excludes content, keeps READMEs; private, PDFs + txt only, never rasters |
| Document generation | OPEN — on Kian's side, parallel to P-phases | Pharma-like, finance-like, and messy tiers; even a small first batch widens the D-025 sample |
| Extraction/labeling scripts | PLANNED | Implementation work, approval-gated, sequenced within P-phases |
| Corpus scope boundary | RECORDED | Born-digital only; calibration, not scan/skew realism (L-017) |

---

## Input contract and unit independence

| Component | Status | Notes |
|---|---|---|
| Unit-independence invariant | LOCKED | D-028. ocr-render-verify analyses each unit from its own bbox and pixels; never uses a non-overlapping bbox. Sole exception: overlapping bboxes (`resolve_bbox_overlaps`), which are coupled by construction. Reading pixels just outside a bbox (`detect_background`'s 1px border) is permitted — it reads the page, not other units |
| Granularity-blind contract (text + bbox) | LOCKED | D-029. Input is a text string (may contain spaces) and a bbox. ocr-render-verify does not know word vs line vs phrase, and never splits. Recall consequences belong to the caller |
| ocr-render-verify never splits a unit | LOCKED | D-029. Must not acquire line→word segmentation. A splitter would import a segmentation error model into a tool whose purpose is to have none |
| `granularity` parameter of `reconstruct()` | **REMOVED** v0.16.6 | D-038. Gone from `reconstruct()` signature, the ValueError guard, `ReconResult`, and `export.py` output. `pixel.py`'s `level` param (profile granularity) is a different concept and stays |
| Engine-agnosticism as a required property | LOCKED — unvalidated until 3 adapters exist | D-031. Any engine emitting text + bbox must work, no per-engine special-casing. Only ever exercised against Tesseract, so the property is asserted, not demonstrated |
| Does ocr-render-verify run engines? | LOCKED — no | D-034. Certification path consumes JSON only. ocr-render-verify may optionally run an engine as a *separate* step that writes a JSON file to disk; that file is then read back as input. The engine never feeds the evaluator in-memory |
| Input schema definition + validation | **BUILT** v0.16.8 | D-033/D-043. `ocr_render_verify/io.py::load_units` + `_ingest`; `ocr_render_verify/types.py::Unit` validates in its constructor. E-codes raise, A-codes → AMBIGUOUS. 78 tests |
| Read-only input | **ENFORCED** v0.16.8 | D-035. `Unit.text`/`bbox_norm` are properties with no setters; `bbox_norm` is a tuple. Verified end-to-end: a caller's 4-key dict returns with 4 keys |
| E/A/C code registry | **BUILT — expand as work continues** | D-043. `ocr_render_verify/codes.py`. E1-E7, A1-A11 (A8 permanently reserved, never emitted), C-codes empty until Steps 4-7. **Never renumber, never reuse a retired number.** Every new abstention path anywhere in the library appends a code here in the same change |
| **SHIM — `units = [u.to_dict() for u in live_units]`** | **DELETE AT STEP 6** | D-042. Scaffolding. 81 dict sites remain: orientation.py 30 (Step 3), __init__.py 26 (Steps 5-6), tight_bbox.py 8 (Step 2), nm.py 6 (Step 4.1), pixel.py 6 (Step 5), visualise.py 3, line_grouping.py 2 (dies with D-030). Shim is deleted when the last module takes `Unit` directly |
| `WordResult.verdict` | **DOES NOT EXIST** | D-043. The certifier's per-word result object has metrics and no certification on it. A-codes reach `ReconResult.all_units` but not `WordResult`. Step 6 |
| `_normalise_units()`, `extractor`, `_SUPPORTED_EXTRACTORS`, `model` | **REMOVED** v0.16.6 | D-038. The `_SUPPORTED_EXTRACTORS` allowlist crashed on `extractor='easyocr'` — a live contradiction with D-031, now gone. `model` was hardcoded 5, a pre-ocr-render-verify fossil. `_normalise_units`'s `list(units)` shallow copy was load-bearing and preserved as `units = list(units)` |
| `conf`, `region`, `block_num` (JSON keys) | **DROPPED** v0.16.8 | D-038. The loader is the removal: `Unit.from_raw` reads exactly two keys, so every other key is inert |
| Launch adapters | **3 of 3 BUILT** v0.16.12 | D-046. `ocr_render_verify/adapters/`. **Tesseract** — verified on source-2 (220 word units, matches committed baseline). **PyMuPDF** — verified on test_doc_v1.pdf (253 units, the L-022 floor; one A9 at y1=1.003116). **EasyOCR** — verified on source-2 (**47 phrase/line units**, all load clean; granularity-blind contract held with zero special-casing; found the engine cannot read the vertical sidebar — D-047). Engines are optional extras, imported lazily; `import ocr_render_verify` pulls in no engine. Kian's local needs Python 3.12 for EasyOCR; sandbox-verified until then |
| Text orientation scope | LOCKED — horizontal/vertical only | D-045. Skew is out of scope; de-skewing is the caller's responsibility upstream. On an unskewed page a quad is already axis-aligned, so EasyOCR's quad-flatten is lossless for in-scope input |
| Four-point polygons (quads) | DEFERRED | D-033. Adapter flattens quad → axis-aligned bbox. Exact for unskewed text; inflates ~2.2× at 5°, 4.4× at 15°, 6.8× at 30°. Kian: needs rotating the text, but rp/cp only make sense horizontal/vertical. Visual example wanted before deciding |
| Source file + DPI | LOCKED — not built | D-037. Source is a separate file (image, PDF, other). DPI user-selectable, default 300. `reconstruct()` currently does `Image.open()` — a PDF will not open through that path |
| Empty text / empty bbox | LOCKED — not built | D-036. → AMBIGUOUS with a reason. Structurally unreadable → raise at load. Open edge: `x0 > x1` (malformed, not empty) — not ruled |
| Verdict class names | LOCKED | D-040. PASS / AMBIGUOUS. ABSTAIN proposed and declined. If ever reopened it belongs in Step 8 |
| Recall at line vs word granularity | UNKNOWN — open empirical question | L-024. No data; effects push both ways; unanswerable until GCC (Step 7) and T_pass (Step 9) are final. Not a defect under D-029 |

---

## Pipeline and infrastructure

| Component | Status | Notes |
|---|---|---|
| Library name: ocr-render-verify | LOCKED | Package name: ocr_render_verify; internal code uses ocr_render_verify.* |
| tbox naming (was tight_bbox_norm) | COMPLETE | Renamed in Stage 0; 60 occurrences replaced |
| Bundled fonts only (no system fallback) | COMPLETE | Stage 0b; WEIGHTS removed; verify_fonts() added |
| Architecture restructure | COMPLETE | Four-layer modular structure; no sibling imports |
| rgb_to_mask in _imaging.py | COMPLETE | Moved from metrics/pixel.py; correct architectural location |
| pyproject.toml pytest config | COMPLETE | -p no:logfire, -p no:loguru; filterwarnings |
| pip install -e . | COMPLETE | Installs cleanly; public API accessible |
| granularity='region' removed | COMPLETE | 'word' is now the only valid value; 'character' planned; raises ValueError for anything else (D-020) |
| sort_words.py modernised | COMPLETE | Full rewrite: --doc presets, loads pre-computed JSON, fixed all stale imports and API names, NM-only reconstruction, no live Tesseract |
| CHANGELOG.md created | COMPLETE | Repo-root file; one entry per version newest-first; updated with every delivery |
| Working agreement adopted | COMPLETE | Lives in Project Knowledge; 7 rules covering handoff, approval, brainstorming, zip delivery, docs discipline, test token budget, versioning |

---

## Plan progress

Numbering follows D-032 (July 2026): one forward noun, **Step**, flat 1..14 with sub-steps
as N.N. Completed work keeps its original "Stage" names permanently and is never
renumbered. Full old→new mapping lives in `testing_plan.md`.

### Completed stages — frozen, historical

| Stage | Status | Notes |
|---|---|---|
| Stage 0 — tbox rename | COMPLETE | Regression: 220 words, exact IoU and canvas |
| Stage 0b — Font policy | COMPLETE — **vindicated** v0.16.9 | Regression: 220 words; 2 'a' words changed (known — now Step 10.4). The apparent cross-platform render divergence later blamed on this work was **not** a font problem: it was a missing `encoding='utf-8'` in `dev/replay.py`. The bundled 20-font pool does deliver render identity. See L-025 |
| Stage 1 — Smoke test | COMPLETE | 9/9 pytest on Linux and Windows; dev visual confirmed June 2026 |
| Stage D-A — Documentation foundation | COMPLETE | All 6 files written (algorithms.md deferred to what is now Step 13); AI query verification June 2026 |
| Stage 2 — Synthetic document | COMPLETE | 250 words; 31/31 pytest; PDF + JSON in dev/source/ |
| Stage 3 — Extraction and rasterization | COMPLETE | PyMuPDF 0.9919 (see L-022 — this is an error floor, not exactness; and see the criterion-drift note in testing_plan.md's verification log); Tesseract 62%@72→84%@150 DPI (knee); 18/18 pytest |
| Stage 4 — Foundation unit tests | COMPLETE | 87/87 pytest: 56 in test_imaging.py, 31 in test_rendering.py. Kept untouched through the redesign per D-039 |

**Test suite: 269 passing, 0 skipping (v0.16.10).** Was 154 with 9 skipping at v0.16.2. Remaining placeholder stubs, all for code scheduled to be rebuilt: `test_gpa.py`, `test_nm.py`, `test_optimizer.py`, `test_gcc.py`, `test_pixel.py`, `test_tight_bbox.py`, `test_orientation.py`, `test_line_grouping.py`, `test_matching.py`, `test_export.py`. Per D-039 these fill as each module settles, not before.
| Stage 5 — Word inspector tool | COMPLETE | 9/9 pytest. 7 panels. Known gap: no orientation-to-canonical rotation before reconstruction — L-015 |

### The step plan

| Step | Status | Notes |
|---|---|---|
| **1 — Loading and input contract** | **COMPLETE** v0.16.12 | Contract locked July 2026: D-033 (schema_version + units[{text, bbox_norm}], everything else dropped at the door), D-034 (JSON only; engines are adapters writing JSON; launch adapters Tesseract, PyMuPDF, EasyOCR), D-035 (read-only input; input format ≠ output format), D-036 (empty text/bbox → AMBIGUOUS; unreadable → raise), D-037 (source is a separate file; PDF; DPI user-selectable, default 300), D-038 removals done v0.16.6. **v0.16.8: `ocr_render_verify/codes.py` (E/A/C registry), `ocr_render_verify/types.py::Unit`, `ocr_render_verify/io.py` (`load_units`, `_ingest`), the shim, 78 new tests.** Baseline 0.651402 exact. `conf`/`region`/`block_num` now dropped by the loader. **Remaining in Step 1: the three adapters (Tesseract, PyMuPDF, EasyOCR).** Was not part of D-027's P-1 at all |
| **2 — tbox pass** | NOT STARTED | `resolve_bbox_overlaps` is the one sanctioned exception to the unit-independence invariant (D-028) — overlapping boxes are coupled by construction |
| **3 — Orientation pass** | NOT STARTED | L-023: the Pass 2 consensus vote violates D-028 and is expected to change. Removal is not free — the vote is currently the only mechanism resolving 0° vs 180°. Candidate replacement: test all four orientations per unit (~4× renders, fully independent). Also carries the deferred 0/180 and 90/270 fix noted in recon_config.yaml, and L-008 (isolated single-letter words) |
| **4 — Reconstruction methods** | NOT STARTED | 4.1 line-pass removal (D-030), 4.2 GPA, 4.3 GPA_BL, 4.4 NMw, 4.5 NM. All four methods open to modification. 4.1 also resolves L-019 (the ungated incumbent) |
| **5 — SD metric + quantity retention** | NOT STARTED | D-023 (SD internal, IoU derived at presentation), D-024 (retain union and source ink — resolves L-016). Resolves L-018 (unify the selecting metric and the reported metric). Regression must be bit-identical against the 220-word baseline: reject rule unchanged |
| **6 — Winner rule** | NOT STARTED | 6.1 disagreement experiment (D-025) — dev-side re-ranking over cached results, zero library changes; 6.2 adoption. Note: maximising IoU is *exactly* minimising S+D (L1), since IoU = 1−S−D, so the current rule needs no separate implementation and L2/L∞ are drop-in swaps on the same pair |
| **7 — GCC redesign** | NOT STARTED | Kian's font-reliance idea, undisclosed. Was Phase P-2 |
| **8 — Structural rename** | NOT STARTED | Deliberately after Step 7 to avoid doing it twice. Includes the 34 stage-numbered filenames (D-032). Verification grep must be case-insensitive (D-019 lesson). Was Phase P-3 |
| **9 — T_pass + metric finalization** | NOT STARTED | Needs settled GCC + corpus data. Also where Step 10's pre-D-023 acceptance criteria get restated in SD vocabulary. Was Phase P-4 |
| **10 — Component validation** | NOT STARTED | 10.1 background detection (resolve L-020 first — dark_bg_mask is allocated and never populated), 10.2 tbox, 10.3 line grouping (**void if D-030 executes**), 10.4 orientation, 10.5 GPA, 10.6 GPA_BL, 10.7 NMw, 10.8 GCC detection, 10.9 GCC false positives, 10.10 font pool. Was Stages 6.1–6.10 |
| **11 — DPI analysis** | NOT STARTED | Default 300, user-selectable (D-037). Was Stage 7 |
| **12 — Algorithm review** | NOT STARTED | Stress-case words; rp r investigation. Was Stage 8 |
| **13 — algorithms.md** | NOT STARTED | Waits for Step 12. Was Stage D-B |
| **14 — Source-2 continuity** | NOT STARTED | Was Stage 9 |


---

## Paper (IJDAR)

| Component | Status | Notes |
|---|---|---|
| Objective section | OPEN | Needs full rewrite to reflect certifier framing (D-001) |
| Methodology section | NOT STARTED | |
| Experiments section | NOT STARTED | Requires ground-truth corpus and Stage 8 |
| Results section | NOT STARTED | |
| GCC as paper contribution | PLANNED | Not yet in any draft |
| LLG/LLC case as central demonstration | PLANNED | The canonical finding; will anchor the results |

---

## Open questions requiring decisions

| Question | Blocking? | Notes |
|---|---|---|
| Does RRS appear in this paper? | No — deferred | Reaffirmed July 2026: decide after full GCC/function redesign (D-016, D-027) |
| Do the 10 perturbation types survive? | No — deferred | Shelved, leaning toward removal; same decision point as RRS (D-027) |
| Which winner-ranking rule? | No — method decided | Chosen empirically inside P-1 by the disagreement experiment (D-025) |
| What is the purpose-built font development timeline? | No — long-term | Required for L-011 but not for current paper |
| Should SDCP be restored to the hybrid loop? | No | Resolve after distribution analysis (L-007) |
| Which DPI should be the standard for synthetic document tests? | No | Answer after Stage 7; corpus rasterization (D-026) makes DPI a free variable |

---

## Baselines (source-2.png, post Stage 0b)

| Metric | Value | Notes |
|---|---|---|
| Page IoU | **0.651402 — every platform** | Corrected v0.16.9. This row previously read "0.6514 (Linux) / 0.6483 (Windows) — cross-platform float difference in 2 borderline words". **Both halves of that were false.** The 0.6483 was `dev/replay.py` reading its UTF-8 input through the Windows cp1252 locale codepage (`open()` with no `encoding=`), so a product name ending in `™` came to end in `â„¢` and ocr-render-verify reconstructed a different string. It was not float difference, and it affected 3 words, not 2. Fixed v0.16.9; see L-025 |
| Word count | 220 — every platform | |
| Method distribution | **GPA=138, GPA_BL=3, NM=37, NMw=42 — every platform** | Corrected v0.16.9. The "Windows: GPA=139, GPA_BL=2" figure was the same encoding bug |
| Canvas checksum | 124472 | Verified on Linux; expected identical elsewhere, not yet re-measured on Windows post-fix |
| GCC: LLG flagged | 18/20 fonts prefer C | Canonical test case; must remain true |
