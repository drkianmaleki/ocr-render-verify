# ocr-render-verify — Limitations Register

**Created:** June 2026
**Last updated:** July 2026, v0.16.13 (header sync only — no new limitation this delivery). Last substantive change was v0.16.9: L-025 moved to Resolved (the apparent cross-platform baseline divergence was a missing `encoding='utf-8'` in `dev/replay.py`, not a font or float-precision problem). Earlier at v0.16.4: L-018 metric-implementation divergence, L-019 ungated line incumbent, L-020 dark_bg_mask never populated, L-021 silent exception swallowing, L-022 PyMuPDF error floor, L-023 orientation consensus vote, L-024 recall-vs-granularity open question.
**Scope:** What the library cannot do, what is approximate or unvalidated, and what has
been deliberately deferred. Entries are never deleted. When a limitation is resolved, it
moves to the Resolved section at the bottom with the date and what changed.

An AI reading this file should never claim ocr-render-verify can do something listed here as a
limitation. If a question is about something in this file, the correct answer acknowledges
the limitation and describes the resolution path where one exists.

---

## Thresholds and calibration

### L-001 — T_pass has no numeric operating value
**Status:** Open — solution path now defined (July 2026); execution pending
**Description:** T_pass — the single certification threshold, redefined July 2026
(D-022) as a fast-path routing gate rather than a verdict-issuing score cutoff — has no
numeric operating value. (The definition change: words clearing T_pass skip the
expensive full analysis and PASS immediately; all others take the slow path where the
full pipeline decides PASS or AMBIGUOUS. T_pass must never change a verdict, only
computation time.)
**Root cause, updated July 2026:** two dependencies, both now with paths. (1) T_pass's
safe boundary is defined against the behavior of GCC (the Glyph Confusability Check,
the actual certifier) — and GCC is scheduled for redesign (D-027), so the boundary's
reference is about to move; T_pass cannot be finalized before GCC settles. (2) Placing
the boundary and verifying its plateau property against ground truth requires the
labeled corpus, which previously had no solution path and now has one (D-026,
`docs/corpus.md`): born-digital PDFs with intact text layers, PyMuPDF-derived truth,
in-pipeline rasterization, Tesseract comparison → per-word correct/misread labels.
The LLG case still establishes the flavor of the lower bound (a wrong word achieved
IoU 0.677, i.e. S + D = 0.323 in the SD metric — any T_pass must exclude it with
margin).
**Impact:** The fast path cannot be enabled. All words currently take the (notional)
slow path; the certifier framing is designed but uncalibrated.
**Resolution path:** (1) complete the reconstruction review and GCC redesign (D-027);
(2) build the corpus per D-026; (3) compute SD-metric distributions for correct and
misread words; (4) place T_pass at the loosest boundary satisfying all nine D-022
properties, with plateau margin wider than known numerical noise; (5) verify
result-invariance by running both paths and confirming zero verdict disagreements.

### L-002 — T_flag has no numeric value
**Status:** RESOLVED July 2026 — obsolete, not solved. Moved to the Resolved section at
the bottom of this file. The FLAG verdict class was removed by D-021; the threshold no
longer exists, so its calibration burden is void.

### L-003 — rp Pearson r is unvalidated as a winner-selection metric
**Status:** Open (identified, promising, not implemented)
**Description:** The rp Pearson r correctly identified LLC > LLG in the canonical
test case (gap: +0.160). The combined metric IoU × rp_r also correctly prefers
LLC (0.591 vs 0.536). However, this metric has been tested on exactly one word. Whether
it improves winner selection across the full word distribution without introducing new
false positives is unknown.
**Root cause:** No ground-truth corpus to validate against.
**Impact:** rp r is not used for winner selection. The current winner is selected
by IoU only (subject to triple_reject_threshold). Some borderline cases may select the
wrong method because rp r is not considered.
**Resolution path:** Validate IoU × rp_r across all words in the synthetic document
with known ground truth. If it reduces wrong-method selection without new false positives,
implement as the winner metric.

---

## GCC (Glyph Confusability Check) limitations

### L-004 — GCC false positives on 1/l/I group
**Status:** Open (fix planned)
**Description:** GCC systematically flags words starting with capital I (e.g., "Inlets",
"ISO", "Irradiation") and digit words containing 1 (e.g., a five-digit and an eight-digit number) as
AMBIGUOUS for I→l or 1→l substitution. These are false positives.
**Root cause:** All 20 bundled fonts are sans-serif or weakly-serifed. In sans-serif fonts,
capital I and lowercase l are visually identical (both plain vertical strokes). Source
pharmaceutical documents use corporate typefaces with serifs on I that distinguish it from l.
For digit-1, bundled fonts render it as a plain vertical stroke, while the source documents'
corporate font renders it with a diagonal entry stroke and base serif.
**Impact:** GCC produces a high false positive rate on the 1/l/I group, reducing its
usefulness as a certification tool until fixed.
**Resolution path:** Add a character-context filter: if a confusable character appears in
a digit-context word (all surrounding characters are digits), restrict the confusable set
to {1, 0} only, never {1, l, I}. Additionally, add an `enabled: true/false` key to each
confusable group in `gcc_config.yaml` so groups can be disabled without risking a malformed
YAML file.

### L-005 — Multi-character confusable groups not implemented
**Status:** Open (defined, not built)
**Description:** `gcc_config.yaml` defines 12 multi-character confusable groups (e.g.,
rn/m, li/h, cl/d, VV/W). These groups catch OCR errors where two characters are merged
into one or one character is split into two. None of them are implemented in `gcc.py`.
**Root cause:** Multi-character groups require a different segmentation approach — instead
of isolating one character's column range, you must compare a two-character sequence
against one character (or vice versa). This is architecturally distinct from the
single-character voting and was deferred.
**Impact:** Common OCR errors like "rn" read as "m" are not detected by GCC.
**Resolution path:** Implement multi-character group checking in `gcc.py` after
single-character groups are fully validated.

### L-006 — GCC character isolation fails when cp cannot segment
**Status:** Open (by design, partially)
**Description:** GCC skips words where no cp threshold in [0.05, 0.40] (8 steps)
produces exactly N ink runs for an N-character word. In these cases, `ran=True` and
`flags=[]` — the word is processed but no character can be checked.
**Root cause:** For words with merged character strokes (italic text, condensed fonts,
touching characters), the cp has no clean gaps between characters.
**Impact:** GCC cannot check characters in words where segmentation fails. These words
remain AMBIGUOUS by default.
**Resolution path:** Use GPA_BL's baseline-row blob detection as a fallback segmentation
method when cp segmentation fails. GPA_BL was designed precisely for the italic/merged
case.

---

## Reconstruction limitations

### L-007 — SDCP is not in the hybrid loop
**Status:** Open (removed, restoration pending)
**Description:** SDCP (Source-Driven Character Placement) was a reconstruction method
present in earlier versions. It was removed during an earlier refactor, before the ocr-render-verify
rename, and has not been restored.
**Root cause:** SDCP was removed to simplify the refactor. Whether it adds unique words to
the PASS class or only moves AMBIGUOUS words around is unknown.
**Impact:** Potentially some words that SDCP would certify are left as AMBIGUOUS.
**Resolution path:** After score distribution analysis with ground-truth corpus, determine
whether SDCP adds coverage. Restore if it helps.

### L-008 — Orientation detection unreliable for isolated single-letter words
**Status:** Open (known, Stage 6.4 target)
**Description:** Words consisting of a single letter (a, e, i, v, x, etc.) have
unreliable orientation detection because the algorithm is font-dependent at the decision
boundary between 0° and 180°. Switching from system fonts to bundled fonts (Stage 0b)
changed the orientation classification of two 'a' words in source-2 from 0° to 180°.
**Root cause:** Orientation detection renders a test glyph in the reference font and
measures its profile. For single-letter words, the profile difference between 0° and 180°
is small, and the threshold is sensitive to which font is used for the test render.
**Impact:** Two isolated 'a' words in source-2.png are classified as 180° when they are
actually 0°. This changes their reconstruction (they are processed in the 180° bucket).
**Resolution path:** Redesign orientation detection for short words to use multi-font
voting (similar to GCC) rather than single-font thresholding. Stage 6.4 of the testing
plan addresses this.

### L-009 — Trademark (™) superscript handling is approximate
**Status:** Open
**Description:** A product name carrying a trademark superscript (™) causes GPA to return None
because the ™ character is a floating character with no column-profile run. NMw handles it
but the visual quality is not confirmed.
**Root cause:** Superscript characters and special symbols have no baseline contact and no
cp run. GPA's segmentation fails on words containing them.
**Impact:** The word is handled by NMw fallback. Visual quality has not been formally reviewed.
**Resolution path:** Formal visual inspection using the word inspector tool (Stage 5).

### L-010 — A company-name word in corporate italic is poorly reconstructed
**Status:** Open (by design)
**Description:** One word of the company name in the address block of source-2 is in a corporate italic
font not in the bundled font pool. Best IoU achieved: ~0.265 (NMw / LiberationSerif-Italic).
**Root cause:** The corporate italic font used in the source document is proprietary and
not available as an open-source bundle.
**Impact:** That word (and similar italic-corporate-font words) is correctly flagged
as AMBIGUOUS. This is the correct behaviour, not a failure.
**Resolution path:** The planned custom font set for pharmaceutical documents (see L-011)
would include representative italic variants. Until then, AMBIGUOUS is the correct verdict.

---

## Font and platform limitations

### L-011 — The 20-font pool is a temporary measure
**Status:** Open (long-term roadmap)
**Description:** The current 20 bundled fonts (DejaVu Sans/Serif, Liberation Sans/Serif,
FreeSerif, each in 4 variants) were chosen for availability (open-source, Ubuntu archive)
and coverage (sans-serif and serif, four weights). They were not designed for pharmaceutical
documents.
**Root cause:** Purpose-built font development takes time and requires font engineering
expertise. A temporary open-source pool enables the research to proceed.
**Impact:** GCC false positive rates are elevated for character pairs that are
distinguishable in pharmaceutical typography but indistinguishable in the bundled fonts
(e.g., I vs l in the 1/l/I group). Reconstruction quality is limited for documents using
typefaces significantly different from the bundled pool.
**Resolution path:** Develop a purpose-built font set that captures the full range of
typographic features common in pharmaceutical documents (including condensed, heavy/black,
and monospace variants). This is a planned future milestone with no current timeline.

### L-012 — Bundled fonts do not include condensed, heavy/black, or monospace variants
**Status:** Open
**Description:** The 20 bundled fonts cover only Regular, Bold, Italic, and Bold-Italic
in five families. Common pharmaceutical document typefaces also include condensed (for
space-constrained fields), heavy/black weight (for emphasis), and monospace (for lot numbers
and codes where character spacing is semantically important).
**Root cause:** See L-011.
**Impact:** Words in condensed or heavy-weight fonts will not be well matched by any
bundled font, increasing AMBIGUOUS rates.
**Resolution path:** See L-011.

---

## Validation and corpus

### L-013 — No ground-truth corpus exists
**Status:** Open — solution path defined July 2026 (D-026); corpus not yet built
**Description:** There is no labeled dataset of pharmaceutical document images where the
correct OCR text for every word has been verified by a human and is stored in machine-
readable form.
**Root cause:** Ground-truth corpus creation requires manual human review of every word in
every document. This has not been done.
**Impact:** This is the primary blocking dependency for: T_pass calibration
(L-001; T_flag no longer exists — L-002 resolved as obsolete, D-021), rp r
validation (L-003), score distribution analysis,
triple_reject_threshold tuning, and the experiments section of the paper.
**Resolution path (replaced July 2026 by D-026 — see `docs/corpus.md` for the full
design):** Kian produces born-digital text PDFs with any human tool plus a plain-txt
of intended content; PyMuPDF reads word identities and bboxes from the PDF's own text
layer (exact, not OCR); rasters are always produced in-pipeline from the PDF at chosen
DPI; Tesseract output is compared against the known truth, yielding per-word
correct/misread labels. No manual coordinate labeling is ever needed; category
membership of messy content is decided per-document via the tier structure. The corpus
is private (dev/sample_corpus/, PDFs + txt only, never rasters, gitignored). The
earlier synthetic test document (Stage 2) remains valid as the first member of this
family. Remaining honest gap: the corpus is born-digital only — see L-017.

---


### L-014 — Stage 3 comparison is against raw extractor bboxes, not tboxes
**Status:** Open (known gap — addressed in Stage 6.2)
**Description:** The Stage 3 agreement metrics (PyMuPDF 99.2%, Tesseract 76–84%)
compare extracted bboxes directly against the ground truth bboxes from the PDF.
ocr-render-verify does not use raw extractor bboxes for reconstruction — it always computes
a tbox (tight bounding box) from the source image pixels first. The reconstruction
quality depends on the tbox, not the raw bbox.
**Root cause:** Stage 3 intentionally measures extraction quality only. The tbox
computation is a pipeline step that runs after extraction, and its effect on
reconstruction quality is a separate measurement that requires running the full
pipeline.
**Impact:** The Stage 3 agreement numbers overstate PyMuPDF's practical advantage.
PyMuPDF produces typographic boxes from font metrics; Tesseract produces pixel-level
blob boxes. After tbox computation, the difference shrinks — both are tightened to
actual ink boundaries. At very low DPI (72), Tesseract's raw bboxes may be displaced
by several pixels, and the tbox computed inside a displaced crop inherits that error.
At 150+ DPI, Tesseract's raw boxes are close enough that tbox computation corrects
the residual misalignment. The practical agreement gap between extractors is smaller
than Stage 3 numbers suggest.
**Resolution path:** Stage 6.2 (tbox computation testing) measures how closely the
tbox computed from each extractor's bbox matches the true ink boundary derived from
ReportLab font metrics in the synthetic document. This gives the extractor comparison
that actually predicts reconstruction quality. The word inspector tool (Stage 5) will
make the bbox → tbox → reconstruction chain visually inspectable for any individual
word.

## Development tooling

### L-015 — word_inspector.py does not rotate words to canonical orientation before reconstruction
**Status:** Open
**Description:** The standalone dev tool `dev/word_inspector.py` calls `gpa_word()`,
`baseline_x_word()`, and `reconstruct_word()` directly on the raw tbox crop, in whatever
pixel orientation that crop naturally has. The real `reconstruct()` pipeline in
`ocr_render_verify/__init__.py` does something different and more correct: for every word, it computes
`orientation_deg` (0°/90°/180°/270°), rotates the source crop to canonical 0° orientation
using `np.rot90` with `k = _k_to_canon(orientation_deg)`, runs GPA/GPA_BL/NMw on the
canonical-orientation crop, then rotates the resulting canvas back with
`k = _k_back(orientation_deg)` before placing it on the page (verified directly in
`ocr_render_verify/__init__.py`, lines documenting `_k_to_canon`/`_k_back` and their use in the
per-word hybrid pass).
**Root cause:** `word_inspector.py` was built as a minimal, standalone harness focused on
visual inspection of a single word's tbox, bbox, profiles, and method outputs. It does not
replicate the orchestrator's orientation-correction step.
**Impact:** For any word whose true orientation is 90°, 180°, or 270°, the IoU/Surplus/
Deficit numbers reported by `word_inspector.py` do NOT match what `reconstruct()` would
actually produce for that word. The tool is reconstructing the word in its raw, un-rotated
pixel orientation — e.g., trying to fit horizontal glyph shapes onto a tall, narrow crop
where each glyph is actually rotated 90° within it. This was observed directly: the
synthetic document's `CERTIFIED` word (90° orientation block) scores NMw IoU=0.0175 and
GPA/GPA_BL both fail to segment when inspected this way, which is almost certainly far
worse than what the full pipeline achieves after correctly rotating to canonical
orientation first. This is a limitation of the dev tool, not of the library — the library's
real pipeline already handles orientation correctly.
**Resolution path:** Add the same `_k_to_canon`/`_k_back` rotation step to
`word_inspector.py`, applied to `bin_crop` immediately before the calls in
`_run_all_methods()`, with the resulting canvas rotated back before computing IoU triples
and before any further processing. This should be done independently of, and should not be
confused with, the *display-only* 90° rotation already implemented for portrait tboxes
(see `glossary.md`, "Display rotation (word inspector)") — that feature only affects how
results are drawn in the saved PNG and never touches what is fed into the reconstruction
methods; this limitation is about the reconstruction input itself being wrong for
non-zero-orientation words.

## Metric representation

### L-016 — Union and source ink are computed but discarded
**Status:** Open (implementation scheduled within the reconstruction review phase, D-027)
**Description:** D-024 rules that two absolute pixel counts — union and source ink |A| —
are to be stored alongside the SD metric. The current code
(`ocr_render_verify/metrics/pixel.py::_iou_triple`) computes both counts internally and discards
them after normalizing; the metric object holds only normalized quantities.
**Root cause:** The retention ruling postdates the metric code.
**Impact:** Per-word metric resolution (noise floor 1/union) and pixel-importance weight
(|A|) cannot be consulted downstream — e.g., the small-union slow-path routing argument
in T_pass property 8 (D-022) cannot yet be acted on, and the source-ink-normalized
ranking contender (s, d) in the D-025 experiment must recompute counts rather than read
stored ones.
**Blast-radius note for whoever implements this:** anything that constructs the metric
object, any test asserting its fields, and any persisted JSON caches that store the
triple must be checked — older caches will lack the new fields.
**Resolution path:** Extend the metric type to carry both counts (and switch the stored
pair to (S, D) per D-023 in the same change, since both touch the same type); update
constructors, tests, and cache handling; regression against the 220-word baseline.

## Validation and corpus (continued)

### L-017 — The ground-truth corpus is born-digital only
**Status:** Open by design (scope boundary, recorded for honesty; no near-term
resolution intended)
**Description:** The corpus defined in D-026 / `docs/corpus.md` consists of digitally
produced PDFs rasterized in-pipeline. It contains no scanned pages, no skew, no
photographed documents, no physical-world degradation. Its messy content (occlusions,
handwriting, non-text elements) is digitally composed.
**Root cause:** Born-digital production is what makes ground truth free (the PDF text
layer). Scanned real documents would reintroduce the manual-labeling burden the design
exists to escape.
**Impact:** The corpus solves the *calibration* problem (which words are truly correct,
enabling T_pass placement and precision measurement) but not the *realism* problem. A
T_pass calibrated on this corpus is validated for clean-raster conditions; claims about
scanned/photographed documents are not supported by it.
**Resolution path:** None planned for the current paper. If realism validation is later
needed, options include a small manually-labeled real-document set (expensive) or input
perturbation studies (in the strict project sense: transformations of the source image
before extraction) as a controlled degradation proxy.

---

## Resolved

### L-002 — T_flag has no numeric value — RESOLVED (obsolete) July 2026
**Original limitation:** The threshold below which a word receives a FLAG verdict had
no numeric value; calibration required a ground-truth corpus.
**What changed:** D-021 removed the FLAG verdict class entirely — the library no longer
asserts wrongness, only PASS (certified correct) or AMBIGUOUS (cannot certify, with the
reason attached). T_flag therefore ceased to exist. The limitation is void, not solved:
no threshold was ever calibrated; the design stopped needing it.

---

## Metric implementation and winner selection

### L-018 — The metric that selects the winner is not the metric that gets reported
**Status:** Open — to be resolved in phase P-1 by the SD-metric implementation (D-023)
**Description:** Two separate implementations of the pixel-comparison metric exist and
disagree in what they compute.
1. `_word_iou()` is a closure defined *inside* `reconstruct()` in `ocr_render_verify/__init__.py`
   (approximately line 216). Given a source binary mask and a reconstruction binary
   mask it returns three values, all normalised by the union: intersection/union,
   `(~src & rec).sum()/union` (Surplus), and `(src & ~rec).sum()/union` (Deficit). It is
   what step [5], the per-word hybrid pass, uses to choose the winning reconstruction.
2. `_iou_triple()` in `ocr_render_verify/metrics/pixel.py` computes those same three union-normalised
   values *and* two more: `red_fraction = red/|source ink|` and
   `blue_fraction = blue/|reconstruction ink|`. It is what steps [7], [8], and [9] use to
   produce the page, region, and word metrics that the caller actually receives.
**Consequence:** the number that decides which reconstruction wins is computed by
different code from the number the user is shown for that word. Any future change to one
does not propagate to the other.
**Additional detail worth noting at fix time:** `_iou_triple()`'s `red_fraction` is a
source-ink normalisation of the Deficit — which is one half of the `s = surplus/|A|`,
`d = deficit/|A|` source-ink normalisation that D-025 lists as a contender winner rule.
But `blue_fraction` normalises Surplus by *reconstruction* ink, not source ink, so the
pair is asymmetric and is not the D-025 contender. It is currently reported and used to
decide nothing.
**Third divergence:** the Nelder-Mead objective inside `reconstruct_line()`
(`ocr_render_verify/reconstruction/nm.py`, `_score`) minimises
`(src_bin & ~c).sum() + (~src_bin & c).sum()` — the sum of Deficit and Surplus in raw
*pixel counts*, unnormalised. So reconstruction optimises one quantity and winner
selection compares another.
**Resolution path:** D-023 makes the SD metric (S = Substitution, D = Deletion) the
single internal representation, with IoU derived as 1 - S - D at presentation time only.
The fix must unify these implementations rather than add a fourth.

### L-019 — The line-pass result is an ungated incumbent in the per-word winner race
**Status:** Open — expected to be resolved as a side effect of D-030 (line-pass removal)
**Description:** In step [5] of `reconstruct()` (`ocr_render_verify/__init__.py`), the winner
variable is initialised unconditionally to the step [4] Nelder-Mead line result:
`best_iou, best_sur, best_def = nm_iou, nm_sur, nm_def; winner = 'NM'`. The
`triple_reject_threshold` reject box (config key `hybrid.triple_reject_threshold`,
default 0.5, rejects any candidate whose Surplus or Deficit exceeds it regardless of
IoU) is then applied only to the GPA, GPA_BL, and NMw challengers.
**Consequence:** an NM line result with Surplus 0.9 wins by default if no challenger
beats its IoU, even though a challenger with identical values would be disqualified. The
reject box that exists to prevent ink-flooding wins does not apply to the method holding
the default seat. This bears directly on the precision = 1.0 constraint.
**Related:** the comparison is strict (`>`), so ties break to whichever method ran first,
and NM wins every tie against every challenger. The method order is GPA, then GPA_BL,
then NMw. Additionally NMw loops over all 20 bundled fonts and accepts any improvement,
so it gets 20 attempts against GPA's one — the race is structurally tilted toward NMw
before any metric question is asked.

### L-020 — dark_bg_mask is allocated, threaded through five call sites, and never populated
**Status:** Open — unfixed; mechanism confirmed by inspection July 2026
**Description:** `reconstruct()` in `ocr_render_verify/__init__.py` (approximately line 206) creates
`dark_bg_mask = np.zeros((page_h, page_w), dtype=bool)` and never writes a single True
value to it. It is then passed to `page_iou()`, `compute_region_metrics()`, and
`compute_word_metrics()`, and returned to the caller as `ReconResult.dark_bg_mask`.
**Mechanism of the failure:** `rgb_to_mask()` in `ocr_render_verify/_imaging.py` inverts polarity for
dark-background regions only inside `if dark_bg_mask is not None and dark_bg_mask.any()`.
With an all-False mask, `.any()` is False, so no inversion ever happens and every
reported metric is computed under the assumption that the entire page is dark ink on a
light background.
**Why it has not been caught:** step [5], the per-word hybrid pass, does *not* use
`dark_bg_mask` — it calls `detect_background()` per word and binarises with the correct
polarity. So reconstruction respects polarity while the reported metrics do not. On
`dev/source/source-2.png`, which is predominantly light-background, the discrepancy is
mostly invisible, which is why the recorded page IoU baseline of 0.6514 never exposed it.
**Severity note:** `ocr_render_verify/metrics/pixel.py`'s module docstring states "Polarity-aware:
dark-background regions are detected automatically and the source mask is inverted so
white text = ink in those regions." That is currently false. This is the same class of
defect as the historical binarisation-polarity bug that produced an incorrect IoU of
0.348 on a two-letter word — a wrong number arriving quietly with no error raised.
**Open question for the fix:** whether this is an unwired feature (designed, plumbed
through five signatures, never connected) or a deliberate simplification. Not resolvable
from the source alone.

### L-021 — The per-word hybrid pass swallows every exception silently
**Status:** Open
**Description:** In step [5] of `reconstruct()` (`ocr_render_verify/__init__.py`), each of the three
challenger methods is wrapped in a bare `except Exception: pass`. GPA, GPA_BL, and the
per-font NMw loop each have one.
**Consequence:** a method that raises is indistinguishable from a method that ran
correctly and lost the IoU comparison. No warning is printed, no counter is incremented,
and the winner is silently whatever survived. A systematic crash in one method would
present as that method simply never winning.
**Relevance to the hard constraint:** ocr-render-verify's precision = 1.0 requirement on the PASS
class depends on the reconstruction being the best available fit. Silent method failure
degrades the fit invisibly.

---

## Validation and corpus (continued, July 2026)

### L-022 — PyMuPDF ground-truth extraction has a measured error floor; it is not exact
**Status:** Open — mitigated by the corpus .txt cross-check (D-026), not eliminated
**Description:** The ground-truth corpus design (D-026, `docs/corpus.md`) derives word
identities and bounding boxes by having PyMuPDF read a born-digital PDF's own text
layer. This is frequently described as exact on the grounds that it involves no
recognition step. That is true of *recognition* error and false of extraction error
overall.
**The measured evidence, from this project's own Stage 3 run**
(`dev/results/stage3_comparison.json`, PyMuPDF reading `dev/source/test_doc_v1.pdf` —
a PDF generated by this project's own `dev/generate_test_doc.py`, at native DPI):
- ground-truth words: 250
- words extracted by PyMuPDF: **253**
- words matched to ground truth: 248
- words text-correct: 246
- text agreement rate: **0.9919**
**Interpretation:** extracting 253 words where 250 exist is not recognition error. It is
*segmentation* error — PyMuPDF's `get_text("words")` infers word boundaries from spacing
heuristics and therefore splits and merges. Other live failure modes for PDF text-layer
extraction, none of which involve recognition: broken or absent ToUnicode CMaps in
subsetted fonts (glyphs render correctly, extract as wrong codepoints), ligatures stored
as single glyphs, hyphenation splits, unusual space encoding, text present in the layer
but not visible in the render, and text drawn as vector paths or images and therefore
absent from the layer entirely.
**Why this matters to the central claim:** the corpus exists to demonstrate
precision = 1.0 on the PASS class. If the ground-truth oracle is itself 99.19% accurate,
then for any word where ocr-render-verify says PASS and the oracle disagrees, "ocr-render-verify produced a false
pass" and "the oracle was wrong" are not distinguishable. An oracle with an error floor
cannot by itself certify a claim of zero false passes.
**Mitigation already designed:** the corpus deliverable includes a plain-text (.txt) file
of the intended content per document, specifically as a redundancy cross-check against
the text layer. This is what makes the corpus admissible, so it is not optional
redundancy — it is load-bearing.

### L-023 — Orientation Pass 2 decides a unit's polarity by a page-level vote among other units
**Status:** Open — violates D-028; expected to change
**Description:** `add_orientations()` in `ocr_render_verify/preprocessing/orientation.py` resolves
orientation in three passes. Pass 1 uses a per-unit gap profile, which distinguishes only
the axis — horizontal (0 or 180 degrees) from vertical (90 or 270 degrees) — and cannot
resolve polarity within an axis. Pass 2 is a consensus vote: the 30 longest horizontal
units vote 0 vs 180 to fix a single page-wide `horiz_direction`, and the 30 longest
vertical units vote 90 vs 270 to fix `vert_direction`. Pass 3 assigns
short/indeterminate units by comparing per-unit IoU between those two winning consensus
directions. Units of `min_classify_chars` characters or fewer (config default 3) skip
Pass 1 entirely and are always indeterminate.
**Why it violates D-028:** a unit's orientation is a function of other, non-overlapping
units — twice. Short units are affected most, since their orientation is decided entirely
by an election they did not participate in.
**Why removal is not free:** `ocr_render_verify/config/recon_config.yaml` states explicitly that the
gap-profile algorithm "only distinguishes 0° (horizontal) from 90° (vertical). 0° vs 180°
and 90° vs 270° are not yet resolved." The consensus vote is currently the only mechanism
that resolves polarity at all. Deleting it without a replacement leaves nothing deciding
0 vs 180.
**Candidate per-unit replacement (not decided):** Pass 3 already performs per-unit IoU
comparison between two candidate directions. Dropping the consensus and testing all four
orientations per unit is fully independent, requires no other unit, and costs
approximately 4x the renders in that pass.
**Related deferred item:** the unresolved 0-vs-180 and 90-vs-270 distinction noted in
`recon_config.yaml` is itself a deferred fix and must be addressed when this function is
reviewed.

### L-024 — How recall behaves at line granularity versus word granularity is unknown
**Status:** Open empirical question — no data; not answerable until the methods are final
**Description:** Under D-029 ocr-render-verify accepts a text string and a bounding box and does not
know whether the unit is a word, a phrase, or a whole line. A verdict attaches to the
unit it was computed for, so a caller supplying line-level units receives line-level
verdicts. Whether this raises or lowers recall relative to word-level input, measured on
the same page, is not known.
**Effects known to push in opposite directions:**
- Larger units contain more characters, so more opportunities exist for some character to
  trigger an AMBIGUOUS verdict that condemns the whole unit.
- Larger units have larger unions and larger source-ink counts, so the Substitution and
  Deletion values are better conditioned. Small units are the recognised problem
  population: D-024 and the corpus design earmark tier3's tiny text as the
  "small-union/small-source-ink population needed by the metric-resolution analysis"
  precisely because a handful of pixels swings the metric hard at small sizes. Better
  conditioning may mean *fewer* spurious AMBIGUOUS verdicts on large units.
**Why it cannot be settled now:** the verdict machinery does not exist in final form.
GCC (Glyph Confusability Check) is scheduled for redesign in phase P-2 and T_pass has no
operating value (L-001). Any claim about the recall behaviour of that system is a claim
about a system that has not been built.
**Also unresolved:** the unit of account. Recall measured over lines and recall measured
over words are not the same number, so "line granularity has lower recall" is not even
well-defined without first fixing what is being counted.
**Resolution path:** measure it on the ground-truth corpus (D-026) once GCC and T_pass are
settled — that is, after phases P-2 and P-4. Under D-029 the answer does not change
ocr-render-verify's behaviour either way; the caller chooses the granularity. It is a documented
property, not a defect to fix.

---

## Cross-platform reproducibility

### L-025 — RESOLVED July 2026 (v0.16.9). ocr-render-verify IS platform-invariant; the divergence was a missing encoding= in dev tooling
**Status:** RESOLVED — root cause found and fixed. **This entry as originally written was
wrong about the cause and is corrected in full below rather than amended, because the
wrong cause was load-bearing: it was used to justify deferring the problem to Step 4 as a
font question (D-041), and it asserted that the precision = 1.0 constraint was not
platform-invariant.**

**What was originally claimed (July 2026, v0.16.7):** that running `dev/replay.py` on the
same inputs produced page IoU 0.651402 on Linux and 0.648300 on Windows, with three
non-ASCII words (a trademarked product name, `121°C`, an em dash) selecting different reconstruction methods;
and that the cause was that Stage 0b's bundled 20-font pool bought font-file identity but
not *render* identity — identical font files rasterised by different FreeType builds, with
different hinting or Pillow versions, producing different pixels.

**That was wrong. There is no font problem, no FreeType problem, and no rasteriser problem.
Stage 0b's font policy was correct all along.**

**The actual root cause:** `dev/replay.py` line 82 read the extraction JSON with
`with open(_REF_JSON) as f:` — **with no `encoding=` argument.** Python's `open()` in text
mode defaults to `locale.getpreferredencoding()`, which on Windows is the ANSI codepage
(cp1252) and on Linux and macOS is UTF-8. The extraction file is UTF-8. So Windows decoded
UTF-8 bytes as cp1252 and every non-ASCII unit arrived as mojibake **in memory, before
ocr-render-verify ever saw it**:

| word | Linux reads | Windows read |
|---|---|---|
| 10 | a product name ending in `™` — **5 characters** | the same name ending in `â„¢` — **7 characters** |
| 35 | the same product name ending in `™` — 5 characters | ending in `â„¢` — 7 characters |
| 83 | `'121°C'` — 5 characters | `'121Â°C'` — 6 characters |

(`™` is U+2122, whose UTF-8 encoding is the three bytes E2 84 A2; read as cp1252 those
become `â`, `„`, `¢`. `°` is U+00B0, UTF-8 C2 B0, which as cp1252 becomes `Â°`.)

ocr-render-verify was therefore reconstructing a **different string** on Windows — not the same string
rendered differently. GPA requires the ink-run count to equal the character count, so a
5-character word becoming a 7-character word changes which method can win at all. Every
downstream difference follows from that.

**Proof (July 2026):** reading the same extraction JSON as cp1252 **on Linux** reproduces
the Windows result exactly.

| | page IoU | method distribution |
|---|---|---|
| Linux, JSON read as UTF-8 (correct) | 0.651402 | GPA=138, GPA_BL=3, NM=37, NMw=42 |
| Linux, JSON read as cp1252 (simulating Windows) | **0.648263** | **GPA=139, GPA_BL=2, NM=37, NMw=42** |
| Kian's actual Windows run | **0.6483** | **GPA=139, GPA_BL=2, NM=37, NMw=42** |

0.648263 rounds to 0.6483. The entire "Windows platform baseline" was reproducible on
Linux by changing one line of file encoding.

**Consequences of the correction:**
1. **There is ONE baseline, not two.** Page IoU 0.651402, GPA=138/GPA_BL=3/NM=37/NMw=42,
   on every platform. The 0.6483 figure recorded in `status.md` since Stage 0b as "the
   Windows baseline" is not a baseline. It is the signature of this bug, and it has been
   silently corrupting every Windows run for months.
2. **`dev/replay.py`'s hardcoded constant `0.651402` is correct**, and L-026's claim that
   it is "the Linux value" and can never pass on Windows is void — it passes on Windows
   once the file is read correctly.
3. **Verdicts are platform-invariant**, so the claim that this reached the precision = 1.0
   constraint is withdrawn.
4. **macOS needs no separate investigation** on this account: it defaults to UTF-8 like
   Linux.
5. **D-041 (defer the platform question to Step 4) is void.** There was nothing to defer.

**The fix (v0.16.9):** `encoding='utf-8'` made explicit at every text-mode read in `dev/`
— `replay.py:82` (the root cause), `run_ocr_render_verify.py:503`, and `stage3_crops.py:66`. The
library itself was already clean: `ocr_render_verify/io.py` and both config loaders specify
`encoding='utf-8'`, and every write site already used it. Regression guard:
`tests/unit/test_io.py::test_units_read_from_file_are_utf8_not_locale_encoded`.

**Why this stood for months, recorded because it generalises:**
- The bug is invisible on the platform where the code was developed. Linux defaults to
  UTF-8, so it is correct there by accident.
- It produced a *plausible* wrong number, not a crash. 0.6483 versus 0.6514 looks exactly
  like floating-point or rasteriser variation, so it was recorded as a curiosity rather
  than investigated.
- It was never even visible, because `dev/replay.py` crashed on Windows before printing
  its comparison (L-026), so no Windows run ever reported a deviation.
- The mojibake was on screen the whole time — the product name followed by `Γäó` in Kian's console — and was read
  as a display artifact rather than as evidence about the data.
- **The single strongest clue was in the original entry and was not followed:** "all three
  are non-ASCII. That is very unlikely to be coincidence and is the strongest available
  clue about the mechanism." It was the strongest clue. A font-rasterisation difference
  would not confine itself to exactly the non-ASCII words; a text *decoding* difference
  does so by definition. The clue was recorded and then reasoned past.
- **Never omit `encoding=` from a text-mode `open()`.** The default is the platform locale
  and it is not UTF-8 on Windows. This is a cross-platform correctness requirement, not a
  style preference.

### L-026 — dev/replay.py cannot function as a baseline check on Windows
**Status:** Open — item 1 (the encoding crash) only. Item 2 is VOID (see below). Item 3
stands. **Workaround available today with no code change:** set `PYTHONIOENCODING=utf-8`
before running, which forces UTF-8 on the redirected stream
**Description:** `dev/replay.py` is the project's only regression test. It replays 220
frozen TextUnits against `source-2.png` and checks three hardcoded baselines (page IoU
0.651402 ± 1e-4, 220 words, and the method distribution). It is unusable on Windows for
three independent reasons.
**1. It crashes whenever stdout is redirected to a file.** At least twelve lines print
characters absent from Windows' cp1252 codepage: `─` (U+2500) at lines 80, 90, 95, 113,
118, 132, 147, 149, 155; `✓` (U+2713) at line 146; `→` (U+2192) at lines 153, 162, 168.
Run interactively, Windows Terminal is UTF-8 and it works. Redirected, Python encodes the
file with the system codepage and raises `UnicodeEncodeError` at line 118 — **after** the
full 178-second reconstruction and **before** any baseline verdict is printed. The
observed July 2026 Windows run therefore completed all its work and discarded the answer;
the page IoU visible in the log came only from `reconstruct(verbose=True)` printing it
independently. Note that redirecting output to a file is the project's agreed convention
for returning results from Kian's Windows machine, so the failure mode is triggered by
normal use rather than by an edge case.
**2. ~~Its baseline constant is the Linux value.~~ VOID — corrected July 2026 (v0.16.9).**
This item claimed that line 134's `abs(result.page_iou.iou - 0.651402) > 1e-4` could never
pass on Windows because Windows produces 0.648300. That rested on the incorrect cause
recorded in the original L-025. The constant `0.651402` is **correct on every platform**;
the 0.648300 figure was produced by this same file reading its input JSON without
`encoding='utf-8'` (see the corrected L-025). With that fixed, the check passes everywhere.
No per-platform baseline is needed.
**3. Its method check compares totals, not words.** Line 141 compares the aggregate
distribution dict. This item **stands on its own merits**, though its original evidence is
void: when the three-word divergence was real (because of the encoding bug), the aggregate
moved by only one, since GPA +1 +1 -1 nets to +1 while three separate words had changed. A
count comparison can report a match that is not one. That property of count-based checks is
real regardless of what caused those particular flips, and a per-word comparison against a
stored reference remains the stronger design.
**Candidate fixes (none approved):** ASCII substitutes for the three glyph classes, or
`sys.stdout.reconfigure(encoding='utf-8')`; a per-platform baseline file that `replay.py`
reads and can rewrite when a change legitimately moves the number; per-word comparison
against a stored reference rather than aggregate counts.
**Unverified:** whether the other `dev/` scripts (`run_ocr_render_verify.py`, `sort_words.py`,
`word_inspector.py`) share the encoding defect. Only `replay.py` has been checked.
