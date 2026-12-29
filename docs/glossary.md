# ocr-render-verify — Glossary

**Created:** June 2026
**Last updated:** July 2026, v0.16.14 (added **dark_background** and **load_raster**; noted
both-input support on **Adapter**. Previously v0.16.13: added the Step-1 input-contract
vocabulary — **Unit**, **Adapter**, **Input JSON / schema_version**, **Loader (io.py /
load_units)**, **E-code / A-code / C-code**)
**Scope:** Precise definitions of every term used in the ocr-render-verify project. Entries are
listed alphabetically within categories. Entries are never deleted — if a definition
changes, it is updated and the change noted inline. Terms from standard computer science or
mathematics are defined here only if they carry a project-specific meaning.

---

## Core concepts

**ocr-render-verify**
The name of this library. It names the method in order: take the OCR output, render the
claimed text back into an image, and verify that rendering against the pixels of the page.

**Binary image**
An image where each pixel is exactly one of two values: ink (True) or background (False).
No grayscale. All reconstruction and comparison operations in ocr-render-verify work on binary images.

**Binarisation**
The process of converting a grayscale image (pixel values 0–255) to a binary image by
applying a threshold. In ocr-render-verify, the threshold and polarity must always be provided
explicitly. Auto-detection of background polarity from pixel statistics was permanently
removed because it fails on small, dense crops.

**Bounding box (bbox)**
A rectangle that encloses a word or region on the document page. In ocr-render-verify, `bbox` refers
specifically to the bounding box supplied by the external OCR or extraction engine — i.e.,
the raw extractor output before any library processing. Expressed as four normalised
coordinates [x0, y0, x1, y1] in the range [0, 1] relative to page dimensions.

**Canvas**
The binary image produced by rendering a word's extracted text in a specific font at the
word's target dimensions. The canvas is compared against the source binary crop to compute
the IoU triple. A canvas where the text lands correctly over the source ink produces high
IoU.

**Certifier**
The conceptual framing of what ocr-render-verify does. ocr-render-verify is a certifier, not a quality measurer.
It produces discrete categorical verdicts (PASS / AMBIGUOUS; changed July 2026 by D-021 —
formerly three classes including FLAG) rather than continuous scores. The distinction
matters because a continuous score of 0.677 conveys nothing about whether a word is
correct; a PASS verdict claims certainty, and an AMBIGUOUS verdict always carries the
reason certification was withheld.

**Confusable group**
A set of characters that are visually similar enough at small sizes to be confused by an
OCR engine. Examples: {G, C} because G adds a small crossbar to C's arc that vanishes below
~10px; {0, O} because digit zero and letter O differ mainly in aspect ratio; {1, l, I}
because all three reduce to near-identical vertical strokes in sans-serif fonts. The full
list of 36 active confusable groups is in `ocr_render_verify/config/gcc_config.yaml`.

**Dark background**
A document region where the paper is dark and the ink is light (inverted from normal). This
requires inverted binarisation polarity: pixels lighter than (255 - threshold) are ink
rather than pixels darker than threshold. The background polarity for each word crop is
detected by `detect_background()` in `_imaging.py` and must always be passed explicitly to
`binarise()`. Auto-detection inside `binarise()` was permanently removed.

**Display rotation (word inspector)**
A visualisation-only convention used by `dev/word_inspector.py`. If a word's tbox is
portrait (taller pixels than wide — `th > tw`), every image panel in the saved report
(source crop, binary mask, bbox/tbox overlay, GPA/GPA_BL/NMw canvases) is rotated 90°
counter-clockwise (`np.rot90(arr, k=1)`) before being drawn, so the word always renders
as a legible horizontal strip rather than a squished vertical sliver. The cp and rp bar
charts are recomputed directly from the rotated arrays so they stay visually consistent
with the rotated images above them. This rotation is purely cosmetic: it is decided only
by the tbox's pixel aspect ratio, has no access to and makes no claim about the word's true
`orientation_deg`, and never touches any array used for actual reconstruction — GPA,
GPA_BL, and NMw always run on, and every printed number (IoU, Surplus, Deficit, background
polarity, GCC — Glyph Confusability Check — votes) always reflects, the true, un-rotated
crop. Whenever this rotation
fires, it is announced three times — a console warning line, a red banner across the
figure, and a `[DISPLAY ROTATED]` tag on every affected panel title — so it is never
mistaken for the word's actual reading orientation. Disabled with the `--no-rotate` CLI
flag. Do not confuse this with the *orientation-to-canonical* rotation the real
`reconstruct()` pipeline performs before reconstruction (see L-015 in `limitations.md`) —
that rotation changes what is fed into GPA/NMw and is currently absent from
`word_inspector.py`; this one only changes how results are drawn afterward.

**Deficit**
One of three numbers in an IoU triple. Measures the fraction of the union that has ink in
the source but not in the reconstruction — the reconstruction missed ink. Lower is better.
Deficit ranges from 0 (reconstruction captured all source ink) to approaching 1 (nearly all
source ink missed).

**Font pool**
The set of 20 bundled TTF (TrueType Font) font files shipped with the library in
`ocr_render_verify/fonts/data/`. These 20 fonts are the only fonts ocr-render-verify uses for reconstruction and
GCC voting. System fonts are never used. The font pool is a configurable list (not a
hardcoded count) defined in `gcc_config.yaml`. The current 20-font pool is a temporary
measure; a purpose-built font set for pharmaceutical documents is planned.

**Font voting**
The GCC decision mechanism. For each confusable character in a word, ocr-render-verify renders both the
original and the candidate substitute into the character's isolated column range using each
font in the font pool. The number of fonts for which the substitute produces better pixel
fit than the original is the vote count. If the vote count divided by total fonts tested
meets or exceeds the `ambiguity_threshold` (default 0.50), the character is flagged
AMBIGUOUS.

**Ground-truth corpus**
A set of document images where the correct OCR text for every word is known in
machine-readable form, so ocr-render-verify's verdicts can be checked against reality. Required to
calibrate T_pass (the single threshold since the July 2026 two-class redesign, D-021),
validate winner-selection metrics, and compute GCC false positive rates. (Definition
updated July 2026: "manually verified" is no longer the mechanism — D-026 defines a
solution path where truth comes free from born-digital PDF text layers via PyMuPDF,
with no manual coordinate labeling; full design in `docs/corpus.md`.) As of July 2026
the corpus is designed but not yet built (folder skeleton exists at
`dev/sample_corpus/`; document generation pending on Kian's side). It remains the
blocking dependency for T_pass's operating value alongside the GCC redesign.

**Hybrid pass**
Step [5] of the reconstruction pipeline. For each word, three reconstruction methods
compete: GPA, GPA_BL, and NMw. Each produces a canvas. The method with the highest IoU
that does not exceed the triple_reject_threshold on Surplus or Deficit wins. The winning
canvas replaces the NM line reconstruction canvas for that word. The winning method name is
recorded in the WordResult.

**Ink run**
A contiguous group of ink-positive pixels within a one-dimensional profile. In the cp
context, an ink run is a group of adjacent columns all above the threshold, corresponding
to one character's ink cluster. The function `cp_runs()` in `_imaging.py` finds ink
runs from a boolean 1D array.

---

## Metrics

**Deficit** — see Core concepts above.

**SD metric** (code identifier: `sd_metric`)
The project's internal pixel-metric representation, adopted July 2026 (D-023): the pair
(S, D) where S = surplus (reconstruction-only ink pixels ÷ union) and D = deficit
(source-only ink pixels ÷ union). Replaces the IoU triple as the stored representation.
Lossless with respect to the triple because IoU + S + D = 1 exactly (the intersection,
source-only, and recon-only pixel sets partition the union and share its denominator);
IoU is derived as 1 − S − D at presentation time only, chiefly for the paper, where
reviewers expect IoU. The ideal point is the origin (0, 0). Status: design locked,
implementation scheduled within the reconstruction review phase (D-027); until then the
code still computes the IoU triple.

**Source ink (|A|)**
The number of ink pixels in the source word's tight crop — a property of the source
alone, uninflatable by any reconstruction. The importance/weight quantity: it answers
"how much does one pixel matter for this word" (one pixel of a million-pixel glyph is
negligible; one pixel of a ten-pixel glyph is 10%). Ruled July 2026 (D-024) to be the
correct denominator for pixel-importance questions, in preference to union. To be
stored alongside the SD metric (retained-not-yet-used; D-024).

**Union (as a stored quantity)**
The number of pixels inked by source or reconstruction or both — already the
denominator of S and D, but additionally retained as an absolute count (D-024) because
it is the resolution/trustworthiness quantity: S and D can only take values in integer
multiples of 1/union, so union is the finest step the normalized metric can resolve —
its per-word noise floor. Small-union words (periods, commas, dots of "i") have coarse,
jittery (S, D) and are principled candidates for slow-path routing regardless of their
scores (connects to T_pass property 8, D-022). Distinct in role from source ink |A|;
the two are never interchangeable. Both are a third quantity class — scale/reliability
information — never to be folded into S or D.

**Source-ink normalization (s, d)**
A candidate ranking representation for winner selection (D-025): s = surplus pixels ÷
|A|, d = deficit pixels ÷ |A|. Fixes the denominator unfairness of union-normalized
comparison between candidates (each candidate's union includes that candidate's own
ink, so flooding inflates the flooder's own denominator and compresses its badness —
S is bounded below 1 no matter how much ink is dumped, while the apparent deficit
simultaneously shrinks). Under source-ink normalization every candidate for a word is
measured against the same fixed yardstick; d ∈ [0, 1]; s is unbounded, so a flood shows
as s = 3.0 rather than S = 0.75. Not yet adopted as the winner rule — one contender in
the D-025 experiment.

**Dominance (componentwise)**
The mandatory foundation of any winner-ranking rule (D-025): if candidate a has
S_a ≤ S_b and D_a ≤ D_b with at least one strict inequality, a is better under any
admissible rule — less of both error types is unconditionally better. A partial order:
silent exactly when one candidate has more surplus and the other more deficit, which is
the only case where a scalar rule (L1 = S+D, L2 = √(S²+D²), L∞ = max(S,D), or a
source-ink-normalized variant) is needed. The scalar rule is chosen empirically by the
disagreement-driven visual experiment defined in D-025.

**rp (Row Profile)**
A one-dimensional array of length equal to the image height, where each value is the sum
of ink pixels in that row. Captures the vertical distribution of ink. The Pearson
correlation between the source rp and the reconstruction rp is a promising
winner-selection metric: GPA's character-by-character vertical anchoring from source ink
produces rps that track the source closely, while NMw's fixed bottom-alignment
produces lower rp correlation. rp r correctly identifies LLC > LLG (where
IoU fails) with a gap of +0.160. Status: identified and described, not yet implemented as
a winner-selection metric. Requires ground-truth corpus validation.

**IoU (Intersection over Union)**
The primary pixel-level reconstruction quality metric. Given a source binary crop and a
reconstruction canvas of the same dimensions, IoU = (pixels that are ink in both) /
(pixels that are ink in either). Range: 0 (no overlap) to 1 (perfect overlap). Higher is
better. IoU alone is insufficient for certification because character substitution errors
can produce IoU values as high as or higher than correct words (demonstrated empirically
by the LLG/LLC case: IoU of wrong word = 0.677, correct word = 0.621).

**IoU triple**
Three numbers — IoU, Surplus, Deficit — that always sum to exactly 1.0. Together they
partition the union of source and reconstruction ink into three categories: matched pixels
(IoU), reconstruction-only pixels (Surplus), and source-only pixels (Deficit). Stored as
an `IouTriple` named tuple.

**Page IoU**
IoU computed for the entire page: the full source image binarised and compared against the
full reconstruction canvas. Used as a summary quality metric. As of June 2026, ocr-render-verify
achieves page IoU of approximately 0.651 on source-2.png (a vendor certificate of quality,
1700×2200px).

**Surplus**
One of three numbers in an IoU triple. Measures the fraction of the union that has ink in
the reconstruction but not in the source — the reconstruction drew ink where there was none.
Lower is better. High Surplus indicates over-rendering (e.g., GPA choosing a wrong scale
factor that floods the canvas). The `triple_reject_threshold` rejects any reconstruction
candidate whose Surplus or Deficit exceeds 0.5, regardless of IoU.

**cp (Column Profile)**
A one-dimensional array of length equal to the image width, where each value is the sum of
ink pixels in that column. Captures the horizontal distribution of ink. Peaks correspond to
character strokes; valleys correspond to inter-character gaps. Used by GPA for character
segmentation and by GCC for character isolation.

---

## Data types

**CharPositions**
A named tuple recording the column range of each character after segmentation. Fields:
`word_text` (the word string), `spans` (list of (x_start, x_end) tuples, one per
character, or None for floating characters like dashes), `method` ('column_profile' for GPA
or 'baseline_x' for GPA_BL), `baseline_row` (for GPA_BL only; None otherwise).

**GccFlag**
One detected potential character substitution. Fields: `char_idx` (position in the word,
0-indexed), `original` (the character as extracted by OCR), `substitute` (the confusable
character being tested), `sub_wins` (number of fonts preferring the substitute),
`orig_wins`, `tied`, `total_fonts`, `fraction` (sub_wins / total_fonts), `verdict`
('AMBIGUOUS' or 'CLEAN').

**GccWordResult**
All GCC findings for one word. Fields: `word_idx`, `text`, `bbox_norm`, `tbox`,
`flags` (list of GccFlag objects, empty if all characters passed), `ran` (False if
the word was skipped because it has no confusable characters or could not be segmented).

**IouTriple**
Named tuple: `iou`, `surplus`, `deficit`, `red_fraction`, `blue_fraction`. The first three
always sum to 1.0. `red_fraction` and `blue_fraction` are legacy fields kept for
compatibility.

**ReconResult**
The complete output object returned by `reconstruct()`. Fields: `extractor`, `model`,
`granularity` (always `'word'`; `'character'` planned for a future version),
`page_iou` (IouTriple), `page_recon` (full-page boolean numpy array),
`source_arr` (original RGB image), `regions`, `words` (list of WordResult), `units`
(list of TextUnit with tbox added), `dark_bg_mask`, `gcc_results`.

**Unit**
The current class representing one extracted text unit, defined in `ocr_render_verify/types.py` (added
July 2026, decision D-042). A single class holds two kinds of field. The caller's claim is
frozen and read-only after construction: `text` (the string the engine claims is there; may
contain spaces; ocr-render-verify never splits it) and `bbox_norm` (where to look, `[x0,y0,x1,y1]`
normalised to [0,1]). ocr-render-verify's own working state is mutable and each field is `None` until the
pipeline stage that computes it has run: `tbox`, `orientation_deg`, `dark_background`,
`method`, `sd`, `verdict`, `reason`. A `Unit` validates itself in its constructor: a content problem does not raise, it
sets `verdict='AMBIGUOUS'` with an A-code reason (see **E-code / A-code / C-code**). A
half-filled `Unit` is therefore a trace of how far the pipeline got. `Unit` replaces the
older loose-dict pattern; the `to_dict()` method exists only for the transitional shim that
feeds not-yet-migrated pipeline stages (see **TextUnit**).

**TextUnit**
The legacy input type: a Python dictionary (`Dict[str, Any]`) representing one word from OCR
output, still used by pipeline stages not yet migrated to the `Unit` class (as of v0.16.13
this includes `preprocessing/tight_bbox.py`). Historically its keys were `text` and `bbox`
(normalised `[x0,y0,x1,y1]`), with the library adding `tbox` and `orientation_deg` during
processing. The current input contract uses `bbox_norm` (not `bbox`) and the `Unit` class;
the D-042 `Unit.to_dict()` shim produces `{text, bbox_norm}` dicts to bridge the two while 81
dict-access sites are migrated incrementally. See **Unit**.

**WordResult**
Reconstruction result for one word. Fields: `text`, `bbox` (extractor box), `tbox`
(library-computed tight box), `iou_bbox` (IoU against extractor bbox), `iou_tight` (IoU
against tbox — the primary quality metric), `weight` (font weight string), `line_idx`,
`orientation_deg`, `method_name` (which method won: 'NM', 'GPA', 'GPA_BL', or 'NMw').

---

## Algorithms and methods

**Baseline row**
The pixel row in a word's binary crop that is most likely the text baseline — the densest
continuous horizontal band of ink. Found by `baseline_row()` in `_imaging.py`. Used by
GPA_BL to detect character positions via blob counting in that row rather than via the
cp.

**GCC (Glyph Confusability Check)**
Post-reconstruction verification that operates at character level. For each character
belonging to a confusable group: (1) isolates the character's column range using the
cp, (2) renders both the original and substitute into that column range using each
font in the pool, (3) counts votes. If the substitute wins in ≥ ambiguity_threshold
fraction of fonts, issues a GccFlag with verdict AMBIGUOUS. Lives in
`ocr_render_verify/certification/gcc.py`.

**GPA (Gap-Profile Anchoring)**
A reconstruction method that does not use optimisation. Uses the cp of the source
word crop to find character column ranges, assigns each character to its run, derives a
global scale factor from run widths versus font natural widths, and renders each character
individually. Direct, deterministic, fast. Returns None when no cp threshold in
[0.05, 0.40] yields exactly N runs for an N-character word. Lives in
`ocr_render_verify/reconstruction/gpa.py`.

**GPA_BL (Gap-Profile Anchoring, Baseline variant)**
A variant of GPA that uses the text baseline row's ink blobs instead of the full cp
to determine character positions. Handles italic and slanted text where character strokes
merge in the cp but remain separable at the baseline row. Uses the same rendering
step as GPA. Lives in `ocr_render_verify/reconstruction/gpa.py`.

**NM line method**
The Nelder-Mead line-level reconstruction method. Renders an entire text line as one string
and uses the Nelder-Mead optimiser to find the best horizontal starting position and
inter-word gaps. Applied in Step [4] of the pipeline to every line in the document. Lives
in `ocr_render_verify/reconstruction/nm.py`.

**NMw (Nelder-Mead word method)**
The Nelder-Mead word-level reconstruction method. Renders each word independently, tries
all 20 fonts in the pool, and uses the Nelder-Mead optimiser per font to find the best
horizontal starting position. Handles words whose font is not matched by GPA's scale
analysis. Lives in `ocr_render_verify/reconstruction/nm.py`.

**Nelder-Mead**
An optimisation algorithm that finds the minimum of a function without using gradients.
In ocr-render-verify, used to find the best horizontal placement of rendered text. Implemented in
pure Python (no scipy dependency) because scipy is incompatible with Python 3.14. Lives
in `ocr_render_verify/reconstruction/optimizer.py`.

**RRS (Randomization Reliability Score)**
A proposed metric that would measure whether the OCR text explains the visual content
better than random text would. Computed by: (1) corrupting the extracted text with random
character substitutions while preserving bounding boxes, (2) reconstructing with the
corrupted text, (3) computing IoU_original - IoU_random_average. High RRS indicates the
text is meaningful for the visual. Status as of June 2026: UNDECIDED — not built, not
tested. May not appear in the paper at all.

**SDCP (Source-Driven Character Placement)**
A reconstruction method that was present in earlier versions of the library but was removed
during an earlier refactor, before an earlier rename of the library. Status: absent from the current
hybrid loop. Whether to restore it
depends on distribution analysis after a ground-truth corpus exists.

---

## Verdicts and thresholds

**AMBIGUOUS**
One of the two verdict classes (PASS / AMBIGUOUS; definition changed July 2026, D-021 —
previously one of three classes). The library cannot certify this word's extracted text
as correct. Every AMBIGUOUS verdict carries an explanation of why the word did not pass.
Human review is the intended follow-up. A high AMBIGUOUS rate is acceptable and
expected — it is the cost of the hard constraint that PASS must be certain.

**FLAG** *(retired term — removed July 2026 by D-021; kept here because glossary entries
are never deleted)*
Formerly the third verdict class, asserting that the extracted text was likely wrong.
Removed because the library cannot certify *wrongness* at the standard it certifies
correctness — a low score can come from a misread word, but also from occlusion, a messy
region, or a reconstruction method failing on correct text. Its useful content (the
reason a word needs review) survives as the mandatory explanation attached to every
AMBIGUOUS verdict.

**PASS**
One of the two verdict classes (PASS / AMBIGUOUS; definition changed July 2026, D-021).
The library certifies the extracted text matches the source. Hard constraint: Precision
on PASS = 1.0. A word must never receive PASS if it could possibly be wrong. In
precision/recall vocabulary, PASS is the positive class: precision = fraction of PASSed
words genuinely correct (fixed constraint, always 1.0); recall = fraction of
genuinely-correct words that receive PASS rather than AMBIGUOUS (the single optimization
objective).

**T_flag** *(retired term — the threshold ceased to exist July 2026 when FLAG was
removed, D-021; kept because glossary entries are never deleted)*
Formerly the threshold below which a word received a FLAG verdict. Never had a numeric
value. Its calibration burden (formerly L-002) is void, not solved.

**T_pass**
The single threshold in the certification design (definition changed July 2026, D-022 —
previously "the score above which PASS is issued"). T_pass is a **fast-path routing
gate**, not a certification judgment: words whose reconstruction is near-perfect clear
T_pass and PASS immediately, skipping the expensive full analysis; all other words take
the slow path where the full pipeline (GCC and the rest) decides PASS or
AMBIGUOUS-with-reason. Its only legitimate effect is computation time — every word the
fast path passes must be one the full pipeline would also have passed, so perturbing
T_pass changes compute cost but never a verdict (the plateau / result-invariance
property). Anchored at the perfect-reconstruction point — origin (0,0) of the SD
metric — as the direction relaxed away from, not the operating value. No numeric
operating value is set; it cannot be finalized before the GCC redesign settles, because
its safe boundary is defined against GCC's behavior. Full property list (nine
properties): D-022 in `docs/decisions.md`.

**Fast path / slow path**
The two routes a word can take through certification (introduced July 2026, D-022).
Fast path: reconstruction score clears T_pass → immediate PASS, no further analysis.
Slow path: full analysis (GCC and the rest) → PASS or AMBIGUOUS-with-reason. A word's
final verdict must be identical regardless of path; the split exists only to save
computation on obviously-perfect words.

**Result-invariance (plateau property)**
The requirement that perturbing T_pass by a small amount changes computation time but no
final verdict (introduced July 2026, D-022). Requires T_pass to sit on a verdict-free
plateau of the score distribution whose margin exceeds known numerical noise (per-word
noise floor: 1/union; cross-platform jitter: ~0.003 page IoU). Checkable against the
model's own verdicts without a ground-truth corpus — which makes it the best available
field-deployment check when precision cannot be measured — but it verifies threshold
placement stability, not model correctness: a stably-wrong model shows perfect
result-invariance.

**Triple reject threshold**
A filter applied during the hybrid pass. Any reconstruction candidate whose Surplus OR
Deficit exceeds this threshold is rejected regardless of its IoU. Default value: 0.5.
Prevents degenerate results such as GPA choosing a wrong scale factor that floods the
canvas with ink (Surplus ≈ 0.6), which would otherwise win the IoU comparison because
more source ink is covered (at the cost of covering far more non-source pixels). Configured
in `recon_config.yaml` under `hybrid.triple_reject_threshold`.

---

## File and path terms

**bbox** — see Bounding box above.

**Adapter**
A module in `ocr_render_verify/adapters/` that runs one extraction engine against a source document and
writes a schema-v1 ocr-render-verify input JSON file (decision D-034). An adapter's only job is
`engine → {schema_version: 1, units: [{text, bbox_norm}, ...]} → file`. ocr-render-verify's certification
path never runs an engine itself; the engine step and the certification step are separate,
with an inspectable file between them. The adapter normalises pixel/point coordinates to
[0,1] (decision D-044), because it alone knows the raster dimensions it just measured
against. Every adapter accepts both an image file and a PDF as its source (decision D-048),
via the shared `load_raster` helper (see below): the OCR adapters (`tesseract`, `easyocr`)
rasterise and recognise either input, while `pymupdf` reads a PDF text layer and rejects an
image with a clear message because it is not an OCR engine. Each adapter imports its engine
lazily inside the function body, so `import ocr_render_verify.adapters` pulls in no engine and engines
remain optional install extras. Retrieved by name via `get_adapter(name)`.

**load_raster**
The shared helper in `ocr_render_verify/adapters/__init__.py` that turns any source document into a PIL
RGB raster: `load_raster(source_path, dpi, page_index)` opens an image directly, or renders
one page of a PDF at `dpi` via PyMuPDF (imported lazily, PDF branch only). It is what lets the
OCR adapters accept both images and PDFs (decision D-048). For an image source, `dpi` and
`page_index` are ignored and the bytes are opened unchanged, so an adapter's behaviour on an
image is exactly what it was before this helper existed — which is why image-based baselines
(e.g. source-2 via Tesseract) do not move.

**dark_background**
A per-unit boolean stored on the `Unit` class (decision D-049): `True` = dark background /
light ink, `False` = light background / dark ink, `None` = not computed yet. It is the result
of `detect_background` for that unit, stored so the polarity is decided once and reused
instead of being recomputed at each site that needs it (the tbox pass and the orientation pass
currently each recompute it). Like `tbox` and `orientation_deg` on `Unit`, it is a working-state
field, excluded from `Unit.to_dict()` (which carries only the two contract fields), and is
populated only once a pipeline stage runs on `Unit` objects directly — storage-only until the
Step 2 tbox work wires it. The unit-level analogue of the page-level `dark_bg_mask` on
`ReconResult` (which limitation L-020 notes is never populated). See **Dark background**.

**Input JSON / schema_version**
The file format ocr-render-verify certifies. A JSON object `{"schema_version": 1, "units": [{"text":
..., "bbox_norm": [x0,y0,x1,y1]}, ...]}`. `schema_version` is a single integer meaning "this
file follows input format number N"; it lets ocr-render-verify know exactly what it is reading instead of
sniffing key names and guessing. `bbox_norm` is normalised to [0,1] (not pixels) so a file is
not bound to one rasterisation DPI. Only `text` and `bbox_norm` are read from each unit;
every other key is dropped at load time. Written by an adapter, read by the loader.

**Loader (`ocr_render_verify/io.py`, `load_units`)**
The single entry point that turns an input JSON file into validated `Unit` objects — "the
door". `load_units(path)` reads the file with `encoding='utf-8'`, validates the file-level
envelope (raising an **E-code** on failure), and builds one `Unit` per member of the `units`
array (each `Unit` self-validating, producing an **A-code** AMBIGUOUS verdict rather than
raising on a bad unit). The internal `_ingest` accepts a path, a list of dicts, or a list of
`Unit`, giving every entry route identical validation, key-dropping, and copying.

**E-code / A-code / C-code**
The three families in the error-code registry `ocr_render_verify/codes.py` (decision D-043). **E-codes**
are file-level and raise `OcrRenderVerifySchemaError`: the file is not a valid ocr-render-verify input file, so
nothing runs (e.g. E1 invalid JSON, E3 missing `schema_version`, E5 missing `units`).
**A-codes** are unit-level and never raise: they set an `AMBIGUOUS` verdict with a numbered
reason on the individual `Unit`, so one malformed unit costs a report line, not the whole run
(e.g. A1 empty text, A2 missing bbox, A6 x0≥x1, A9 coordinate outside [0,1]; A8 is
permanently reserved and never emitted). **C-codes** are reserved for certification-stage
abstentions and are empty until the reconstruction, metric, and GCC steps are built. Codes
are append-only: never renumbered, never reused after retirement.

**tbox (Tight Bounding Box)**
The tightest rectangle that encloses all ink pixels within a word's extractor bounding box.
Computed by ocr-render-verify from the source image pixels. Always smaller than or equal to the extractor
bbox. Used as the reference frame for word-level IoU computation (`iou_tight`) because it
eliminates extractor-specific padding differences. Added to each TextUnit as `tbox` during
Step [2] of the reconstruction pipeline. Previously named `tight_bbox_norm` — renamed in
Stage 0 (June 2026) for clarity.

**FONT_PATHS**
The module-level list of 20 absolute file paths to the bundled fonts. Exported from
`ocr_render_verify/fonts/__init__.py`. Populated at import time if fonts are already on disk.
If empty at import time, the first call to `reconstruct()` calls `verify_fonts()` which
either downloads the fonts or raises RuntimeError.

**RENDER_SIZE**
The point size (69) at which all text is rendered before being scaled to fit the target
bounding box. Defined in `ocr_render_verify/_rendering.py`. Read from `recon_config.yaml`
(`reconstruction.render_size_pt`). All reconstruction methods and GCC use this value.
