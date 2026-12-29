# ocr-render-verify — Project Halt Record

**Created:** July 2026, at v0.16.18; moved to `reasons_of_halt/` with the evidence report at v0.16.19 (the final archived version)
**Status of the project: HALTED by decision of Kian Maleki, sole developer, July 2026.**
**Scope:** Why the project was halted, the exact state it was left in, an honest technical
assessment of what was found, and a blueprint for restarting it with a team. Written to be
fully self-contained: a reader — human or AI — with no access to any prior conversation
should be able to understand the project, the halt, and how to resume, from this document
plus the rest of `docs/`.

---

## 1. The decision

In July 2026, after the first analysis of a new synthetic ground-truth document (`Syn_01`),
Kian Maleki concluded that ocr-render-verify has grown beyond what one person can accomplish and halted
the project. The intent is preservation, not abandonment: everything — code, decisions,
limitations, observations, and this record — is archived so that the project can be
reinitiated if a team becomes available.

The halt is a **resourcing decision, not a technical impossibility finding**. Section 4
states this distinction precisely, because a future team should inherit an accurate account.

## 2. What ocr-render-verify is (context for a cold reader)

ocr-render-verify is a Python library that certifies OCR output conservatively. Given a source page
image and an engine's claimed extraction (words + bounding boxes, as schema-v1 JSON:
`{schema_version: 1, units: [{text, bbox_norm}]}`), it reconstructs what the page *should*
look like if the claims were true, compares against the actual pixels, and issues one of two
verdicts per unit: **PASS** (certified correct) or **AMBIGUOUS** (cannot certify — with a
numbered reason code). The central design commitment: **precision = 1.0 on the PASS class**
— a PASS must never be wrong; recall is the only optimization target; declaring everything
AMBIGUOUS is a valid, safe outcome.

The founding motivation is the LLC→LLG finding: an OCR engine substituted G for C, and
every word-level pixel metric (IoU, Surplus, Deficit, profile correlations) failed to flag
it. Only character-level analysis (GCC — Glyph Confusability Check) exposed it. The project's
core scientific claim is therefore a negative result with publication value: *word-level
pixel metrics cannot detect character substitution errors.*

## 3. The state at halt — v0.16.18

- **Version:** 0.16.18 (final archived delivery). Python 3.12. 286 tests are collected: the 203 unit tests pass, and of the 83 integration tests 31 pass, 49 skip and 3 fail because their input files had been moved out (D-050).
  *(Corrected in December 2026 after recounting on the v0.16.19 tree; this line used to read
  "286 unit tests passing".)*
- **Complete and working:**
  - **Step 1, the input contract:** loader (`ocr_render_verify/io.py`), `Unit` class with frozen claim
    fields + mutable working state (including the storage-only `dark_background` slot,
    D-049), E/A/C error-code registry (`ocr_render_verify/codes.py`, D-043), read-only input semantics.
  - **Three extraction adapters** (`ocr_render_verify/adapters/`): Tesseract, PyMuPDF, EasyOCR — all
    accepting both image and PDF sources through the shared `load_raster` helper (D-048),
    all lazy-importing their engines, all writing schema-v1 JSON to disk (D-034: the file on
    disk is the seam between extraction and certification).
  - **The tbox verification tool** (`dev/tbox_overlay.py`): runs adapter → loader → shim →
    tbox pass end to end and draws every extractor bbox against its computed tight box on
    the full page. This tool produced the evidence in Section 4.
- **In progress, halted mid-review:** Step 2, the tbox (tight bounding box) pass. The pass
  runs but has the defects documented below. The `detect_background` duplication
  (`ocr_render_verify/_imaging.py` vs `ocr_render_verify/preprocessing/tight_bbox.py`) is unreconciled. 81 legacy
  dict-access sites remain unmigrated to the `Unit` class (bridged by the D-042 `to_dict()`
  shim).
- **Not started:** GCC redesign (P-2), structural file rename (P-3), T_pass and metric
  finalization (P-4), Steps 3–14 of the flat plan, RRS (undecided entirely), the corpus
  (one sample generated), benchmarking against multi-engine voting.
- **Tests:** unit tests all pass. The old asset-pinned integration tests
  (`test_stage1/2/3/5`) reference moved/removed source files and fail/skip by accepted
  decision (D-050); they were to be rewritten against `tests/assets/`, which exists,
  documented, and empty.
- **Key artifacts:** `dev/source/` holds the ground-truth master
  (`SYNTHETIC OCR GROUND TRUTH.docx`, 120 pages), the first generated sample
  (`Syn_01.pdf` + `Syn_01.txt`), and `archive/` with the historical third-party regression
  documents. `dev/results/` holds the tbox overlays. The canonical historical baseline:
  source-2.png via Tesseract = 220 units, page IoU 0.651402.

## 4. The evidence that triggered the halt — and an honest reading of it

The first tbox run on `Syn_01` (a synthetic pharmaceutical quality document with highlighted
rows, colored section bars, sub/superscripts, and table layouts) surfaced four findings.
They must be kept distinct, because they have different causes and different implications.

**Finding 1 — tbox snaps to color highlights instead of glyphs (an ocr-render-verify bug, fixable).**
On green-highlighted rows, the tight box landed on the highlight rectangle, not the text ink
(measured ink fraction 0.80–0.82 inside the search region). Root cause: ocr-render-verify's grayscale
conversion is a plain RGB mean, so saturated green ((0,255,0)) maps to gray ≈ 85 — *dark*.
`detect_background` samples the crop border (white page → "light background"), and binarise
then classifies the entire highlight slab as ink. This is a defect in ocr-render-verify's imaging
pipeline, not in Tesseract, and is fixable (luminance-weighted or chroma-aware conversion,
or solid-fill detection with local re-thresholding).

**Finding 2 — the extraction engine's output is unreliable in ways that multiply work.**
On the same document Tesseract: misread highlighted text (`B27037-B |` → `62703728)`,
`Batch/Lot No.:` → `Batch/MotNoM`); missed an entire line (the yellow-on-dark-blue section
header produced zero units); and hallucinated four 1-pixel-wide `|` units on table column
gaps. Two of those hallucinated units sat next to real glyphs, and the tbox pass captured
the *neighbor's* ink — a wrong-element capture invisible to the no-ink check.

**Finding 3 — possible descender clipping.** The tbox search region is bounded by a fixed
`pad_px` beyond the extractor box; a glyph extending further (e.g. a descender under a
too-tight engine box) is clipped. Suspected on one unit; not confirmed.

**Finding 4 — page-level deficit is invisible to per-unit certification.** The missed
header line means ink exists on the page that no unit claims. Per-unit tbox cannot see this
by construction; only a page-level pass could.

**The honest reading.** Engine unreliability (Finding 2) is not a refutation of ocr-render-verify — it
is ocr-render-verify's founding premise; the certifier exists *because* engine output cannot be trusted,
and on Syn_01 it correctly refused or flagged much of what was wrong. What the findings
actually established is a **cost model**: every new document *style* (highlights, colored
bars, dense tables) generates a new family of edge cases across binarisation, background
detection, tbox growth, and degenerate-unit handling — each demanding root-cause diagnosis,
a fix, visual verification, and regression assets. Multiply that by the remaining roadmap
(GCC redesign, corpus of nine planned tiers, T_pass calibration on empirical ground truth,
benchmarking against multi-engine voting — the baseline any IJDAR reviewer will demand) and
the total exceeds one person's sustainable capacity. **That** is why the project halted:
scope, not impossibility.

## 5. What has enduring value (do not lose these)

1. **The negative result.** Word-level pixel metrics cannot detect character substitution
   (LLC→LLG: the error ranked 59th of 218 words by IoU; every word-level metric passed it).
   This is the motivating spine of any future paper and stands regardless of the halt.
2. **The GCC concept.** Character-level isolation via V-profile segmentation detected C vs G
   in 18/20 fonts where word metrics failed. The redesign (font-reliance idea) was never
   written down in docs — it exists only as Kian's undisclosed intention (P-2).
3. **The PASS/AMBIGUOUS framework** with precision = 1.0 as the contract, AMBIGUOUS as the
   safe harbor, and the E/A/C reason-code registry. The two-class design (FLAG removed:
   the tool cannot certify wrongness at the standard it certifies correctness) survived
   every stress test of this project.
4. **The decision and limitation registers** (`docs/decisions.md` D-001..D-051,
   `docs/limitations.md` L-001..L-026): append-only, self-contained, written for a reader
   with no other context. They are the project's institutional memory.
5. **The input contract and adapters**: a clean, tested seam (engine → JSON file → loader)
   that any future team can build on unchanged.
6. **Hard-won debugging lessons** recorded in docs: explicit binarisation polarity, explicit
   UTF-8 everywhere, visual confirmation before trusting IoU, componentwise dominance before
   winner-ranking, case-insensitive grep for renames.

## 6. If the project restarts: what it should look like

**Team shape (minimum viable, 3–4 people):**
- **Imaging/vision engineer** — owns binarisation, background/polarity, tbox, and the
  color-handling rework (Finding 1 is their first ticket).
- **OCR/document-analysis researcher** — owns GCC redesign, the confusability model, and the
  paper; must reconstruct P-2 from Kian's description since it was never documented.
- **Data engineer** — owns corpus generation from the docx master (120 pages of planned
  material exist), ground-truth tooling, and the benchmarking harness against multi-engine
  voting.
- **Kian (or a lead)** — owns the contract: precision = 1.0, the verdict semantics, the
  decision register, and final visual sign-off, which this project proved indispensable
  (metrics and visual quality diverged repeatedly).

**Sequencing for the first phase:**
1. Reproduce the archived state: unzip the final delivery, run the test suite (203 unit tests pass), run
   `dev/tbox_overlay.py --doc syn_01`, and confirm the Section 4 findings reproduce.
2. Fix Finding 1 (grayscale/chroma handling) — it is diagnosed, bounded, and unblocks all
   highlighted-document work. Promote the first files into `tests/assets/` per the
   problem-driven rule (D-050) and write the first regression tests there.
3. Decide the degenerate-unit policy: hallucinated/1-px units should likely become a tbox-
   stage abstention (the first C-codes in the registry).
4. Add a page-level deficit check (ink claimed by no unit) — Finding 4 shows per-unit
   certification alone is structurally blind to missed lines.
5. Rebuild integration tests against `tests/assets/` (replacing test_stage1/2/3/5), then
   resume the flat plan at Step 2 with the tbox pass, and only then the pre-Step-6 work
   (GCC redesign → rename → T_pass calibration) and the corpus/benchmark program.

**What to re-examine rather than assume:** the 20-font pool (sufficiency for GCC), the
fixed `pad_px` growth bound (Finding 3), the `mean > median` heritage anywhere in imaging,
and whether Tesseract remains the reference adapter or the corpus pivots to true
born-digital PDFs (PyMuPDF path) for controlled ground truth — note that `Syn_01.pdf` as
currently exported has **no text layer** (text outlined to vector curves), so the docx→PDF
export pipeline must be fixed before the born-digital path is usable.

## 7. Where everything lives

- **Final archive:** the delivered v0.16.19 zip — full project state.
- **`docs/`** — source of truth over any other memory: `project.md` (what/why),
  `architecture.md` (how, current to v0.16.14 code), `decisions.md` (D-001..D-051),
  `limitations.md` (L-001..L-026), `testing_plan.md` (the flat 14-step plan), `status.md`
  (state history, newest first), and `glossary.md` (all vocabulary).
- **`reasons_of_halt/`** — everything halt-related: this file, `final_report.md`, and the
  evidence images `image_01`–`image_11`.
- **`CHANGELOG.md`** — one entry per version, v0.1.x through v0.16.18.
- **Evidence for Section 4:** `reasons_of_halt/` — this folder: `final_report.md` (Kian's
  per-image visual findings) with the zoomed diagnostic crops `image_01`–`image_11`, plus
  the full-page overlay also at `dev/results/tbox_overlay_syn_01.png`.
- **Working documents:** `dev/source/` (git-ignored, shipped in zips).

*End of halt record. If you are a future contributor reading this: the project stopped in
good order, on purpose, with its claims intact and its defects honestly labeled. Start at
Section 6, step 1.*
