# ocr-render-verify — Final Report: The Evidence Behind the Halt

**Created:** July 2026, v0.16.19 (the final archived version)
**Author of the visual findings:** Kian Maleki (sole developer), from direct visual
inspection of the zoomed diagnostic crops in this folder.
**Companion document:** `project_halt.md` in this same folder — the strategic halt record
(why the project stopped, full state inventory, restart blueprint). This report is the
evidence layer under that decision: what was actually seen, image by image.

---

## How to read this folder

All findings come from one experiment: the first tbox analysis of `Syn_01.pdf`
(`dev/source/`), a synthetic pharmaceutical quality document generated from the ground-truth
master docx. The pipeline exercised was real end to end: the Tesseract adapter OCR'd the
page rendered at 300 DPI and wrote schema-v1 JSON; the loader validated it into `Unit`
objects; the D-042 shim fed the tbox pass (`add_tight_bboxes` + `resolve_bbox_overlaps`);
and `dev/tbox_overlay.py` drew the results.

In every image:
- **orange rectangle** = the extractor's bounding box (`bbox_norm`, what Tesseract claimed)
- **cyan rectangle** = the tbox (ocr-render-verify's computed tight box)
- Crops are upscaled 6–8× with nearest-neighbour so pixel behaviour is visible.

Go and look at **image_01** first — the full-page overlay — to see where each crop sits.
Summary counts for the page: 322 units loaded, 132 tightened, 188 unchanged with ink
present, 2 no-ink fallbacks, 0 unresolved partial overlaps.

---

## Findings, image by image

### image_02 — `B27037-B |` on the green highlight

Go and look at **image_02**. Two defects are visible at once, of very different difficulty:

1. **The extractor bbox cuts through the vertical stroke of the leading `B`.** The orange
   box's left edge passes through the glyph itself, so part of the character was never
   inside the claimed region.
2. **The tbox totally ignores that vertical stroke and is confused by the green
   background.** The cyan box snapped to the green highlight rectangle rather than the
   glyph ink (measured ink fraction in the search region: 0.82 — the binariser counted the
   highlight itself as ink, because plain RGB-mean grayscale maps saturated green to
   gray ≈ 85, i.e. dark).

Kian's assessment: **the green-background fix is not difficult** (colour-aware grayscale /
highlight handling in ocr-render-verify's imaging), **but the vertical-stroke fix is** — tbox cannot
recover a stroke that the extractor's box excluded, so fixing it means second-guessing the
input box itself.

Tesseract also misread this unit's text as `62703728)` (should be `B27037-B |`) — same
low-contrast-on-green root, recorded here as context.

### image_03 — the `2.1. MATERIAL / FORMULA DISPLAY …` header

Go and look at **image_03**. The entire yellow-on-dark-blue section header produced **zero
units** — Tesseract missed the whole line, so there is no orange or cyan box anywhere on it.

Kian's assessment: **ocr-render-verify has no mechanism to catch text that the extractor never
reported.** If a unit is not claimed, ocr-render-verify does not detect it. Per-unit certification is
structurally blind to page-level deficit; only a page-level "unclaimed ink" pass (never
built) could see this.

### image_04 — `Mfg.:`

Go and look at **image_04**. This unit sits on a light-blue tint with good contrast, and
the tbox behaves; but **the extractor bbox does not include the right-most portion of the
letter M** — the orange box's left edge clips into the M's stroke. An extractor-box defect
on an otherwise easy unit.

### image_05 — the standalone `g` (right of `4.125`)

Go and look at **image_05**. **The extractor bbox contains only about half of the letter
g** — a 10-pixel-wide box over a full glyph. The tbox extended 2 px left (all the padding
allows) and still covers a fraction of the character. Same class as image_04: the input box
does not contain the character it names, and tbox's bounded search cannot recover the rest.

### image_06 — `Batch/Lot No.:` on the green highlight

Go and look at **image_06**. Here **the extractor bbox is correct** — it contains the full
text — but **the tbox is not calculated properly**: it locked onto the green highlight
rectangle (ink fraction 0.80), same root cause as image_02's second defect. Kian's
assessment: this one is **an easy fix on tbox** (the colour-handling fix), deliberately not
pursued now given the halt. Tesseract's text read was also mangled (`Batch/MotNoM`).

### image_07 — the subscript formula `Mg(C₁₈H₃₅O₂)₂`

Go and look at **image_07**. Included as the counter-example: subscripts and parentheses
are fully inside the extractor box, ink fraction 0.22, and the tbox agrees with the bbox to
within a pixel. No defect — evidence that the pipeline behaves when the input box is honest.

### image_08 and image_09 — hallucinated `|` bars on empty white

Go and look at **image_08** and **image_09**. Tesseract reported two `|` characters as
1-pixel-wide boxes sitting on pure white (mean gray 255 — nothing there at all). ocr-render-verify's
tbox pass found no ink and fell back, and the unit ends as AMBIGUOUS — which **will trigger
a manual inspection**. Kian's assessment: the safe verdict fires correctly, **but the
Tesseract report is misleading here** — a human gets summoned to inspect a single-pixel box
that contains nothing. Cost without content; the honest handling would be a dedicated
degenerate-unit abstention (a tbox-stage C-code), never designed.

### image_10 and image_11 — hallucinated `|` bars beside real strokes

Go and look at **image_10** and **image_11**. Two more 1-pixel `|` units, but these sit at
the edge of a *real* vertical line: **only half of the `|` stroke is inside the bbox, and
the tbox collapses to zero-or-one pixel width** (it can only grab the sliver of neighbour
ink the padding reaches — measured ink fractions 0.54 and 0.37). Kian's assessment: tbox
could be fixed for this, **but it would require a lot of fine tuning, because the bbox does
not contain the whole character** — the same inherited-box problem as images 02/04/05, in
its most degenerate form.

---

## The synthesis

Lay the findings side by side and one line runs through them:

> **tbox cannot be fixed by tbox alone, because it inherits boxes that do not reliably
> contain the character they name.**

The defects split cleanly into two classes:

- **ocr-render-verify-side, bounded, fixable:** the colour-highlight confusion (images 02b, 06 — one
  grayscale/binarisation fix) and the degenerate-unit policy (images 08–09 — one abstention
  code). Neither is pursued, by decision, but neither is hard.
- **Inherited from the extractor, open-ended:** boxes that clip strokes (image_04), cover
  half a glyph (image_05), cut through a character (image_02a), or contain half a stroke so
  tbox collapses (images 10–11) — plus text the extractor never reported at all
  (image_03), which no per-unit mechanism can see. Recovering from these means building
  machinery that second-guesses the extractor's geometry, per document style, with heavy
  fine-tuning and per-case visual verification.

The second class is what changed the project's size. Engine unreliability was always
ocr-render-verify's founding premise — but Syn_01 measured its *cost*: one new document style produced
four distinct families of inherited-box failure on one page. That per-style multiplication,
across the remaining roadmap (GCC redesign, corpus, T_pass calibration, benchmarking), is
the workload that exceeds one person — the halt rationale argued in full in
`project_halt.md`.

A closing note for a future reader: nothing in these images shows ocr-render-verify certifying
something false. On every defective unit the pipeline either flagged, fell back, or would
land at AMBIGUOUS — the precision-first contract held. What the images show is the *recall*
price of unreliable input, and the size of the team needed to pay it.

*End of report. The strategic record, state inventory, and restart blueprint are in
`project_halt.md`, this folder.*
