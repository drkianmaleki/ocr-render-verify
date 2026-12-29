# ocr-render-verify — Ground-Truth Corpus Design

**Created:** July 2026
**Scope:** Complete specification of the project's private ground-truth corpus: what it
is for, how documents are produced and delivered, how ground truth is derived, the
category scheme, the tier folder structure, storage rules, and recorded caveats.
**Update discipline:** Replace-in-place. This document always reflects the current
corpus design; git history preserves prior states. It will grow as tiers are populated
and as DPI/perturbation decisions are made.
**Authoritative decisions behind this design:** D-026 (corpus solution path), D-021
(two-class verdicts), D-024 (source ink / union), D-025 (winner-rule experiment) in
`docs/decisions.md`.

---

## Purpose

ocr-render-verify is a conservative binary OCR certifier: for each word extracted by an OCR engine
from a document image, it outputs PASS (the extracted text is certified correct; hard
constraint: precision on PASS = 1.0, zero false passes ever) or AMBIGUOUS (cannot
certify; always accompanied by the reason). Calibrating and validating this requires a
corpus of document images where the *true* text of every word is known in machine-
readable form — so that ocr-render-verify's verdicts can be checked against reality.

No such corpus existed for this project until July 2026; validation was manual, by
inspection. This corpus is the solution path. It serves, in order of need:

1. **The winner-rule experiment** — choosing the rule that ranks candidate
   reconstructions (decision method in D-025); needs many words, needs no labels beyond
   the true text.
2. **T_pass calibration** — placing the single fast-path threshold so that no incorrect
   word can clear it; needs a large labeled population of *misread* words to locate the
   boundary.
3. **Precision measurement** — the paper's experimental claims.

## What the corpus is NOT

It is **private**. It is a development and calibration instrument — the project's
internal tool — never published, never committed to any public repository, never
included in the distributed package. It has the same distribution status as
`dev/source/source-2.png`: local-only. Preemptive `.gitignore` entries exclude all
corpus content files (only the explanatory README.md files inside the folders are
tracked).

It is **born-digital only**. Documents are produced digitally and rasterized
in-pipeline. The corpus therefore solves the *calibration* problem (which words are
truly correct), not the *realism* problem (scans, skew, photographed pages, physical
noise). This scope boundary is recorded as limitation L-017 in `docs/limitations.md`.

---

## Deliverable per document: exactly two files

For every corpus document, Kian delivers:

1. **A born-digital text PDF.** Produced with any ordinary tool (word processor,
   LaTeX — no scripting). **Hard condition: the text layer must survive export.** The
   text must be stored as selectable text objects, not as an image of text. Export
   paths such as "print to PDF as image" or flattening destroy the layer silently and
   make the PDF useless for ground truth.
   **The five-second check:** open the PDF in any viewer and try to select and copy a
   word. Text selects → layer intact. Cursor draws a rectangle over a picture → reject
   the export path and re-export.
2. **A plain-text file (.txt)** of the intended textual content, in reading order, no
   coordinates. This is a redundancy cross-check, not the primary truth: PDF text
   layers have quiet quirks (ligatures fi/fl/ffi stored as single glyphs, hyphenation
   splits, unusual space encoding), and comparing the layer-extracted text against the
   intended text catches such quirks before they silently poison ground-truth labels.

**Never delivered, never stored: rasters.** PNGs are always produced in-pipeline from
the PDF (PyMuPDF rasterization at whatever DPI an experiment needs). This guarantees
exact coordinate alignment by construction — PDF coordinates map to raster pixels by
the single factor DPI/72 only when the raster comes from that exact PDF with no added
margins, cropping, or resampling — and it makes DPI a free experimental variable
(Stage 3 established the DPI-sensitivity context: Tesseract word agreement 62% at
72 DPI rising to 84% at 150 DPI on the synthetic document). Committed rasters would
also permanently bloat the project zip that travels between work sessions.

**Coordinates are never supplied by hand.** Word identities and bounding boxes are read
by PyMuPDF directly from the PDF's own text layer — this is not OCR; there is no
recognition step and therefore no *recognition* error model. It does **not** follow that
extraction is exact. Measured on this project's own Stage 3 run
(`dev/results/stage3_comparison.json`, PyMuPDF reading `dev/source/test_doc_v1.pdf`, a
PDF this project generated itself, at native DPI): 250 ground-truth words, **253 words
extracted**, 248 matched, 246 text-correct, agreement rate **0.9919**. Extracting three
words that do not exist is not recognition error — it is *segmentation* error, because
`get_text("words")` infers word boundaries from spacing heuristics and therefore splits
and merges. Other non-recognition failure modes: broken or absent ToUnicode CMaps in
subsetted fonts (glyphs render correctly but extract as wrong codepoints), ligatures
stored as single glyphs, hyphenation splits, unusual space encoding, text present in the
layer but invisible in the render, and text drawn as vector paths or images and so absent
from the layer entirely. This error floor is why the .txt cross-check above is
load-bearing rather than optional: an oracle that is 99.19% accurate cannot by itself
certify a claim of zero false passes, because "ocr-render-verify false-passed" and "the oracle was
wrong" are otherwise indistinguishable. Recorded as limitation L-022 in
`docs/limitations.md`. Tight bounding boxes (tboxes) are never needed from outside at
all: ocr-render-verify derives them from pixels itself.

---

## Ground-truth categories

Every region of every corpus document belongs to exactly one category. Because of the
tier rule below, category membership is decidable at *document* level — no per-region
coordinate labeling is ever required.

| # | Category | Ground truth | Correct ocr-render-verify verdict |
|---|---|---|---|
| 1 | Clean machine text | True reading known from text layer | PASS (when reconstruction supports it) |
| 2 | Occluded machine text (signature/stamp/overlap over printed text) | True reading known; pixels corrupted | AMBIGUOUS. If OCR reads it correctly anyway, PASS is defensible but the metric should be suspicious |
| 3 | Non-text elements (shapes, logos, rules, barcode-like blocks, signature images) | No true reading exists; any OCR output is hallucination | Always AMBIGUOUS. A PASS here is a precision failure |
| 4a | Handwriting-style *font*, typed digitally | In the text layer → truth known | Tests OCR-garbage-vs-known-text; verdict per evidence |
| 4b | Actual handwriting pasted as an *image* | No text layer → no truth | Same status as category 3: always AMBIGUOUS |

**Why the messy categories exist at all:** the precision = 1.0 promise is tested
hardest by garbage — confidently emitted OCR output from regions with no true text. A
corpus containing only clean text can never demonstrate that ocr-render-verify *refuses* garbage.
Categories 2–4 are the recall-vs-precision boundary made physical.

---

## Tier structure

**The tier rule (locked):** messy categories live on dedicated documents inside
dedicated tier folders — never freely mixed within a page. One tier, one kind of
stress. This keeps generation organized (one messy type at a time) and keeps labeling
free (category-by-document, not category-by-region).

Folders live under `dev/sample_corpus/`. Each tier folder contains its own README.md
stating what belongs in it, which ground-truth category its content maps to, and any
tier-specific generation notes. Current tiers:

| Folder | Contents | Category |
|---|---|---|
| `tier0_control/` | At least one utterly plain document — single common font, clean prose. The baseline anchor | 1 |
| `tier1_clean/` | Clean prose and domain-flavored content: pharma-like, finance-like; certificate boilerplate, product names, chemical names | 1 |
| `tier2_codes/` | Confusable-rich identifiers: lot/batch/serial codes, alphanumeric mixtures exercising GCC groups 0/O, 1/l/I, G/C, 5/S, 8/B, 2/Z, 6/G and multi-character rn/m, cl/d, vv/w, li/h; dates in multiple formats, quantities with units (mg/mL, µg, %, °C), concentrations, pH values | 1 |
| `tier3_typography/` | Font stress: fonts inside AND deliberately outside the 20-font rendering pool; serif/sans/monospace; bold/italic/underline; ALL CAPS and MixedCase; size extremes from footnote-tiny to heading-large (tiny text doubles as the small-union/small-source-ink population needed by the metric-resolution analysis, D-024); ligature-prone words (fi, fl, ffi); hyphenated line breaks; tight/loose letter-spacing | 1 |
| `tier4_layout/` | Layout stress: tables with ruled lines (lines adjacent to glyphs contaminate tboxes), multi-column blocks, dense vs sparse regions, rotated text (90°), checkboxes, form fields, labels-with-underscores, headers/footers, page numbers | 1 |
| `tier5_colored/` | Contrast and color stress: watermarks and background shading behind text, low-contrast text (gray on white, text on tint), colored text (exercises binarization polarity — a past bug site) | 1 |
| `tier6_occluded/` | Signature image over printed text; stamp over text; overlapping text blocks | 2 |
| `tier7_handwritten/` | Both handwriting forms, clearly separated within the tier: handwriting-style fonts (category 4a) and pasted handwriting images (category 4b) | 4a / 4b |
| `tier8_nontext/` | Shapes, logos, decorative rules, charts, barcode-like blocks, standalone signature images | 3 |

The tier list is extensible; adding a tier means adding a folder with its README and a
row here.

**Font caveat, restated because it is easy to violate silently:** if corpus documents
happen to use only fonts from ocr-render-verify's own 20-font rendering pool, reconstruction is
unrealistically easy and GCC's font-voting is tested on its home turf. Tier 3
deliberately includes out-of-pool fonts; other tiers should not avoid them either.

---

## Processing pipeline (once documents exist)

1. Verify the PDF text layer (select/copy check; automated check is trivial —
   PyMuPDF extraction returning zero words on a page that visibly has text is the
   failure signature).
2. Extract words + bboxes from the text layer with PyMuPDF (Stage 3 machinery,
   `dev/stage3_extract.py` lineage).
3. Cross-check extracted text against the delivered .txt; investigate any discrepancy
   before accepting labels (ligatures/hyphenation are the expected culprits).
4. Rasterize in-pipeline at the DPI the experiment needs.
5. Run Tesseract on the raster.
6. Compare Tesseract output word-by-word against the known truth → per-word label:
   correctly read / misread. The labeled set is the ground-truth corpus.

**Error-population lever:** clean synthetic rasters may under-produce OCR errors, and
the misread population is precisely what T_pass calibration needs. Levers, in order of
preference: low-DPI rasterization (natural errors); later and carefully, *input
perturbation* in its strict project sense — transformations applied to the source image
before extraction (blur, noise, downsampling). Input perturbation remains fully
distinct from *text corruption* (randomized alteration of extracted text, used only for
RRS) and from *RRS computation* itself; the three are never conflated.

---

## Status (July 2026)

Folder skeleton and READMEs exist. No documents delivered yet. Extraction/labeling
scripts not yet written (they are implementation work, gated on approval per the
working agreement, and sequenced within the phases defined in D-027). First useful
batch: even a handful of tier-1/tier-2 documents widens the winner-rule experiment's
sample beyond the current 220 words from a single document.
