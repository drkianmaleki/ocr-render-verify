# ocr-render-verify — Decision Register

**Created:** June 2026
**Last updated:** July 2026, v0.16.19 (final archived version; D-051 PROJECT HALTED, state archived for team-based restart — see reasons_of_halt/project_halt.md and reasons_of_halt/final_report.md. Previously: D-050 one working source folder, frozen tests/assets, problem-driven test promotion, sample_corpus removed. Previously: D-048 adapters accept both image and PDF sources via a shared load_raster helper; D-049 Unit stores per-unit background polarity dark_background as storage-only working state. Previously v0.16.12: D-047 EasyOCR adapter built and verified — 47 line-level units on source-2, granularity-blind contract held, vertical-sidebar blindness found on first run. All three launch adapters complete)
**Scope:** Every significant design decision that has been locked. This file is
non-destructive: entries are never deleted. When a decision is reversed or superseded,
the original entry is annotated with `SUPERSEDED [date]: [reason]` and a new entry is added.
New decisions are appended with the date they were locked.

A decision in this register means: this was thought about carefully, alternatives were
considered, and the current choice is intentional. Do not change anything recorded here
without first understanding the reasoning and updating this file.

---

## Framing and output

### D-001 — Three-class certifier, not a quality measurer
**Locked:** Session 7 (June 2026)
**PARTIALLY SUPERSEDED (July 2026) by D-021:** The three-class output (PASS / AMBIGUOUS /
FLAG) is replaced by a two-class output (PASS / AMBIGUOUS). The FLAG class is removed.
The core of this decision — categorical verdicts instead of a continuous quality score —
remains fully in force and is unchanged by D-021. Only the number of classes changed.
**Decision:** ocr-render-verify produces PASS / AMBIGUOUS / FLAG verdicts, not a continuous quality
score between 0 and 1.
**Reasoning:** A continuous score of 0.677 for the word "LLG" (a confirmed OCR error)
is indistinguishable from 0.677 for a correct word. A continuous score tells the user
nothing about correctness. The categorical output forces the library to make explicit claims.
**What this prevents:** Implementations that rank words by a score and set a threshold,
which would produce false positives whenever a wrong word scores above the threshold.

### D-002 — Precision = 1.0 on PASS, hard constraint
**Locked:** Session 7 (June 2026)
**Decision:** A word must never receive a PASS verdict unless it is certainly correct.
Zero false passes. A high AMBIGUOUS rate is the acceptable cost.
**Reasoning:** In quality-critical pharmaceutical documents, a false PASS is worse than
an unnecessary AMBIGUOUS. The cost of a false PASS is a wrong word reaching downstream
systems unchecked. The cost of a false AMBIGUOUS is unnecessary human review.
**What this prevents:** Any attempt to reduce the AMBIGUOUS rate by weakening the PASS
threshold. AMBIGUOUS is not a problem to solve; it is the correct output for uncertain cases.

### D-003 — No T_pass or T_flag without ground-truth corpus
**Locked:** Session 7 (June 2026)
**PARTIALLY SUPERSEDED (July 2026) by D-021 and D-022:** T_flag no longer exists — the
FLAG verdict class was removed by D-021, so there is no second threshold to calibrate.
For T_pass, the principle of this decision (no numeric value without empirical
justification) remains fully in force, but its dependency is reframed by D-022: T_pass
is now also blocked by the pending GCC redesign, not by corpus absence alone, and a
solution path for the corpus itself now exists (D-026).
**Decision:** Numeric threshold values for T_pass and T_flag are deliberately unset until
a ground-truth corpus is labeled.
**Reasoning:** The LLG case sets a lower bound (T_pass > 0.677 for IoU alone). The gap
between wrong-word ceiling and correct-word floor must be measured empirically. Setting
thresholds before measuring this gap would either miss errors or flag correct words.
**What this prevents:** Premature threshold-setting that produces an overconfident system
without empirical justification.

---

## Architecture

### D-004 — No sibling imports between modules at the same layer
**Locked:** Architecture restructure (June 2026)
**Decision:** No module may import from another module at the same layer. All inter-module
dependencies go through the foundation layer (_imaging.py, _rendering.py, types.py) and the
infrastructure layer (config/, fonts/). Only __init__.py knows about all layers.
**Reasoning:** Sibling imports create coupling that prevents independent improvement.
Before this rule was enforced, gcc.py was importing private functions from gpa.py
(_find_ink_runs, _glyph_nat_dims, _render_single_char), meaning any change to gpa.py
internals could break GCC (Glyph Confusability Check, the character-level
post-reconstruction verification layer — see `glossary.md`) silently.
**What this prevents:** Cascading breakage across modules when improving a single algorithm.

### D-005 — _source_mask belongs in _imaging.py, not metrics/
**Locked:** Stage 1 bug fix (June 2026)
**Decision:** The function that converts an RGB image to a binary ink mask lives in
`_imaging.py` as `rgb_to_mask()`, not in `metrics/pixel.py`.
**Reasoning:** Converting an image to a binary mask is pure imaging. It has no semantic
relationship to quality metrics. The original placement caused visualise.py (in `output/`)
to import from `metrics/pixel.py` — a dependency that violates the architecture rule and
creates an import path that crashes at runtime when the private function is not exported
from the subpackage __init__.py.
**What this prevents:** Architectural violations where output/ depends on metrics/.

### D-006 — tbox replaces tight_bbox_norm
**Locked:** Stage 0 (June 2026)
**Decision:** The tight bounding box computed by the library is stored as `tbox` on
TextUnit dicts and as `.tbox` on WordResult objects. The JSON export key is `tbox`.
**Reasoning:** The original name `tight_bbox_norm` was verbose and inconsistently
abbreviated in different parts of the code. The distinction between `bbox` (what the
extractor supplied) and `tbox` (what the library computed) is a fundamental conceptual
boundary that the naming should reflect clearly.
**What this prevents:** Confusion between extractor-supplied bounding boxes and
library-computed tight bounding boxes.

---

## Font management

### D-007 — No system font fallback; bundled fonts only
**Locked:** Stage 0b (June 2026)
**Decision:** ocr-render-verify never uses system fonts. The 20 bundled fonts in `ocr_render_verify/fonts/data/`
are the only permitted font source. If they are missing, the library either downloads them
automatically or raises RuntimeError with a clear message. No silent fallback.
**Reasoning:** System fonts differ between Linux (NimbusSans, DejaVu), Windows (Arial,
Calibri), and macOS (Helvetica). Using system fonts means reconstruction results differ
between platforms. Platform-identical results are a hard requirement for reproducibility
and for the paper's experimental comparisons.
**What this prevents:** Platform-dependent results where the same document produces
different method winners on different operating systems.
**Known side-effect:** Orientation detection for isolated single-letter words ('a', 'e',
etc.) changed behaviour when switching from system fonts to bundled fonts, because these
words are at the borderline of the orientation detection algorithm and the font choice
tips the decision. Flagged for investigation in Stage 6.4 of the testing plan.

### D-008 — Font pool size is a configurable list, not a hardcoded count
**Locked:** Session 7 (June 2026)
**Decision:** The font pool is defined as an explicit list of font filenames in
`gcc_config.yaml`, not as a count (e.g., "use 20 fonts"). Adding or removing a font
requires only editing the YAML list.
**Reasoning:** IJDAR reviewers will ask "why 20 fonts?" The answer must be "these specific
20 fonts for these specific reasons" plus a sensitivity analysis showing stability across
pool sizes — not "because the code has 20 hardcoded." An explicit list enables that
justification and makes the pool auditable.
**What this prevents:** Opaque font selection that cannot be explained or reproduced.

### D-009 — urllib.request must remain a lazy import in font_downloader.py
**Locked:** Session 7 bug fix (June 2026)
**Decision:** `import urllib.request` must remain inside the body of `download_fonts()` and
must never be moved to the module-level imports at the top of `font_downloader.py`.
**Reasoning:** Module-level import of `urllib.request` on Python 3.14 on Windows crashes
during startup via the frozen-importlib bootstrap for `email.errors`. The crash manifests
as a `KeyboardInterrupt` during module loading, before any user code runs.
**What this prevents:** Library import crashing on Python 3.14 / Windows.

---

## Imaging and binarisation

### D-010 — Auto-detection of background polarity permanently removed
**Locked:** Session 6 (June 2026)
**Decision:** The `_binarise()` function (now `binarise()` in `_imaging.py`) never infers
background polarity from pixel statistics. `dark_background` must always be passed
explicitly by the caller.
**Reasoning:** Auto-detection heuristics (e.g., mean > median = dark background) fail
reliably on small, dense crops where the ink dominates the statistics. A crop that is 80%
ink will be incorrectly classified as having a dark background. The caller knows the
document context; the binarisation function does not.
**What this prevents:** Silent polarity inversion on small word crops, which would produce
inverted binary masks where ink and background are swapped.

### D-011 — Background polarity detected from 1-pixel border outside crop
**Locked:** Session 6 (June 2026)
**Decision:** `detect_background()` samples the 1-pixel border immediately outside the word
crop in the full source image. Average gray < 128 = dark background.
**Reasoning:** The pixels just outside a word crop are, by construction, background pixels.
Sampling them gives a direct measurement of the background color without any risk of ink
contamination. This is reliable and requires no threshold tuning.
**What this prevents:** Background detection being confused by ink content inside the crop.

---

## Reconstruction algorithms

### D-012 — RENDER_SIZE = 69 points
**Locked:** Original implementation
**Decision:** All text is rendered at 69 points before being scaled to fit the target
bounding box.
**Reasoning:** Originally arbitrary. This value is flagged in `recon_config.yaml` as
`[FLAGGED]` — acknowledged to be unjustified. Candidate replacement: always render at
4× target height. This has not been changed because changing it would require full
re-validation of all reconstruction results.
**What this prevents:** N/A — this decision records the current state and flags the known
arbitrariness.

### D-013 — triple_reject_threshold = 0.5 (default)
**Locked:** Session 7 (June 2026)
**Decision:** Any reconstruction candidate whose Surplus OR Deficit exceeds 0.5 is rejected
regardless of its IoU.
**Reasoning:** Without this threshold, GPA occasionally wins by flooding the canvas — it
assigns the wrong scale factor, which produces a canvas covered in ink. This canvas has
high IoU (because all source ink is covered) but also extreme Surplus (because it covers
far more non-source pixels). One word of the company name on source-2 exhibited this: GPA with wrong scale gave
IoU=0.3 but S=0.602, while NMw gave IoU=0.265 with no excess surplus. The threshold
correctly rejects the GPA flooding result.
**What this prevents:** Degenerate reconstruction results winning by flooding.

### D-014 — GCC and reconstruction configs are separate files
**Locked:** Session 7 (June 2026)
**Decision:** GCC configuration lives in `gcc_config.yaml` and `config/gcc.py`, entirely
separate from the reconstruction configuration in `recon_config.yaml` and `config/recon.py`.
**Reasoning:** A researcher running ocr-render-verify on medical reports needs different confusable
groups than one running it on financial invoices. Separating the configs enables swapping
the entire GCC vocabulary without touching reconstruction parameters. Mixing them would
produce a 350-line file serving two masters.
**What this prevents:** Unintentional coupling between reconstruction behaviour and GCC
behaviour when configuring one.

### D-015 — GCC is off by default
**Locked:** Session 7 (June 2026)
**Decision:** `run_gcc=False` in `reconstruct()`. GCC must be enabled explicitly.
**Reasoning:** GCC adds significant runtime — 20-font voting per confusable character
across all words. For source-2.png (220 words), GCC adds approximately 26 seconds. The
library should be fast by default for development and iteration. GCC is enabled deliberately
for certification runs.
**What this prevents:** Unexpected slow runtimes when the caller only needs reconstruction.

### D-016 — RRS (Randomization Reliability Score) status: undecided
**Locked:** Session 7 (June 2026)
**Decision:** RRS is not built, not tested, and not committed to for the paper. Whether
it appears in this paper at all is open. Do not treat RRS as a settled contribution.
**Reasoning:** Whether RRS is needed depends entirely on how reconstruction and GCC perform
once both are optimised. RRS may be redundant with GCC, complementary, or out of scope.
**What this prevents:** Premature implementation of RRS before its necessity is established.

---

## Testing and validation

### D-017 — Synthetic document as primary test target; source-2 as continuity check
**Locked:** Testing plan (June 2026)
**Decision:** The primary test target is a synthetic PDF generated by the project using
reportlab. Source-2.png (a vendor certificate of quality) is used only for continuity
checking against historical baselines.
**Reasoning:** Source-2 is a real proprietary document that cannot be distributed. The
synthetic document is owned by the project, has known ground truth (word text, bounding
boxes, font metrics) from the generation process, and can be shared publicly. All
calibration, threshold-setting, and algorithm validation must be done on the synthetic
document.
**What this prevents:** Test infrastructure that cannot be reproduced by collaborators or
reviewers because it depends on a non-distributable document.


### D-018 — -p no:logfire in pytest configuration
**Locked:** Stage 1 (June 2026)
**Decision:** `pyproject.toml` permanently includes `-p no:logfire` and `-p no:loguru` in
pytest `addopts`.
**Reasoning:** Logfire (Pydantic's observability tool) was installed in the development
environment and registered itself as a pytest plugin. An incompatibility between logfire
and the installed version of opentelemetry-sdk caused pytest to crash before loading any
test files. The `-p no:` flags prevent this class of problem from installed third-party
tools that register pytest plugins.
**What this prevents:** Pytest crashing due to incompatible third-party pytest plugins
installed in the development environment.

### D-019 — Profile functions renamed: vprofile→cp, hprofile→rp, vprofile_runs→cp_runs
**Status:** Locked (June 2026)
**Decision:** The function names `vprofile`, `hprofile`, and `vprofile_runs` are
replaced throughout by `cp` (column profile), `rp` (row profile), and `cp_runs`.
**Reasoning:** "H-profile" and "V-profile" are genuinely ambiguous — "horizontal
profile" can be read as "profile of horizontal distribution" (= per-column) or
"profile measured horizontally" (= per-row), depending on convention. The old `recon`
library and the new ocr-render-verify `_imaging.py` assigned these terms to opposite operations,
creating a silent inconsistency across modules: `pixel.py` inherited the old `recon`
convention (`h_profile` = axis=0 = per-column) while `_imaging.py` reversed it
(`vprofile` = axis=0 = per-column). `cp` and `rp` are unambiguous: a column profile
has one value per column; a row profile has one value per row. The `InkProfiles`
namedtuple fields are renamed accordingly: `h_profile_src`→`cp_src`,
`v_profile_src`→`rp_src`, `h_profile_rec`→`cp_rec`, `v_profile_rec`→`rp_rec`.
**Scope:** All library modules, tests, word inspector, and documentation.
**Correction (June 2026):** The first pass at this rename missed three PascalCase test
class names in `tests/unit/test_imaging.py` (`TestVprofile`, `TestVprofileRuns`,
`TestHprofile`) because the verification grep used was case-sensitive and `vprofile`
(lowercase) does not match `Vprofile` (capitalised). Found and fixed during the Stage 5
documentation audit; classes are now `TestCp`, `TestCpRuns`, `TestRp`. Noted here as a
caution: any future rename verification in this project must grep case-insensitively
(`grep -i`) to catch PascalCase and CamelCase occurrences.

### D-020 — granularity='region' removed; 'word' is the only valid value
**Status:** Locked (July 2026)
**Decision:** The `granularity` parameter of `reconstruct()` previously accepted
`'page'`, `'region'`, and `'word'`. All values except `'word'` are removed. `'word'`
is now the explicit default. Passing any other value raises `ValueError` with a message
naming `'character'` as the planned future addition.
**Reasoning:** `'region'` was included for completeness but was never used in practice —
all calls to `reconstruct()` across the entire codebase (`replay.py`, `run_ocr_render_verify.py`,
`test_stage1.py`, `sort_words.py`) explicitly passed `granularity='word'`. Worse, the
`'region'` default was an active footgun: any caller omitting the `granularity` argument
received `result.words = []` silently, because the word-metrics block was gated behind
`granularity == 'word'`. The corrected default makes the function's actual useful
behaviour the one you get by not thinking about it.
**`'character'` is planned, not present.** When character-level granularity is
implemented it will be added as a new valid value. The parameter itself is kept (rather
than removed entirely) to preserve that extension point.
**Scope:** `ocr_render_verify/__init__.py` (signature, validation, two conditional guards removed);
`ocr_render_verify/types.py`, `ocr_render_verify/metrics/pixel.py` (docstrings); `dev/run_ocr_render_verify.py`
(`--granularity` CLI argument and all downstream references removed); `dev/replay.py`,
`tests/integration/test_stage1.py` (explicit `granularity='word'` removed as redundant);
`docs/glossary.md`, `docs/status.md` (updated).

---

## Certification redesign (July 2026)

### D-021 — Two-class output: PASS / AMBIGUOUS. FLAG removed. One threshold.
**Locked:** July 2026 (supersedes the class structure of D-001 and the T_flag half of D-003)
**Decision:** ocr-render-verify's certification output has exactly two classes: **PASS** and
**AMBIGUOUS**. The FLAG class is removed entirely. Every AMBIGUOUS verdict must carry an
explanation — the specific reason the word did not pass. There is consequently exactly
one threshold in the design: **T_pass**. T_flag ceases to exist.
**Reasoning:** FLAG was an assertion that a word's extracted text is *wrong*. The library
cannot certify wrongness at the same evidentiary standard it certifies correctness — a
low reconstruction score can come from a genuinely misread word, but also from a messy
source region, an occluded glyph, or a reconstruction method failing on correct text.
Claiming "likely wrong" at certifier confidence was a claim the tool could not back.
PASS / AMBIGUOUS-with-reason is honest: the library either certifies correctness or
states it cannot, and says why. The reason attached to AMBIGUOUS preserves everything
useful FLAG provided (a human reviewer sees *why* the word needs review) without the
unsupportable claim.
**Vocabulary (locked with this decision):** In precision/recall terms, the positive class
is PASS. Precision = the fraction of PASSed words whose extracted text is genuinely
correct. Recall = the fraction of genuinely-correct words that receive PASS rather than
AMBIGUOUS. The hard constraint Precision = 1.0 on PASS (D-002) is unchanged and
non-negotiable. A trivial model that puts every word in AMBIGUOUS has recall 0 and
vacuously satisfies precision 1 (no passes → no false passes; precision is 0/0,
conventionally 1). A good model holds precision at exactly 1 and maximizes recall.
"Improving ocr-render-verify" therefore means exactly one thing: raising recall while precision
stays pinned at 1. Recall is the single optimization objective; precision is a fixed
constraint that is never traded against.
**What this prevents:** Any output design that asserts error rather than admitting
uncertainty; any second threshold whose calibration would double the empirical burden;
any optimization that trades precision for recall.

### D-022 — T_pass is a routing decision, not a verdict
**Locked:** July 2026 (framing and required properties; the numeric operating value
remains deliberately unset — see the deferral at the end of this entry)
**Decision:** T_pass is a **fast-path gate**, not a certification judgment. Words whose
reconstruction is near-perfect clear T_pass and PASS immediately, skipping the expensive
full analysis (GCC — the Glyph Confusability Check — and the rest of the slow path).
Words that do not clear T_pass take the slow path, where the full pipeline decides PASS
or AMBIGUOUS-with-reason. GCC is the actual certifier. T_pass's only legitimate effect
is computation time; it must never change a verdict.
**The nine required properties of T_pass:**
1. **Precision-preserving.** No word passed via the fast path may be incorrect.
   Fast-passed ⊆ genuinely-correct. This is the ceiling on how loose T_pass may be.
2. **Result-invariance (the plateau property).** Perturbing T_pass by a small amount
   changes computation time but not final precision or recall. T_pass must sit on a
   verdict-free plateau of the score distribution — a band containing no words whose
   verdict would flip. Whether such a plateau exists is an empirical property of the
   data, not a design guarantee; a good T_pass is by definition one that sits on a
   plateau. A T_pass where a small shift changes outcomes is a bad T_pass.
3. **Redundancy with the core check.** Every word the fast path passes is a word the
   full GCC pipeline would also have passed. Fast-pass ⊆ GCC-pass. This is the
   mechanism that makes T_pass pure optimization rather than an independent decision
   maker. Note the reference-point distinction: property 2 (invariance) is measured
   against the model's own full-pipeline verdict and is checkable *without* a
   ground-truth corpus (run both paths, confirm they never disagree); property 1
   (precision) is measured against ground truth and requires the corpus. When GCC is
   imperfect these can diverge; they must never be conflated.
4. **Conservatism, anchored at perfect reconstruction.** The anchor point is the perfect
   score — in the retired IoU-triple representation (1, 0, 0); in the SD metric
   (D-023), the origin (0, 0). This anchor is the *direction relaxed away from*, not
   the operating value (a threshold demanding literal pixel perfection would shortcut
   nothing and save no computation). During development the anchor may serve as a
   placeholder value if one is needed. T_pass must stay strictly on the safe side of
   the boundary where a confusable-character substitution could achieve a deceptively
   good score — the LLG/LLC case (a misread "LLC" rendered as "LLG" achieving
   IoU 0.677) is exactly the failure this boundary must exclude.
5. **Monotonic compute payoff.** Relaxing T_pass within the safe region lets strictly
   more words shortcut, reducing total computation. The useful T_pass is the *loosest*
   one still satisfying properties 1–3.
6. **Directional safety of error.** If T_pass is mis-set, it must fail toward too-strict
   (wasted computation) and never toward too-loose (a false pass). All uncertainty is
   spent toward strictness.
7. **Defined over the metric pair, not a lone scalar.** T_pass is a condition over the
   SD metric (D-023) — a region with a boundary, not a single number on a single axis.
8. **Plateau margin wider than known numerical noise.** The verdict-free band around
   T_pass must exceed the numerical jitter already documented in the project. If
   floating-point noise can flip a word across T_pass, property 2 is violated by
   construction. Per-word, the noise floor of the normalized metric is 1/union (see
   D-024) — small-union words are principled candidates for slow-path routing regardless
   of their scores.
   **CORRECTION, July 2026 (v0.16.9) — the worked example in this property was a phantom
   and is withdrawn.** This property originally cited "the ~0.003 cross-platform page-IoU
   difference between Linux and Windows baselines (0.6514 vs 0.6483)" as the documented
   floating-point jitter that the plateau margin must exceed. **That 0.003 was never
   floating-point noise.** It was `dev/replay.py` reading its UTF-8 extraction file
   through the Windows cp1252 locale codepage because `open()` was called without an
   `encoding=` argument, so a product name ending in `™` (5 characters) arrived ending in `â„¢` (7 characters) and
   ocr-render-verify reconstructed a different string. Proven by reproducing the exact Windows result
   on Linux with a one-line encoding change; fixed in v0.16.9; see the rewritten
   limitation L-025.
   **The property itself stands — its magnitude does not.** There is one baseline on every
   platform (page IoU 0.651402), so the cross-platform contribution to the noise budget is
   not ~0.003 and may be zero; it has never been measured with the bug absent. Any T_pass
   calibration at Step 9 must **measure** the noise floor rather than inherit this figure.
   The 1/union per-word floor above is independent of this error and is unaffected.
   **Lesson:** a number recorded as an observation ("the platform baselines differ by
   0.003") silently became a constraint on an unrelated design ("therefore the plateau
   must be wider than 0.003"). When the observation turned out to be an artifact, the
   constraint had already propagated. Cite measurements in decisions by pointing at the
   limitation entry that owns them, so a correction there reaches everything downstream.
9. **Verdict-transparency of routing.** A word's final label is identical regardless of
   which path produced it. T_pass changes who computes, never what is concluded.
**Field-deployment hypothesis (agreed, with a boundary):** In real-world use where ground
truth is unavailable and precision cannot be measured, result-invariance (property 2) is
the next most reliable check available. Boundary: result-invariance verifies threshold
*placement stability* against the model's own verdicts — it is a self-consistency check,
not a correctness check. A model that is confidently wrong in a stable way would show
perfect result-invariance. It can stand in for threshold validation in the field; it can
never stand in for precision as a measure of whether the model is right.
**Deferral:** The operating value of T_pass cannot be finalized before the GCC redesign
settles, because property 3 defines T_pass's safe boundary against GCC's behavior, and
GCC is scheduled for redesign (D-027). Finding the optimal T_pass is future work,
sequenced after GCC.

---

## Metric redesign (July 2026)

### D-023 — SD metric adopted; IoU becomes presentation-only; reject rule unchanged
**Locked:** July 2026
**Decision:** The internal metric representation is the **SD metric** (code identifier:
`sd_metric`): the pair **(S, D)** where S = surplus (reconstruction-only ink pixels ÷
union) and D = deficit (source-only ink pixels ÷ union). IoU is no longer stored as an
independent quantity; it is derived as IoU = 1 − S − D at presentation time only (the
paper's audience expects IoU; internally it is redundant).
**Mathematical basis (verified in code, `ocr_render_verify/metrics/pixel.py::_iou_triple`):** the
intersection, source-only, and reconstruction-only pixel sets partition the union with
no overlap, and all three normalized quantities share the union as denominator, so
IoU + S + D = 1 exactly. The triple has two degrees of freedom and lives on a 2-simplex;
(S, D) is a lossless representation.
**Reasoning beyond redundancy removal:** (1) (S, D) exposes the surplus-vs-deficit axis
that a single scalar blurs — IoU 0.5 can be pure over-inking (0.5, 0) or pure missing
ink (0, 0.5), opposite failure modes with identical IoU; the existing reject rule and
the LLG/LLC error signature both live on this axis. (2) Storing three independently
rounded numbers constrained to sum to 1 invites drift (rounding can make them sum to
1.000001); storing two and deriving the third makes the constraint unviolable.
(3) The ideal point becomes the origin (0, 0); badness is distance from the origin in
the positive quadrant, bounded by the line S + D = 1.
**Explicitly unchanged:** the triple reject rule ("candidate rejected if S or D > 0.5",
config key `hybrid.triple_reject_threshold`) stays exactly as-is. It is already
expressed in S and D and remains config-tunable.
**Status:** Design decision locked; **not yet implemented in code**. Implementation is
scheduled within the reconstruction review phase (D-027). Until then the code continues
to compute and store the IoU triple.

### D-024 — Union and source ink are retained as stored quantities
**Locked:** July 2026
**Decision:** Two absolute pixel counts are retained (stored) alongside the SD metric,
even though no algorithm consumes them yet: **source ink |A|** (the number of ink pixels
in the source word's tight crop) and **union** (the number of pixels inked by source or
reconstruction or both). Governing principle: preserve raw counts now, decide their uses
later — discarding a raw count is irreversible; keeping it is nearly free.
**These are a third distinct quantity class** — scale/reliability information — and must
never be folded into S or D. They carry different information from each other as well:
- **Source ink |A| is the importance/weight quantity.** It answers "how much does one
  pixel matter for this word": one pixel out of a million-pixel glyph is nothing; one
  pixel out of a ten-pixel glyph is 10% of the word. It is robust to the flooding
  failure mode because no reconstruction can inflate the source's own ink count. Ruling:
  |A|, not union, is the correct denominator for pixel-importance questions.
- **Union is the resolution/trustworthiness quantity.** S and D are union-normalized, so
  their possible values are integer multiples of 1/union — union is literally the
  finest step the normalized metric can resolve, i.e. its per-word noise floor. A large
  union means smooth, trustworthy (S, D); a tiny union (periods, commas, dots of "i")
  means coarse, jittery (S, D) that a single anti-aliasing pixel can move substantially.
  This connects directly to T_pass property 8 (D-022): small-union words cannot be
  trusted to sit on a plateau and are principled slow-path candidates.
All raw counts are recoverable from (S, D, union): intersection = (1−S−D)·union,
surplus pixels = S·union, deficit pixels = D·union, |A| = (1−S)·union... in practice
both |A| and union are stored directly for clarity and cross-checking.
**Status:** Locked as design; **not yet implemented**. The code currently computes both
counts inside `_iou_triple` and discards them after normalizing. Implementation is
scheduled within the reconstruction review phase (D-027).

### D-025 — Winner-ranking rule: framework locked, final rule chosen by experiment
**Locked:** July 2026 (the framework and the decision *method*; the rule itself is
deliberately not chosen yet)
**Context:** When the hybrid reconstruction pass compares candidate reconstructions of
the same word (GPA vs GPA_BL vs NMw), it must rank their SD-metric pairs. This ranking
is winner selection only — it is **not** certification. (Standing lesson from the
LLG/LLC case: no word-level pixel metric or combination of them reliably detects
confusable-character substitutions; that is GCC's job. A wrong ranking rule wastes
reconstruction quality; it does not break the precision promise.)
**The framework:**
- **Componentwise dominance is the mandatory foundation.** If S_a ≤ S_b and D_a ≤ D_b
  with at least one strict inequality, candidate a is better under any admissible rule —
  less of both error types is unconditionally better. Every candidate rule must agree
  with dominance. Dominance is a partial order and is silent exactly when one candidate
  has more surplus and the other more deficit; a scalar rule exists only to break those
  mixed cases.
- **The scalar contenders are members of one family** (Lp norms of the error vector) and
  differ on a single axis — how much lopsided error is punished at equal total error:
  L1 = S + D (identical ranking to IoU; the current rule), L2 = sqrt(S² + D²),
  L∞ = max(S, D). Higher p prefers balanced error. The project's own history bears on
  this: the current system is effectively L1 ranking inside an L∞ box (the
  S-or-D > 0.5 reject rule is a binary lopsidedness penalty bolted on after the
  GPA-flooding failure), which is evidence against pure L1.
- **New contender: source-ink normalization.** Define s = surplus pixels ÷ |A| and
  d = deficit pixels ÷ |A|. This fixes a denominator unfairness that no combination
  rule over union-normalized (S, D) touches: each candidate's union includes that
  candidate's own ink, so a flooding reconstruction inflates its own denominator and
  compresses its own badness (surplus measured against union can never exceed 1 no
  matter how much ink is dumped, and flooding simultaneously shrinks the apparent
  deficit — the flooder is rewarded twice). Under source-ink normalization every
  candidate for the same word is measured against the identical fixed yardstick (the
  source's own ink), d stays in [0, 1], and s is unbounded — a flood shows as
  s = 3.0, not S = 0.75. Flooding becomes loud by construction instead of being caught
  by a bolted-on reject rule.
- **Rejected contenders:** weighted sums α·S + β·D (plausible — surplus and deficit are
  physically different failure modes — but premature with no ground truth to fit the
  weights); lexicographic rules (cliff behavior: infinitesimal differences in one
  component overriding large differences in the other contradicts the plateau
  philosophy).
**The decision method (locked):** the final rule is chosen empirically, not by argument.
Implement every contender (current L1-plus-reject-box, L2, L∞, each in
union-normalized and source-ink-normalized form) as a dev-side script that re-ranks
already-cached reconstruction results — zero library code touched. Run all rules over
the available corpus. Words where all rules agree are uninformative and are skipped.
Words where rules disagree — the only words where the choice has any consequence — are
reviewed **visually**, source crop beside each candidate's rendering, and the rule
whose picks match the eye across the disagreement set is adopted. The eye is the
referee because the contest is between numeric rules, so no numeric rule can judge it
without circularity, and the project's recorded principle (visual confirmation before
accepting metric conclusions) applies to choosing the metric itself.
**Caveats recorded:** the experiment runs *inside* the reconstruction review phase
(D-027), not before it — if reconstruction methods change during review, the candidates
and therefore the disagreement set change, and the experiment would have to be rerun.
The initial sample (220 words from one document) is small and its disagreement subset
smaller; the winning rule is *supported*, not proven, and the choice is revisitable
when the ground-truth corpus (D-026) widens the sample.

---

## Ground-truth corpus (July 2026)

### D-026 — Corpus solution path: born-digital PDFs, in-pipeline rasterization, PDF+txt storage
**Locked:** July 2026
**Context:** The absence of a ground-truth corpus was the project's primary standing
blocker (L-013), previously recorded as having no solution path. This decision defines
the path.
**The pipeline:**
1. Kian produces documents with ordinary human tools (word processor, LaTeX — no
   scripting required) and delivers, per document, exactly two files: the **born-digital
   text PDF** and a **plain-text file** of the intended content in reading order.
2. **Hard condition:** the PDF must retain its text layer — text stored as selectable
   text objects, not as an image of text. Export paths like "print to PDF as image" or
   flattening silently destroy the layer. Verification takes five seconds: open the PDF
   and try to select/copy a word. If text selects, the layer is intact; if the cursor
   draws a rectangle over an image, the PDF is useless for ground truth.
3. PyMuPDF reads words and their bounding boxes directly from the PDF's text layer.
   This is not OCR — no recognition step, no error model; it reads the document's own
   internal record of what text it placed where. (Established machinery: Stage 3 used
   exactly this extractor.) No tbox is ever needed from outside — ocr-render-verify computes tboxes
   itself from pixels.
4. PNG rasters are **always produced in-pipeline from the delivered PDF** (PyMuPDF
   rasterization, DPI chosen per experiment), never delivered separately. Reason:
   coordinate alignment. PDF coordinates map to raster pixels by the single factor
   DPI/72 only if the raster came from that exact PDF with no added margins, cropping,
   or resampling. In-pipeline rasterization makes alignment exact by construction and
   makes DPI a free experimental variable.
5. Tesseract reads the rasters; its output is compared word-by-word against the known
   true text; every word receives a verified label (correctly read / misread). That
   labeled set is the ground-truth corpus. Precision becomes measurable; T_pass becomes
   calibratable.
**The txt file's role:** technically redundant (the PDF's text layer is the truth) but
kept as a cheap independent cross-check against text-layer extraction quirks —
ligatures stored as single glyphs (fi, fl, ffi), hyphenation splits, unusual space
encoding. Discrepancies between txt and extracted layer are caught before they can
silently poison labels.
**Ground-truth categories (each region of each document belongs to exactly one):**
1. **Clean machine text** — true reading known from the text layer. Correct verdict:
   PASS (when reconstruction supports it).
2. **Occluded machine text** (signature/stamp/overlap over printed text) — true reading
   known, pixels corrupted. Correct verdict: AMBIGUOUS. If OCR happens to read it
   correctly anyway, a PASS is defensible but the metric should be suspicious.
3. **Non-text elements** (shapes, logos, rules, barcode-like blocks, signature images) —
   no true reading exists; anything OCR emits is hallucination. Correct verdict:
   always AMBIGUOUS. A PASS here is a precision failure, full stop.
4. **Handwriting, two deliberately distinct forms:** handwriting-*style font typed
   digitally* (in the text layer → truth known; tests OCR-garbage-vs-known-text) and
   *actual handwriting pasted as an image* (no text layer → same status as category 3).
   Both are included; they test different failure modes; each lives in its own tier.
**Why messy content is included at all:** the precision promise (never pass a wrong
word) is tested hardest by garbage — confidently emitted OCR output from regions where
no true text exists. A corpus with no garbage cannot demonstrate that ocr-render-verify refuses
garbage. Categories 2–4 are the recall-vs-precision boundary made physical.
**Tiered organization (locked):** messy categories live on dedicated documents in
dedicated tier folders, never freely mixed within a page. Consequence: "which category
is this region" is answerable at document level without per-region coordinate labeling —
the manual-labeling burden this whole approach exists to escape. Folder structure and
per-tier content specs: `docs/corpus.md` and the per-folder README files under
`dev/sample_corpus/`.
**Content variety (locked in outline, extensible):** confusable-rich codes exercising
the GCC groups (0/O, 1/l/I, G/C, 5/S, 8/B, 2/Z, 6/G; multi-character rn/m, cl/d, vv/w,
li/h), pharma-like and finance-like content (lot numbers, catalog codes, dates,
quantities with units, concentrations), fonts both inside and deliberately *outside*
the 20-font rendering pool (real documents use arbitrary fonts; testing only on
in-pool fonts would be unrealistically easy), font-size extremes (tiny text doubles as
the small-union / small-|A| population needed for the resolution analysis in D-024),
ligatures, tables, multi-column layouts, rotated text, form elements, watermarks,
low-contrast and colored text, plus at least one utterly plain control document.
**Storage rules (locked):** the corpus lives under `dev/sample_corpus/`, is private and
local-only (the project's secret dev tool — same distribution status as source-2.png:
never published, never committed to any public repository; .gitignore entries exist
preemptively). **Only PDFs and txt files are stored — never rasters.** Rasters are
derivable one command away and would permanently bloat the project zip that travels
between sessions.
**Recorded caveats:** (1) Clean synthetic rasters may under-produce OCR errors, and the
misread population is what T_pass calibration needs most; levers are low-DPI
rasterization (Stage 3 measured Tesseract at 62% agreement at 72 DPI vs 84% at
150 DPI) and — later, carefully — input perturbation in its strict sense
(transformations on the source image before extraction), which remains fully distinct
from text corruption and from RRS per the standing terminology rule. (2) The corpus is
born-digital and typographically controlled; it solves the calibration problem, not
scan/skew/photographed-document realism. Recorded as a limitation (L-017).

---

## Sequencing and shelved items (July 2026)

### D-027 — Work order: reconstruction review → GCC redesign → rename → T_pass/metric finalization → Stage 6
**Locked:** July 2026
**Decision:** The pre-Stage-6 work order is:
1. **Reconstruction review** — end-to-end review and improvement of the reconstruction
   pipeline (GPA, GPA_BL, NMw, NM, hybrid winner selection). Entry point: lay out the
   current pipeline end-to-end as a shared map before touching anything. This phase
   contains the SD-metric implementation (D-023), the union/|A| retention (D-024), and
   the winner-rule experiment (D-025).
2. **GCC redesign** — Kian has an undisclosed font-reliance redesign idea to be
   discussed and implemented here.
3. **Structural file rename** — deliberately sequenced after the GCC redesign so it is
   not done twice.
4. **T_pass operating point and metric finalization** — possible only now, because
   T_pass's safe boundary is defined against GCC's behavior (D-022, property 3).
5. **Stage 6 onward** of the testing plan. Stage 6 is explicitly not started before
   this point. Stage numbering in docs/testing_plan.md is unchanged; the phases above
   are inserted as named phases, not renumbered stages.
**Dependency logic:** the SD metric is produced by comparing source against
reconstruction, so reconstruction quality determines the entire metric distribution —
which determines whether a T_pass plateau even exists. GCC is also downstream of
reconstruction (its planned segmentation fallback leans on GPA_BL). Redesigning GCC or
fixing T_pass while reconstruction is still moving would aim at a shifting target.
**Corpus work runs in parallel:** document generation (D-026) happens on Kian's side
independently; even a small first batch widens the winner-rule experiment's sample.
**Shelved and standing items, reaffirmed with this decision:**
- **RRS (Randomization Reliability Score): remains UNDECIDED** — not built, not tested;
  final decision deliberately deferred until GCC and the other functions are fully
  redesigned. (Reaffirms D-016.)
- **The 10 perturbation types** (previously listed as locked in
  research/paper/report_organised_1.tex): **shelved, leaning toward removal**. The old
  lock is void. Final decision at the same point as RRS — after the full redesign.
- The three-concept separation stands: *input perturbation* (transformation of the
  source image before extraction), *text corruption* (randomized alteration of
  extracted text with coordinates preserved; used only for RRS), and *RRS computation*
  are distinct and must never be conflated.

---

## Input contract and unit independence

### D-028 — The unit-independence invariant: ocr-render-verify never uses a non-overlapping bbox to analyse another
**Locked:** July 2026
**Decision:** ocr-render-verify analyses each text unit from that unit's own bounding box and the
pixels inside it. The analysis of one unit must never depend on any other unit whose
bounding box does not overlap it. There is exactly one exception, stated below.
**The single exception — overlapping bboxes.** When two units' tight bounding boxes
overlap, they are not independent by construction: the same pixels belong to both, and
one unit's ink contaminates the other's crop. Resolving that contamination requires
looking at both boxes together. `resolve_bbox_overlaps()` in
`ocr_render_verify/preprocessing/tight_bbox.py` is therefore permitted to truncate one unit's tight
bbox based on another's position, but only for units that actually overlap. This is an
acceptable exception, not a violation.
**What "own pixels" includes.** Reading pixels immediately *outside* a unit's bbox is
permitted where the measurement genuinely requires local context and does not consult
any other unit's text, bbox, or verdict. The concrete case is `detect_background()`,
which samples a 1-pixel border outside the tight bbox to decide whether the crop is
dark-on-light or light-on-dark. This reads the page, not other units, and is compatible
with this invariant.
**Rationale:** ocr-render-verify is a conservative binary certifier whose hard constraint is
precision = 1.0 on the PASS class (zero false passes ever). A verdict on unit X that
depends on unrelated unit Y means X's certification can be corrupted by a property of Y
— a coupling that cannot be reasoned about, tested in isolation, or bounded. A verdict
must be defensible from the evidence inside the box it describes.
**Known violations at the time of locking (all pre-existing, all to be addressed):**
1. **Step [4], the Nelder-Mead line pass** in `ocr_render_verify/__init__.py` — calls
   `group_lines()` to decide which units share a line, then `reconstruct_line()` to
   optimise the horizontal gaps *between* those units. Marked for removal by D-030.
2. **Orientation Pass 2 consensus vote** in `ocr_render_verify/preprocessing/orientation.py` — a
   unit's orientation polarity (0 degrees vs 180 degrees, 90 degrees vs 270 degrees) is
   decided by a vote among the 30 longest words on the page, and short/indeterminate
   units are then assigned by comparing per-word IoU between the two winning consensus
   directions. Status: open, expected to change; see L-023.
**Status of the fix work:** deferred to the point in the pre-Stage-6 phase sequence
(D-027) where each affected function is reviewed. Nothing is fixed by this decision
being recorded; this entry states the rule the fixes must satisfy.

### D-029 — ocr-render-verify is granularity-blind: the input contract is text plus bbox, and ocr-render-verify never splits
**Locked:** July 2026
**Decision:** ocr-render-verify's input for each unit is a text string and a bounding box. ocr-render-verify does
not know, and must not attempt to infer, whether that unit is a character, a word, a
phrase, or a whole line. The text may contain spaces. ocr-render-verify renders the text, fits it to
the box, and compares pixels. That is the entire contract.
**ocr-render-verify never splits a unit.** It does not segment a line into words, and it must not
acquire that capability. If an OCR engine emits line-level or phrase-level units, those
units are certified as they arrive, whole.
**Consequence — recall is the caller's problem, not ocr-render-verify's.** A verdict attaches to the
unit it was computed for. A caller who supplies line-level units receives line-level
verdicts. If a caller wants word-level verdicts, the caller supplies word-level units —
by choosing a word-level engine, by splitting upstream, or by any other means of their
choosing. ocr-render-verify reports honestly at whatever granularity it is handed and expresses no
opinion about which granularity the caller should want.
**Rationale:** this is what makes engine-agnosticism (D-031) real rather than aspirational.
Any engine that can emit a text string and a bounding box is supported, with no
per-engine special-casing, because ocr-render-verify's model is indifferent to what the string
means. A splitter would import a segmentation error model into a tool whose entire
purpose is to have no error model of its own.
**Superseding note on D-020:** D-020 removed `granularity='region'` from `reconstruct()`
and left `'word'` as the only accepted value. Under D-029 the parameter name is a
misnomer — ocr-render-verify has no granularity concept to select. Whether the parameter is renamed,
repurposed, or removed is not decided here.
**Explicitly NOT decided, and NOT to be assumed:** how recall behaves when ocr-render-verify is fed
line-level units instead of word-level units. There is no data supporting any direction,
and the methods that would produce that data (GCC redesign, T_pass calibration) do not
exist yet. Recorded as an open empirical question in L-024. An earlier claim in
discussion that line granularity *systematically* lowers recall was withdrawn as
unfounded: it assumed the per-character probability of an AMBIGUOUS verdict is
independent of unit size, which is unsupported and is contradicted in direction by D-024's
own reasoning (small units have small unions, so a handful of pixels swings the
Substitution and Deletion values hard; larger units may therefore produce *better*
conditioned metrics and *fewer* spurious AMBIGUOUS verdicts).

### D-030 — Step [4], the Nelder-Mead line pass, is marked for removal
**Locked:** July 2026 (decision to remove; execution deferred)
**Decision:** The line-level reconstruction pass — step [4] of `reconstruct()` in
`ocr_render_verify/__init__.py`, comprising `group_lines()` from
`ocr_render_verify/preprocessing/line_grouping.py` and `reconstruct_line()` from
`ocr_render_verify/reconstruction/nm.py` — is poor design and will be removed. Execution happens when
the pre-Stage-6 reconstruction review (phase P-1, D-027) reaches it, not before.
**Reason:** it violates D-028 at the root. `reconstruct_line()` does not render a line
string; it accepts `line_units: List[TextUnit]` and optimises a Nelder-Mead parameter
vector of `[x_start] + init_gaps`, where `init_gaps` holds the horizontal gaps *between*
consecutive units (`nm.py`, approximately lines 235-240). Producing those gaps requires
knowing that several units belong to one line — which requires knowing that units are
words and that words compose into lines. Under D-029 ocr-render-verify has no such knowledge.
**What removal takes with it — dependent code that must be resolved at execution time:**
- `group_lines()` currently runs even when `line_method='none'`, purely to assign
  `_line_idx` to each unit.
- `weight_map` is keyed by `_line_idx` and populated only by `reconstruct_line()`, which
  returns a per-line `weight` value ('regular' / 'bold' / 'none').
- `WordResult.weight` and `WordResult.line_idx` in `ocr_render_verify/types.py` are fed from the
  above and are read by `ocr_render_verify/output/export.py` and `ocr_render_verify/output/visualise.py`.
  Font weight is currently a line-level property with no per-unit source; if it is still
  wanted after removal, it needs one.
- The `line_method` parameter of `reconstruct()` ('NM' | 'none') loses its purpose.
**Beneficial side effect — the ungated incumbent disappears.** In the current per-word
hybrid pass (step [5]), the winner variable is seeded unconditionally with the step [4]
line result, and the `triple_reject_threshold` reject box is applied only to the GPA,
GPA_BL, and NMw challengers. The line result therefore holds a default seat it never has
to defend, and can win with a Substitution or Deletion value above the reject threshold
that would disqualify any challenger. Removing step [4] removes that asymmetry: every
candidate becomes a peer subject to the same reject box. See L-019.
**Note on scope:** GPA, GPA_BL, NMw, and NM are all expected to be modified and improved
during phase P-1. None of them is locked. This decision concerns only the *line-level*
pass and its cross-unit gap optimisation.

### D-031 — ocr-render-verify ships as a public open-source library; engine-agnosticism is a required property
**Locked:** July 2026
**Decision:** ocr-render-verify will be published as an open-source library on GitHub for public
download and use. It is not a hosted service and there is no committed stable public
API; pre-1.0 breaking changes are acceptable. The practical constraint of going public
is that other people's saved extraction JSON files will depend on the input schema, so
schema churn becomes expensive once users have data — not because any API contract is
frozen.
**Engine-agnosticism is a required property, not an aspiration.** Any extraction engine
that can emit a text string and a bounding box must work with ocr-render-verify, with no per-engine
special-casing in the certification path. A property that has only ever been exercised
against one engine is not a demonstrated property.
**Rationale for the strict form:** ocr-render-verify certifies OCR output. A certifier that only
functions on the output of a single engine is not a certifier of OCR; it is a Tesseract
accessory. The claim in the target paper (IJDAR — International Journal on Document
Analysis and Recognition) depends on the general form.
**NOT decided:** which engines ocr-render-verify ships adapters for, whether ocr-render-verify runs engines
itself at all or only consumes their JSON output, and whether adapters are optional
install extras. Candidate engines raised in discussion, with no commitment: Tesseract,
EasyOCR, PaddleOCR, Marker (the Datalab PDF pipeline; note the underlying detection
model is line-level), and user-supplied JSON. PyMuPDF must not be dropped from whatever
list results — it is not an OCR engine, but it is the ground-truth extraction path the
entire corpus depends on (D-026).
**Constraint on any engine-integration work:** the project deliberately purchased
cross-platform reproducibility with a 20-font bundled pool and a no-system-fallback rule
(Stage 0b). Engines such as EasyOCR and PaddleOCR carry deep-learning runtime
dependencies. Whether they install and behave identically on the project's two target
environments (Linux/Python 3.10+ and Windows/Python 3.14) is unverified and must be
checked before any of them is designed into the core.

---

## Plan numbering, and the Step 1 input contract

### D-032 — Plan renumbering: one forward noun ("Step"), flat 1..14, history frozen
**Locked:** July 2026
**Decision:** The plan in `docs/testing_plan.md` uses a single forward-looking noun,
**Step**, numbered flat (1, 2, 3 …) with sub-steps as N.N (1.1, 1.2 …). "Phase" and the
`P-N` prefix are retired. "Stage"/`Stage N` is retired for all future work.
**Three rules:**
1. **Completed work is never renumbered.** Stages 0, 0b, 1, D-A, 2, 3, 4 and 5 are
   complete and keep their original names permanently. 34 files on disk encode those
   numbers (`tests/integration/test_stage1.py`, `test_stage2.py`, `test_stage3.py`,
   `test_stage5.py`, `dev/stage3_extract.py`, `dev/stage3_crops.py`, and 26 files under
   `dev/results/` named `stage1_*`, `stage2_*`, `stage3_*`), and roughly 105 references
   exist across `docs/`. Renaming those files is itself Step 8 (structural rename), so
   renumbering now would do the work twice.
2. **The pipeline inside `reconstruct()` is named, never numbered.** The `[1]`..`[10]`
   comment labels in `ocr_render_verify/__init__.py` are retired. Two reasons. First, they collided
   with plan numbers: in the July 2026 design session "P-1" (the phase) and "step [1]"
   (the pipeline stage) were confused for one another, by both parties. Second, the
   numbering is unstable — D-030 removes the line pass, which silently shifts every
   pipeline number after it, so any document referring to "step [5]" would become quietly
   wrong. Use names: *the loader, the tbox pass, the orientation pass, the line pass, the
   hybrid pass, the GCC pass, the metrics pass.*
3. **Decision IDs (`D-0XX`) and limitation IDs (`L-0XX`) are untouched.** They are
   append-only stable identifiers, never renumbered. Note this scheme removes a real
   collision: the old plan's documentation stages `D-A` and `D-B` shared the `D-` prefix
   with decision IDs while meaning something completely different.
**Mapping (permanent, recorded in full in `testing_plan.md`):** old Phase P-1 → Steps 1–6;
P-2 → Step 7; P-3 → Step 8; P-4 → Step 9; Stages 6.1–6.10 → Steps 10.1–10.10; Stage 7 →
Step 11; Stage 8 → Step 12; Stage D-B → Step 13; Stage 9 → Step 14.
**Scope correction recorded by this renumbering:** D-027 defined Phase P-1 as the
reconstruction review covering GPA, GPA_BL, NMw, NM and hybrid winner selection. In
practice the review was run as a walk through the entire pipeline starting from document
loading — which is wider than D-027's text, and includes work (the input contract) that
D-027's P-1 did not mention at all. Steps 1–6 record the wider scope explicitly rather
than leaving the plan and the practice disagreeing.
**Relationship to D-027:** D-027 stated "Stage numbering is deliberately unchanged … so
that no stage reference anywhere else in the project goes stale." That reasoning is
preserved, not reversed: completed stages are still not renumbered, for exactly that
reason. What changes is that *future* work gets a clean scheme instead of inheriting a
broken one.

### D-033 — The Step 1 input contract: a JSON file of `schema_version` plus `units[{text, bbox_norm}]`
**Locked:** July 2026
**Decision:** ocr-render-verify's input is two separate files: a **source** (image, PDF, or other
raster-able format) and a **JSON file** carrying the extracted text. The JSON input format
is:
```json
{
  "schema_version": 1,
  "units": [
    {"text": "Certificate", "bbox_norm": [0.121, 0.084, 0.310, 0.112]},
    {"text": "of",          "bbox_norm": [0.318, 0.084, 0.349, 0.112]}
  ]
}
```
**Only `text` and `bbox_norm` are read from each unit. Every other key is dropped at the
door**, silently and by design, so that a user cannot unintentionally disturb ocr-render-verify by
including extra fields. A unit is a text string (which may contain spaces) and a rectangle.
**`bbox_norm` is normalised to [0,1]**, not pixels, and is a rectangle `[x0, y0, x1, y1]`
— not a polygon. Normalisation is required by D-037: the user chooses the rasterisation
DPI, so pixel coordinates would bind a JSON file to one raster and break the moment the
same file was used at a different DPI. Normalised coordinates survive every DPI.
**`schema_version` is a single integer meaning "this file follows input format number N."**
Its purpose is that the format will change — for example if the polygon question (deferred,
see below) is ever resolved and `bbox_norm` gains a successor — and at that point users
will hold files on disk that ocr-render-verify did not write. With a version, ocr-render-verify knows what it is
reading, and can either handle an old format or say precisely which converter to run.
Without one, ocr-render-verify must sniff key names and guess, and guessing produces a wrong answer
with no error raised.
**Deferred, explicitly:** four-point polygons. Every neural OCR engine (EasyOCR,
PaddleOCR, docTR, and the major cloud vision APIs) emits four-point quadrilaterals rather
than axis-aligned rectangles; Tesseract and PyMuPDF are the outliers in emitting rects.
ocr-render-verify's contract is rectangles, and the **adapter flattens the quad to its axis-aligned
bounding box**. This is exact for unskewed text (the quad already *is* an axis-aligned
rectangle, so its bounding box is itself) and lossy for skewed text, where the bounding
box inflates: approximately 2.2x the ink area at 5 degrees of skew, 4.4x at 15 degrees,
6.8x at 30 degrees, for a 400x30 pixel line. Kian's stated position: addressing this
properly requires rotating the text, and most of ocr-render-verify's tooling relies on `rp` (row
profile) and `cp` (column profile), which only make sense for horizontal and vertical
text. Deferred to a later Step or a later version; a visual example is wanted before
deciding. Related: `ocr_render_verify/preprocessing/orientation.py` buckets orientation into
{0, 90, 180, 270} degrees only, so a quad at an arbitrary angle has nowhere to go in the
current scheme regardless.

### D-034 — ocr-render-verify never runs an extraction engine in the certification path; engines are adapters that write JSON
**Locked:** July 2026
**Decision:** `reconstruct()` and everything on the certification path consume a JSON file
and never invoke an OCR or extraction engine. ocr-render-verify **may** offer the user the option to
run an engine as a **separate step**, but that step's output is a **JSON file written to
disk**, which is then read back as input. The engine never hands units directly to the
evaluator. Two commands; the file on disk is the seam.
**Rationale:** the extraction JSON becomes a frozen artifact that can be inspected,
diffed, cached, shared, and re-run against months later. If an engine fed the evaluator
in-memory, ocr-render-verify's output would silently depend on the engine's version and platform —
destroying exactly the cross-platform reproducibility the project bought with the 20-font
bundled pool and the no-system-fallback rule (Stage 0b). It also means tests need no
engine binaries, and it makes engine-agnosticism (D-031) structural rather than a promise:
ocr-render-verify cannot special-case an engine it does not run.
**Precedent:** the project already worked this way in practice before this was locked.
`dev/sort_words.py` loads pre-computed JSON with no live Tesseract, and
`dev/results/source-2_tesseract_word.json` is a committed extraction artifact.
**Launch adapters — three, and the third is chosen to stress the contract:**
1. **Tesseract** — word-level, axis-aligned rectangles.
2. **PyMuPDF** — not an OCR engine; reads a born-digital PDF's text layer. Retained
   because it is the ground-truth extraction path the corpus depends on (D-026). Note its
   measured error floor, L-022.
3. **EasyOCR** — chosen deliberately over PaddleOCR because it differs from the other two
   on *both* axes that matter: it returns line- or phrase-level units, and it returns
   four-point polygons. A third word-level axis-aligned engine would prove nothing, since
   the contract would never be stressed. PaddleOCR was rejected as the third because it
   drags the PaddlePaddle runtime and has historically been slow to support new Python
   releases, and the project targets Windows/Python 3.14. Engine-agnosticism is proved by
   *diversity* of engines, not by count.
**Why an adapter is needed at all, for every engine:** no common JSON format exists.
Tesseract's `image_to_data` emits TSV; PyMuPDF's `get_text("words")` emits tuples;
EasyOCR emits `(4-point polygon, text, confidence)`; PaddleOCR emits
`[[4 points], (text, confidence)]`. The only real OCR interchange standards, hOCR and
ALTO, are XML rather than JSON. And critically **no engine emits normalised coordinates**
— they all emit pixels. So "a format engines can generate with ease" cannot mean "a format
an engine emits natively"; it means a format small enough that an adapter is roughly five
lines. That is the design target the contract in D-033 meets.
**Future engines** are added as further adapters without touching the certification core.

### D-035 — Input is read-only: ocr-render-verify never writes to the caller's data, and the input format is not the output format
**Locked:** July 2026
**Decision:** ocr-render-verify copies the loaded units into its own working state and never writes to
the caller's dictionaries or list. Everything ocr-render-verify computes — tight bounding box,
orientation, chosen method, and so on — lives on ocr-render-verify's own object.
**The defect this fixes:** `reconstruct()` currently mutates its input in place.
`add_tight_bboxes()` in `ocr_render_verify/preprocessing/tight_bbox.py` documents this plainly ("Add
`tbox` to each TextUnit in-place. Returns the same list"), `resolve_bbox_overlaps()`
writes `bbox_overlap_resolved` and `bbox_overlap_partial` and truncates `tbox`,
`add_orientations()` writes `orientation_deg` and `orientation_phase`, and
`ocr_render_verify/__init__.py` writes `_line_idx` and `_method`.
**Correction, recorded July 2026 (v0.16.6):** an earlier version of this entry stated that
`ReconResult.units` is the caller's own list object. That is **wrong**, and was verified
empirically rather than reasoned about. `ocr_render_verify/__init__.py` rebinds `units = list(units)`
before the pipeline runs, so the *list* is a shallow copy and `result.units is units`
evaluates to **False**. What is shared is the *dictionaries inside it*:
`result.units[0] is units[0]` evaluates to **True**. The mutation is therefore real but
operates on the caller's dicts, not the caller's list. Measured on a two-key input dict
`{'text', 'bbox_norm'}`, the caller's dict afterwards holds seven keys: `text`,
`bbox_norm`, `tbox`, `orientation_deg`, `orientation_phase`, `_line_idx`, `_method`. A
caller serialising their own extraction file afterwards writes ocr-render-verify's internals into it.
Note for the implementer: that `list(units)` rebinding is load-bearing and must survive
any refactor of the loader.
**The deeper problem it fixes:** with input and computed state sharing one dictionary,
nothing can tell whether a key was supplied by the caller or computed by ocr-render-verify. The
symptom is the `u.get('tbox', u['bbox_norm'])` fallback pattern, which appears at roughly
six call sites — each one is the code asking "has this been computed yet?", a state
machine hidden in a dict. Under this decision the fallback disappears: ocr-render-verify's unit always
has a tbox by the time anything reads it, because ocr-render-verify put it there.
**Input format is not output format.** These are two distinct files and must not be
conflated. The input format is D-033. The output format is whatever
`ocr_render_verify/output/export.py` writes — currently a run report. The confusion is live and
concrete: `dev/results/source-2_tesseract_word.json` is an `export.py` output being read
back as input by `dev/sort_words.py`, which is why the input format was never defined at
all — it was simply "whatever `export.py` happened to write."
**Two defects in the current output format, both to be fixed when it is redefined:**
- `export.py` serialises the same 220 words **twice**, as `words` (the metrics view, from
  `result.words`) and as `units` (the mutated-input view, from `result.units`). Both
  arrays carry `text` and `bbox_norm`. This redundancy is why "which array does ocr-render-verify
  read?" was ambiguous.
- The committed file carries `tight_bbox_norm` — the **pre-Stage-0 name for `tbox`**. It
  predates the rename, was never regenerated, and has sat there under a dead key name that
  no current code reads. Under D-033's drop-everything-else rule this becomes inert
  automatically.

### D-036 — Uncertifiable input receives a verdict; only unreadable input raises
**Locked:** July 2026
**SUPERSEDED IN PART, July 2026 (v0.16.8) — read D-043 instead.** The rule below stating
that an empty or zero-area `bbox_norm` yields an AMBIGUOUS verdict is **reversed**: those
now yield an AMBIGUOUS verdict *with a specific numbered A-code*, and the open `x0 > x1`
edge is resolved. The principle that separates the two outcomes was not stated in this
entry and is stated in D-043. The rest of this entry stands.
**Decision:** ocr-render-verify always returns a verdict for every unit it can form. It does not
refuse to answer.
- **Empty `text`, or empty/zero-area `bbox_norm`** → the unit receives an **AMBIGUOUS**
  verdict, with the reason recorded. These are well-formed absences, not malformations,
  and the negative verdict class already carries a mandatory explanation, so "empty text"
  and "empty bbox" are simply two more reasons.
- **Structurally unreadable input** → raise. The JSON will not parse; `units` is not a
  list; `bbox_norm` is not four finite numbers; `schema_version` is unknown. ocr-render-verify cannot
  form a unit at all, so there is nothing to return a verdict about. The error names the
  offending unit's index, at load time — not two hundred lines deeper as a numpy shape
  error.
**Rationale:** a certifier's safe answer is "I cannot certify this, and here is why". That
answer is available for empty text and empty boxes, and it preserves the precision = 1.0
constraint trivially, since such a unit is never PASSed. It is not available when no unit
exists to certify.
**Unresolved edge, deliberately left open:** `bbox_norm = [0.9, 0.1, 0.2, 0.8]`, where
x0 > x1. That is malformed rather than empty. Claude's recommendation on record is that it
should raise; not ruled on.
**Current behaviour being replaced:** `ocr_render_verify/__init__.py` does
`hybrid_units = [u for u in units if u.get('text', '').strip()]`, which filters empty text
out of the hybrid pass only. Such units still receive a tbox, an orientation, and word
metrics — a half-state with no verdict semantics at all.

### D-037 — Source handling: separate file, PDF supported, DPI user-selectable with 300 default
**Locked:** July 2026
**Decision:** The source is a **separate file** from the JSON — an image, a PDF, or
another raster-able format. ocr-render-verify takes the source and the JSON and evaluates.
**Rasterisation DPI is chosen by the user, defaulting to 300.** ocr-render-verify is to be tested
across different DPI values.
**Consequence not yet implemented:** `reconstruct()` currently does
`Image.open(source_img).convert('RGB')` and accepts `str | PIL.Image | np.ndarray`. A PDF
will not open through that path. PDF support means ocr-render-verify rasterises, which means ocr-render-verify
owns the DPI choice. This connects to the corpus design (D-026), where rasters are
produced in-pipeline and never delivered, and DPI is a free variable.

### D-038 — Removals locked at Step 1
**Locked:** July 2026 (decisions; execution is Step 1 work and requires separate approval)
**EXECUTION STATUS, updated v0.16.6 (July 2026):** the five *code* removals are DONE —
`granularity`, `extractor`, `_SUPPORTED_EXTRACTORS`, `_normalise_units`, and `model` are
gone from `ocr_render_verify/__init__.py`, `ocr_render_verify/types.py`, `ocr_render_verify/output/export.py`,
`ocr_render_verify/output/visualise.py`, `dev/replay.py`, and `dev/run_ocr_render_verify.py`. Full suite green
(145 passed, 9 skipped). The three *JSON-key* removals — `conf`, `region`, `block_num` —
are NOT done and cannot be: they are not code, they are keys that the loader will drop at
the door under D-033, and no loader exists yet. This distinction was not drawn when this
entry was first written.
**Two things learned during execution, recorded because they generalise:**
1. `ocr_render_verify/__init__.py` contained `units = _normalise_units(list(units), extractor, page_w,
   page_h)`. Deleting `_normalise_units` naively would have deleted the `list(units)`
   shallow copy with it and silently changed what `ReconResult.units` is. The line was
   replaced with `units = list(units)`. A no-op wrapper can still carry a load-bearing
   argument.
2. The case-insensitive verification grep mandated by the D-019 correction lesson caught
   **three residual references that a hand-written blast-radius assessment had missed**,
   including one inside `ocr_render_verify/` itself: `ocr_render_verify/output/visualise.py` rendered the banner
   `f'Reconstruction (Model {result.model})'`, and `dev/run_ocr_render_verify.py` printed
   `result.extractor` and `result.model`. All three would have raised `AttributeError` at
   runtime, and **no test would have caught any of them** — `test_export.py` and the
   visualise tests are empty placeholders (D-039). This is direct evidence for D-039's
   claim that the project has no coverage of the code being changed.
**Baseline verification: PASSED (July 2026).** Linux `dev/replay.py`: page IoU
**0.651402** exact against baseline, 220 words, GPA=138/GPA_BL=3/NM=37/NMw=42 exact — "All
metrics match baseline". The five removals are behaviourally inert as claimed.
**Correction, v0.16.9:** this note originally read "Windows: page IoU 0.648300, matching
its own recorded platform baseline." There is no Windows platform baseline. The 0.648300
figure was `dev/replay.py` reading its UTF-8 input through the cp1252 locale codepage —
see the rewritten L-025. The Windows run did confirm the removals were inert, because it
was self-consistent with earlier Windows runs carrying the same bug, but it was not
matching a baseline. With the encoding fixed, Windows produces 0.651402 like everything
else.
**A blast-radius failure, recorded because it generalises.** The disclosure given before
this change stated "Tests: zero reference any of the five." **That was false.**
`tests/integration/test_stage1.py` passed `extractor='tesseract'` into its fixture, and
removing the parameter broke 8 of its 9 tests with
`TypeError: reconstruct() got an unexpected keyword argument 'extractor'`. The claim was
based on grepping `tests/` for `granularity` (genuinely absent) and never grepping
`tests/` for `extractor`. **The full suite reported green throughout**, because those 9
tests were silently skipping for want of `dev/source/source-2.png`. The breakage surfaced
only when Kian supplied `source-2.png` afterwards. Two lessons: a partial grep is not a
blast radius, and a green suite proves nothing when tests skip — the skip count must be
read alongside the pass count. This is D-039's coverage finding demonstrated on the very
first code change made after it was written.
**The regression net now runs in the sandbox.** With `source-2.png` present the full suite
is **154 passed, 0 skipped, 0 failed** — the first time it has ever fully run. Future
changes in Steps 4-6 can be checked against the 220-word baseline before reaching Kian's
machine. Note `source-2.png` is a proprietary third-party document (a vendor certificate
of quality); it is not shipped in delivered zips and is supplied locally.
The following are to be removed. Each is listed with why it is dead.
- **`granularity` parameter of `reconstruct()`** — D-020 left `'word'` as the only accepted
  value; D-029 makes ocr-render-verify granularity-blind, so there is no granularity concept left to
  select and the parameter is a misnomer. Kian's ruling: remove entirely. Sites:
  `ocr_render_verify/__init__.py` (signature default, the ValueError guard, the `ReconResult`
  construction), `ocr_render_verify/types.py` (`ReconResult.__init__` parameter, attribute assignment,
  docstring — this is a **breaking constructor signature change**),
  `ocr_render_verify/output/export.py` (drops the `'granularity'` key from exported JSON). **No test
  references it.** Not to be confused with `ocr_render_verify/metrics/pixel.py`'s `level` parameter
  (profile granularity: word/line/region/page), which is a different concept and stays.
- **`_SUPPORTED_EXTRACTORS`** (`{'tesseract', 'pymupdf', 'custom'}`) and the **`extractor`
  parameter** — nothing computes with `extractor`; it is validated, stored on
  `ReconResult`, exported, and read by no logic. Worse, the guard
  `if extractor not in _SUPPORTED_EXTRACTORS: raise ValueError` means a user running
  EasyOCR and passing `extractor='easyocr'` gets a crash — a hardcoded three-engine
  allowlist inside a library whose stated property (D-031) is that any engine emitting
  text and a bbox must work. It is a live contradiction in the code, not merely dead
  weight.
- **`_normalise_units(units, extractor, page_w, page_h)`** (`ocr_render_verify/__init__.py`, currently
  `return units`) — the per-engine coordinate-normalisation hook. D-034 kills its purpose:
  the JSON already carries `bbox_norm`, already normalised, and the adapter that wrote the
  file did the normalising.
- **`model`** — `ocr_render_verify/types.py` documents it as "model : int — always 5 (current locked
  model)" and `ocr_render_verify/__init__.py` hardcodes `model=5`. Never varied, never read, never
  computed with. A fossil from the earlier numbered-model era.
- **`conf`** (unit-level) — removed from the contract. Confirmed dead: no code anywhere in
  `ocr_render_verify/` reads `['conf']` or `get('conf'`. Kian's ruling: "remove conf, there is no need
  to keep it." Note this forgoes a possible future use — carrying per-engine confidence
  would let the project demonstrate its central empirical finding (Tesseract reads a trademarked product name
  wrong at 92% confidence and reads 25.0 correctly at 64%; confidence swings 31 points on
  identical pixels depending on surrounding context) across several engines rather than
  one. Recorded here so the tradeoff is visible if it is ever reconsidered.
- **`region`** (unit-level string key) and **`block_num`** — both carried in the committed
  extraction JSON and read by no code anywhere. They go with the drop-everything-else rule
  automatically.
**Not decided:** the **`regions`** parameter of `reconstruct()`
(`Optional[Dict[str, List[float]]]`, mapping a region name to a bbox, used to compute
per-region metrics and assign words to regions by centroid). It is `{}` in the committed
file and is a reporting convenience unrelated to certification. Keep-or-cut is open.

### D-039 — Test suite strategy: keep the foundation, do not delete-and-rewrite
**Locked:** July 2026
**Decision:** The existing test suite is **not** deleted and rewritten. The 87 foundation
tests are kept untouched. New tests are written as each piece settles, not before it and
not in one bulk pass after.
**The finding that settles it — 11 of the 18 test files are empty placeholders**, 6-9 line
docstring stubs saying "Write unit tests here": `test_gpa.py`, `test_nm.py`,
`test_optimizer.py`, `test_gcc.py`, `test_pixel.py`, `test_tight_bbox.py`,
`test_orientation.py`, `test_line_grouping.py`, `test_matching.py`, `test_export.py`,
`test_types.py`, `test_pipeline.py`. The real 154 are: `test_imaging.py` 56,
`test_rendering.py` 31, `test_stage2.py` 31, `test_stage3.py` 18, `test_stage5.py` 9, and
`test_stage1.py` 9 (which skip everywhere `dev/source/source-2.png` is absent).
**Consequences:**
1. There is **nothing meaningful to delete**. Removing `granularity` breaks zero tests —
   no test references it. Removing the line pass (D-030) breaks zero tests —
   `test_nm.py` and `test_line_grouping.py` are empty. The redesign does not collide with
   the suite, because the suite does not cover the code being redesigned.
2. **The 87 foundation tests must be kept.** `test_imaging.py` and `test_rendering.py`
   cover pure functions on arrays — `binarise`, `detect_background`, `baseline_row`, `cp`,
   `cp_runs`, `rp`, `rgb_to_mask`, `render_char`, `render_word`. No decision in the July
   2026 session touches any of them. They are the project's only solid floor and are
   precisely the class of test that catches the binarisation-polarity failure that once
   produced an incorrect IoU of 0.348 on a two-letter word.
3. **Do not write the new suite after the redesign.** A suite written after GPA is
   rewritten is derived from the rewritten GPA: it passes by construction and proves only
   that the code does what the code does. Tests predating a change are the only ones that
   can reveal that behaviour moved when nobody intended it to.
**The real gap, recorded:** there is **zero unit coverage** of everything Steps 4-6 are
about to change (GPA, NM, the optimizer, the winner rule, the metrics) and zero coverage
of GCC, the project's headline contribution. The only characterisation test is the 220-word
baseline (page IoU 0.6514 Linux / 0.6483 Windows, method distribution
GPA=138/GPA_BL=3/NM=37/NMw=42, canvas checksum 124472), and it lives in the 9 `test_stage1`
tests that skip anywhere `source-2.png` is absent — so the regression net for the riskiest
work in the project currently runs on exactly one machine.

### D-040 — The negative verdict class keeps the name AMBIGUOUS
**Locked:** July 2026
**Decision:** The two verdict classes remain **PASS** and **AMBIGUOUS**. A proposal to
rename AMBIGUOUS to ABSTAIN was considered and declined by Kian.
**Recorded so it is not re-litigated.** The arguments made for ABSTAIN, none of which
carried: that AMBIGUOUS makes a claim about the *word* while ocr-render-verify can only support a
claim about itself (when the Glyph Confusability Check finds a confusable neighbour
fitting the pixels at least as well, what is ambiguous is the evidence, not the text);
that "abstain" is the established term in the selective-classification / classification-
with-a-reject-option literature and would place the work for an IJDAR reviewer; that the
Prairie Python talk narrative already says "abstention"; and that it is two syllables
against four. The decision stands regardless: AMBIGUOUS is the name.
**Cost of a future reversal, if it is ever reopened:** 33 code sites across
`ocr_render_verify/__init__.py`, `ocr_render_verify/certification/gcc.py`, `ocr_render_verify/output/visualise.py`, and
`ocr_render_verify/config/gcc_config.yaml`, over four identifiers (`AMBIGUOUS` 20, `is_ambiguous` 7,
`ambiguous_flags` 3, `ambiguous` 3); plus 56 references across `docs/`. Note it could
**not** be done as a blanket find-and-replace: `decisions.md` is append-only and
non-destructive, so rewriting AMBIGUOUS inside D-021 would falsify what was actually
decided in July 2026; `glossary.md` grows and never shrinks, so AMBIGUOUS would become a
retired term with a pointer rather than a deletion; and `research/reports/` is a sealed
archive. If reopened, it belongs in Step 8 (structural rename).

### D-041 — VOID. The cross-platform reconstruction divergence is deferred to Step 4
**Locked:** July 2026. **VOIDED July 2026 (v0.16.9) — there was nothing to defer.**
**Why it is void:** this decision deferred the platform divergence to Step 4 on the
grounds that it was a font and rasteriser question, and rendering is reconstruction. That
premise was false. The root cause was `dev/replay.py` line 82 reading a UTF-8 extraction
file with `open(_REF_JSON)` and no `encoding=` argument, so Python on Windows decoded it
through the cp1252 locale codepage and every non-ASCII word arrived mojibake before ocr-render-verify
saw it — a product name ending in `™` (5 characters) came to end in `â„¢` (7 characters). ocr-render-verify then faithfully
reconstructed the wrong string. Proven by reproducing the entire Windows result on Linux
via a one-line encoding change. Fixed in v0.16.9. See the rewritten limitation L-025.
**What this means for Step 4:** the font and cross-platform item is removed from its scope.
ocr-render-verify is platform-invariant; there is one baseline (page IoU 0.651402,
GPA=138/GPA_BL=3/NM=37/NMw=42) on every platform. macOS needs no separate investigation on
this account, as it defaults to UTF-8 like Linux. Anything Step 4 does about fonts should
be motivated by new evidence, not by this entry.
**Lesson recorded, because it is the point of keeping this entry rather than deleting it:**
a decision is only as good as the finding it rests on. This deferral was reasonable given
what was believed, and wrong given what was true. The finding it rested on carried its own
refutation — "all three affected words are non-ASCII" — which was written down, called
"the strongest available clue about the mechanism", and then reasoned past in favour of a
font hypothesis that did not explain why only non-ASCII words were affected.
**Superseded text follows, retained for the record:**
**Decision:** The finding that reconstruction is not platform-invariant (limitation L-025:
page IoU 0.651402 on Linux vs 0.648300 on Windows, with three non-ASCII words — a trademarked product name,
`121°C`, and an em dash — selecting different reconstruction methods) is **not addressed
now**. It is deferred to **Step 4 (Reconstruction methods)**, where the font question and
the Linux / Windows / macOS question are to be addressed together.
**Kian's reasoning:** the divergence is a rendering problem, and rendering is
reconstruction. Addressing it in isolation would mean touching the same code twice — the
same sequencing logic that placed the structural rename (Step 8) after the GCC redesign
(Step 7).
**macOS is explicitly in scope for that work** and is currently entirely unmeasured — no
baseline exists and the library has never been run there. D-031 makes ocr-render-verify a public
library, so macOS users are expected.
**Also deferred with it:** `dev/replay.py`'s Linux-only baseline constant, and its
aggregate-count method check that can miss compensating per-word flips (limitation L-026,
items 2 and 3).
**Explicitly NOT part of this deferral, and still open as a separate question:**
`replay.py`'s `UnicodeEncodeError` crash on redirected output (L-026 item 1). That defect
has nothing to do with fonts, platforms, or reconstruction — it is `─`, `✓` and `→`
printed against Windows' cp1252 codepage — and it blocks the project's agreed convention
of returning results as a redirected log file. Raised for a separate ruling; not decided.

### D-042 — The transitional dict shim in reconstruct(), and its scheduled deletion
**Locked:** July 2026 — **THIS IS SCAFFOLDING WITH A DEATH DATE. DELETE IT AT STEP 6.**
**What it is:** one line in `reconstruct()` in `ocr_render_verify/__init__.py`:
```python
units = [u.to_dict() for u in live_units]    # SHIM — DELETE AT STEP 6
```
`_ingest()` returns validated `Unit` objects. The pipeline below that line still reads
units as dictionaries at roughly 81 call sites, so the shim converts back.
**Why it exists rather than converting the 81 sites now.** The sites are distributed
`orientation.py` 30, `__init__.py` 26, `tight_bbox.py` 8, `nm.py` 6, `pixel.py` 6,
`visualise.py` 3, `line_grouping.py` 2. Kian has confirmed `orientation.py` will be
**rewritten** at Step 3, and `nm.py`'s line pass is deleted at Step 4.1 (D-030).
Converting those 36 sites now means editing code that is about to be replaced — patching
in order to avoid a patch. This is the same sequencing logic that placed the structural
rename at Step 8 rather than earlier.
**What the shim does NOT compromise.** The dicts it produces are freshly minted by
`Unit.to_dict()` and are owned by ocr-render-verify, so the pipeline writing `tbox`, `orientation_deg`,
`_line_idx` and `_method` onto them cannot reach caller data — the read-only guarantee
(D-035) holds fully. Validation cannot be bypassed, because there is no way to construct a
`Unit` without running its constructor. Extra keys are already dropped, because
`Unit.from_raw` reads exactly two keys.
**What it does compromise, stated plainly.** For Steps 1 through 5 ocr-render-verify has a typed,
validated boundary and an untyped dict interior. The `Unit.verdict` and `Unit.reason`
fields do not survive the shim, so A-codes concluded at the door are recorded on the Unit
objects in `ReconResult.all_units` but do not reach `WordResult` — which has no verdict
field at all (see the note in D-043). Wiring verdicts through to the per-word result and
the report is Step 6 work.
**How it dies:** by attrition, not by a future decision. Step 3 rebuilds `orientation.py`
to take `Unit` objects — 30 sites gone. Step 4 rebuilds `nm.py` — 6 more. Steps 5 and 6
take the metrics and `__init__.py` itself. When the last module accepts `Unit` directly the
shim line is deleted.
**Three independent reminders exist so this cannot quietly become permanent:** the comment
at the line itself, a row in `docs/status.md` tracking sites remaining, and this entry.

### D-043 — The E/A/C code registry: every AMBIGUOUS verdict carries a numbered reason
**Locked:** July 2026
**Decision:** Every AMBIGUOUS verdict is accompanied by exactly one code from a numbered
table. The code identifies which specific check concluded the text could not be certified.
The table lives in `ocr_render_verify/codes.py`. Three families:
- **E-codes — exceptions, file level.** The file is not an ocr-render-verify input file. Raises
  `OcrRenderVerifySchemaError`. Nothing runs, no output is produced. E1 invalid JSON, E2 top level
  not an object, E3 `schema_version` missing, E4 `schema_version` unrecognised, E5 `units`
  missing, E6 `units` not a list, E7 a member of `units` is not an object.
- **A-codes — AMBIGUOUS, concluded at the loader.** Unit-level input defects; no pixel is
  examined. A1 text empty, A2 `bbox_norm` missing, A3 `bbox_norm` null, A4 not four values,
  A5 contains a non-finite number, A6 `x0 >= x1`, A7 `y0 >= y1`, **A8 permanently
  reserved and never emitted**, A9 outside [0,1], A10 text key missing, A11 text not a
  string.
- **C-codes — AMBIGUOUS, concluded after examination.** Empty at the time of writing;
  populated as reconstruction (Steps 4-6) and the Glyph Confusability Check (Step 7) are
  built.
**THE TABLE GROWS AND MUST BE EXPANDED AS WORK CONTINUES.** Whenever a new way of
concluding AMBIGUOUS is added anywhere in the library, a code is appended in the same
change. This is normal and expected, not an exception.
**NUMBERS ARE PERMANENT AND ARE NEVER RENUMBERED OR REUSED.** A published code keeps its
number forever, even when retired, and even when the resulting grouping is untidy. A user
reading "A9" in a report produced by an older build must be able to look it up. Tidy
grouping is documentation; stable numbers are a contract. **A8 is the worked example**: it
originally meant "zero area", which turned out to be fully subsumed by A6 — a box such as
`[0.5,0.5,0.5,0.5]` has `x0 == x1` and trips A6 first — so A8 is unreachable. It is
retained as a permanent reservation rather than recycled. A10 and A11 (text key missing,
text not a string) are appended out of thematic order for the same reason: A1 is also
about text, but appending is correct and renumbering is not.
**THE A/C SPLIT IS NOT TWO KINDS OF VERDICT.** There is exactly one AMBIGUOUS. Kian's
framing, which settles this: *ocr-render-verify can catch Ambiguous at many different levels;
sometimes it does not need to run the whole analysis to conclude that it is Ambiguous.*
Early abstention is still abstention, reached more cheaply. The letter records **where**
the conclusion was reached, not a different sort of outcome. An earlier proposal to report
"AMBIGUOUS (input)" and "AMBIGUOUS (certify)" separately was **rejected** by Kian: the code
already carries that distinction and the split duplicated it.
**RECALL HAS EXACTLY ONE DENOMINATOR: EVERY UNIT SUPPLIED.**
`recall = units certified PASS / units supplied`. Units that abstained at the door remain
in the denominator. A proposed "recall over examined units" metric that excluded them was
**rejected** by Kian as misleading, and he was right for a reason worth recording: such a
metric *improves as the input gets worse*, because every unit ocr-render-verify fails to parse would
leave the denominator. That is grading your own homework. `ReconResult.all_units` holds
every supplied Unit, in input order, and is the denominator.
**THE PRINCIPLE SEPARATING RAISE FROM AMBIGUOUS**, which resolves the open questions in
D-036: **`bbox_norm` is the question, `text` is the claim.** No question means ocr-render-verify does
not know where to look, so the unit cannot be examined — but this is still an AMBIGUOUS
verdict with an A-code, not an exception, because one malformed unit must cost a report
line rather than a whole run. Only a defect in the *file envelope* raises, because then
there is no run to have. No claim (empty text, A1) means there is somewhere to look and
the engine asserted nothing about it — ocr-render-verify can still look, and still answers.
**Resolved edges, previously open:** `x0 > x1` → A6 (Kian's ruling). Zero-area box → A6,
not A8. Coordinates outside [0,1] → A9, and ocr-render-verify does **not** normalise them itself; see
D-044.
**THE ZERO PASS CASE — a named, expected outcome.** If every unit abstains, the run
succeeds and reports PASS = 0. Precision on the PASS class is trivially 1.0, because
certifying nothing cannot produce a false pass. Kian's name for this is the **"zero pass"
case**. It is honest rather than a bug, and recall = 0.0 is the signal. The most common
cause is pixel coordinates supplied where normalised coordinates were required: every unit
trips A9 and nothing is examined.
**Known gap, for Step 6:** `WordResult` in `ocr_render_verify/types.py` has no verdict field at all —
it carries `text`, `bbox_norm`, `tbox`, `iou_bbox`, `iou_tight`, `weight`, `line_idx`,
`orientation_deg`, `method_name` and nothing else. The certifier's per-word result object
currently has metrics and no certification on it. Wiring `verdict` and `reason` through to
it is Step 6.

### D-044 — ocr-render-verify never normalises coordinates; the adapter does
**Locked:** July 2026
**Decision:** Coordinates outside [0,1] produce an AMBIGUOUS verdict with code A9. ocr-render-verify
does **not** attempt to normalise them, and must not acquire that behaviour.
**Reason:** ocr-render-verify cannot know which page width the coordinates were measured against. The
extraction may have been produced from a 300 DPI render while the user rasterises at 150,
and the DPI is user-selectable (D-037). Dividing by the current raster's width would
produce coordinates wrong by a factor of two that look entirely reasonable — a wrong answer
arriving quietly, which is the one thing a certifier must never do.
**Direct precedent in this project.** `_binarise()` once auto-detected background polarity,
guessed wrong on small bold crops, and returned an IoU of 0.348 for a two-letter word —
plausible, wrong, silent, no error. The fix was not a better heuristic: auto-detection was
removed entirely and an explicit `dark_background` argument was required at every call
site. Auto-normalising coordinates is the same shape of mistake.
**The adapter normalises**, because it has just run the extraction engine against a
specific raster and therefore knows its width and height for certain. That is five lines,
explicit, with no guessing.
**On decimal precision (Kian's sub-pixel reasoning, settled).** One pixel in normalised
units is 1/W. For an 8.5-inch page: at 72 DPI, W=612 and one pixel is 1.63e-3 (3 decimals);
at 300 DPI, W=2550 and 3.92e-4 (4 decimals); at 600 DPI, W=5100 and 1.96e-4 (4 decimals);
at 1200 DPI, W=10200 and 9.8e-5 (5 decimals). **Six decimals is sub-pixel at any realistic
DPI**, and the project's existing extraction artifacts already use exactly six
(`0.648182`, `0.047647`). Digits beyond the sixth carry no positional information and are
noise.
**Why the loader cannot do a sub-pixel tolerance check.** `load_units()` reads only the
JSON; the source is a separate file (D-037) and the DPI is chosen at run time, so W is
unknown at the door. A fixed epsilon cannot substitute: 1.6e-3 is one pixel at 72 DPI and
sixteen pixels at 1200. The check therefore splits by what each layer knows — the loader
checks structure and range only (A9 catches the real error, which is pixel coordinates
supplied by mistake), and any sub-pixel clamping belongs in `reconstruct()`, where W is
known. Not yet implemented; revisit if real adapters produce boundary values.

---

## Extraction adapters (Step 1, continued)

### D-045 — ocr-render-verify's input is horizontal or vertical text; de-skewing is the caller's responsibility
**Locked:** July 2026
**Decision:** ocr-render-verify assumes the text in a source document is horizontal or vertical (axis
aligned). Skewed text — text rotated to an arbitrary angle — is out of scope. Ensuring a
document is not skewed before it reaches ocr-render-verify is the caller's responsibility, upstream of
extraction.
**Reason:** most of ocr-render-verify's tooling relies on the row profile (`rp`) and column profile
(`cp`), which only carry meaning for horizontal and vertical text. The orientation stage
buckets into {0, 90, 180, 270} degrees only; there is no representation for an arbitrary
angle. Supporting skew would require rotating each crop to a canonical axis before
profiling, which is a substantial piece of work with no current motivation. Kian's ruling:
"skewed image is a huge challenge for ocr-render-verify; we should not focus on it now."
**Consequence for the adapters (D-046).** An engine such as EasyOCR reports a four-point
polygon that, on a skewed line, is a rotated quadrilateral. Flattening it to an
axis-aligned bounding box (D-033) would inflate the box — roughly 2.2x the ink area at 5
degrees of skew, 4.4x at 15 degrees. Under this decision that inflation is not ocr-render-verify's
problem to solve: on an in-scope (unskewed) page the four corner points already form an
axis-aligned rectangle, so the flatten is exact and lossless. The lossy case only arises
for out-of-scope input.
**This narrows, and should be reflected in, the eventual public documentation:** ocr-render-verify
certifies extraction from documents whose text is horizontal or vertical. It is not a tool
for arbitrarily rotated text, and does not claim to be.

### D-046 — Three launch adapters live in ocr_render_verify/adapters/; engines are optional, imported lazily
**Locked:** July 2026 (Tesseract and PyMuPDF built v0.16.11; EasyOCR deferred pending a
Python 3.12 environment)
**Decision:** Extraction adapters live in the `ocr_render_verify/adapters/` package. Each adapter runs
one engine against a source document and writes a schema-version-1 JSON file that ocr-render-verify's
loader (D-033) reads. The certification path itself never runs an engine (D-034).
**Structure, and why:**
- **Engines are never core dependencies.** `pip install ocr-render-verify` installs Pillow, NumPy and
  PyYAML — no engine. Each engine is an optional install extra in `pyproject.toml`:
  `pip install ocr-render-verify[pymupdf]`, `pip install ocr-render-verify[easyocr]`. (Tesseract is a system
  binary rather than a pip package, so its extra is empty; the binary is installed
  separately.) A user certifying a Tesseract JSON file must not be forced to install a
  gigabyte of PyTorch that EasyOCR needs.
- **Every adapter imports its engine LAZILY** — inside the function, never at module top.
  Importing `ocr_render_verify` or `ocr_render_verify.adapters` imports no engine. Verified: importing
  `ocr_render_verify.adapters` loads none of `fitz`, `pytesseract`, `easyocr`, `torch`. A missing
  engine yields an actionable message ("Install it with: pip install ..."), not an
  ImportError at import time.
- **Shared logic lives in `ocr_render_verify/adapters/__init__.py`:** `normalise_bbox` (pixel/point
  box to a rounded [0,1] rectangle, corners ordered so the result is always a valid box),
  `quad_to_bbox` (four points to their axis-aligned enclosing box), `build_document` and
  `write_document` (the schema-v1 envelope, written UTF-8 with `ensure_ascii=False` — the
  L-025 lesson), and `get_adapter(name)` (lazy dispatch by engine name).
**The three adapters and what each exercises:**
1. **Tesseract** (`ocr_render_verify/adapters/tesseract.py`) — word-level, axis-aligned rectangles.
   Runs via subprocess (no pytesseract, no pandas) for Python 3.14 compatibility. The
   proven DPI-metadata handling from the old `dev/run_ocr_render_verify.py` extractor is preserved:
   pass `--dpi` only when the image carries trustworthy DPI metadata, else let Tesseract
   auto-detect. **Verified against source-2.png: 220 units, all load clean, and the first
   unit matches the committed baseline extraction exactly.**
2. **PyMuPDF** (`ocr_render_verify/adapters/pymupdf.py`) — word-level rectangles from a born-digital
   PDF's text layer. Not OCR. The corpus ground-truth path (D-026), with the measured
   error floor of L-022. **Verified against the project's own test_doc_v1.pdf: 253 units
   from a 250-word document — the exact L-022 segmentation floor, faithfully carried
   through.** One unit ("QUALIT") loads as AMBIGUOUS/A9 because PyMuPDF reported
   y1 = 1.003116, fractionally past the page edge — the door working as designed, and a
   concrete instance of the sub-pixel boundary case flagged in D-044.
3. **EasyOCR** (`ocr_render_verify/adapters/easyocr.py`) — line/phrase-level, four-point polygons.
   **Not yet built.** It is the adapter that stresses the pipeline: line-level units test
   granularity-blindness (D-029) and quad output tests the flatten (D-033). Deferred
   because EasyOCR requires PyTorch, which does not install on Kian's Python 3.14 local;
   Kian is moving that environment to Python 3.12, after which the adapter is built and its
   reported boxes are visually inspected before any decision about quad handling.
**What is deliberately NOT in the adapters:** any validation beyond what the engine
naturally produces. Validation is ocr-render-verify's job at load time. An adapter that emits an
empty-text or out-of-range unit is not wrong; ocr-render-verify gives that unit an A-code when the file
is loaded. The PyMuPDF "QUALIT" case demonstrates the division of labour working correctly.
**The old dev extractors remain.** `dev/run_ocr_render_verify.py` keeps its own `extract_tesseract` and
`extract_pymupdf`; they still emit `conf`/`region` for dev diagnostics and are not on the
library path. The new adapters are the library-grade, contract-clean versions.

### D-047 — The EasyOCR adapter is built; its first run is itself a finding
**Locked:** July 2026 (v0.16.12)
**What was built:** `ocr_render_verify/adapters/easyocr.py`, completing the three launch adapters
(D-046). Lazy import verified: importing the adapter module loads neither `easyocr` nor
`torch`. Confidence is read from the engine and discarded per D-038. Quads are flattened
to axis-aligned enclosing boxes via the shared `quad_to_bbox` (D-033/D-045).
**Verified on `dev/source/source-2.png` (a vendor certificate of quality), and the run demonstrated exactly
what this adapter was chosen to demonstrate:**
1. **Granularity stress, passed.** EasyOCR returned **47 phrase/line units** where
   Tesseract returned 220 word units on the same page — 'Certificate of Quality' as one
   unit, the six-word product description as one unit. All 47 loaded clean
   through `load_units`; the granularity-blind contract (D-029) handled line-level input
   with zero special-casing. It also split the product name and its 'TM' mark into two units (the trademark
   superscript detected separately) — a segmentation choice no word-level engine makes.
2. **Geometry, as predicted by D-045.** Visual inspection of all 47 boxes drawn on the
   page: tight, on the ink, no inflation. On an unskewed page the quads are axis-aligned
   and the flatten is lossless.
3. **An engine characteristic found on the first run: EasyOCR cannot read the vertical
   sidebar.** Where Tesseract correctly extracted the 270-degree-rotated
   document-control text, EasyOCR produced garbage: stray
   single-character units ('5', '8', 'L') with implausibly tall boxes, a horizontal
   misreading straight through the vertical text (one long garbage string), and most
   of the sidebar simply missing. **This is not an adapter defect.** The adapter reports
   what the engine detected; certifying it is ocr-render-verify's job, and those garbage units are
   precisely what reconstruction should abstain on. It is the first concrete cross-engine
   behavioural difference in the project's corpus of evidence, and it is the certifier's
   reason to exist made visible.
**Artifacts:** `/tmp` extraction JSON regenerable via
`python -m ocr_render_verify.adapters.easyocr dev/source/source-2.png out.json`. Box overlays were
visually reviewed by Kian and Claude (full page + sidebar crop).
**Environment note:** built and verified on the Linux sandbox (Python 3.12, easyocr 1.7.2,
torch 2.13). Kian's local requires the move to Python 3.12 before EasyOCR runs there;
until then the adapter is exercised in the sandbox only.

### D-048 — Adapters accept both image and PDF sources

**Decision:** Every extraction adapter accepts both an image file and a PDF as its source,
rather than each being bound to one input type. A shared helper `load_raster(source_path,
dpi, page_index)` in `ocr_render_verify/adapters/__init__.py` is the single front door: it opens an image
directly, or renders one page of a PDF to a raster at `dpi` via PyMuPDF. The PyMuPDF import
inside `load_raster` is lazy and reached only on the PDF branch, so an image-only workflow
never needs PyMuPDF installed and `import ocr_render_verify.adapters` still imports no engine (D-034).

Behaviour by adapter:
- **Tesseract** and **EasyOCR** (OCR engines) rasterise a PDF page and recognise it. On an
  image they behave exactly as before `load_raster` existed — the image bytes are opened
  unchanged and, for Tesseract, the DPI-metadata detection path is untouched. This is why the
  source-2 baseline (220 units, method map, page IoU) does not move: the image code path is
  byte-for-byte identical. When Tesseract rasterises a PDF it knows the chosen DPI is
  trustworthy and passes `--dpi` accordingly.
- **PyMuPDF** reads a PDF's existing text layer; it is not an OCR engine. Given an image it
  cannot produce a text layer, so it raises a clear, actionable `RuntimeError` ("...reads a
  PDF text layer; ... use the tesseract or easyocr adapter to OCR an image.") rather than
  crashing on a raw image-open or silently returning zero units. "Accepts both inputs" here
  means "handles both without a cryptic failure," not "OCRs an image" — PyMuPDF fundamentally
  cannot do the latter.

**Why:** the certifier must be able to take any source document. Before this, feeding a PDF to
the Tesseract adapter raised `PIL.UnidentifiedImageError` three call layers down — an opaque
failure for a legitimate request. Rasterisation is a property of the source, not of the
engine, so it belongs in one shared helper, not copied into each adapter.

**Alternatives considered and rejected:** (a) making each adapter rasterise independently —
duplicates the PyMuPDF-render logic three times and risks drift; (b) having PyMuPDF silently
return zero units for an image — a footgun that looks like "the document has no text" when it
really means "wrong tool"; (c) adding OCR to the PyMuPDF adapter via `get_textpage_ocr` —
re-introduces a Tesseract dependency into the "no-OCR" adapter and blurs the engines.

**Blast radius:** `ocr_render_verify/adapters/__init__.py` (new `load_raster`, `_is_pdf`), `tesseract.py`,
`easyocr.py`, `pymupdf.py` (input handling only; coordinate/envelope logic unchanged). No
change to the JSON contract or to ocr-render-verify's certification path. Adapter unit tests exercise only
the pure helpers and still pass; engine extraction is verified by running against real
documents. Verified: source-2 via Tesseract unchanged at 220 units; test_doc PDF via Tesseract
now runs end to end (253 units); `import ocr_render_verify.adapters` imports no engine; PyMuPDF on an image
raises the clear message. All 286 tests pass.

### D-049 — `Unit` stores per-unit background polarity (`dark_background`)

**Decision:** The `Unit` class gains a mutable working-state field `dark_background`
(`Optional[bool]`): `True` = dark background / light ink, `False` = light background / dark
ink, `None` = not computed yet. It is the result of `detect_background` for that unit, stored
so the polarity is decided once and reused, instead of being recomputed at every site that
needs it. It sits alongside `tbox`, `orientation_deg`, `method`, and `sd` as ocr-render-verify's own
working state, and — like those fields — is **not** included in `to_dict()`, which remains
exactly the two contract fields `{text, bbox_norm}` (three existing tests assert that, and
`to_dict()` is the D-042 transitional shim carrying the caller's claim only, not ocr-render-verify's
computed state).

**Why:** the tbox pass and the orientation pass currently each call `detect_background`
independently, recomputing the same crop-and-threshold work; and there was no place to keep a
unit's polarity for a later stage to reuse. A stored field gives background a home on the unit
that computes everything else about it. This is the unit-level analogue of the page-level
`dark_bg_mask` on `ReconResult` (which L-020 notes is never populated).

**Not yet populated by the running pipeline.** Like `tbox` and `orientation_deg` on `Unit`,
`dark_background` is populated only once a pipeline stage operates on `Unit` objects directly.
The current stages still run on the legacy dicts produced by the shim (81 dict-access sites
remain to migrate), so today they carry their own per-dict polarity and the `Unit` field stays
`None` end to end. Wiring the tbox/orientation passes to read and write this field is part of
the Step 2 tbox work, which is deliberately gated. Adding the field now fixes the storage shape
so that migration has a target; it is intentionally storage-only in this delivery.

**Blast radius:** `ocr_render_verify/types.py` (`Unit.__slots__`, `__init__`) plus one extended test in
`tests/unit/test_types.py`. No behavioural change anywhere: no stage reads or writes the field
yet, `to_dict()` is unchanged, and no baseline can shift. All 286 tests pass.

### D-050 — One working source folder; frozen test assets; problem-driven test promotion

**Decision:** Document storage is restructured around a single working folder and a single
frozen test folder:

- **`dev/source/` is the one working document folder.** It holds the ground-truth master
  (`SYNTHETIC OCR GROUND TRUTH.docx`, 120 pages), the generated per-sample pairs
  (`Syn_XX.pdf` + `Syn_XX.txt`), and `dev/source/archive/` with the historical third-party
  regression documents (source-2.png, a vendor certificate of quality, and sample-4.png, a vendor certificate of processing). The whole folder is
  git-ignored; delivered zips still include it so work stays reproducible. Its contents may
  change freely at any time.
- **`dev/sample_corpus/` is removed.** The nine-tier corpus scaffold (tier0_control ..
  tier8_nontext, D-026) is superseded by the docx-master workflow: Kian generates samples from
  the master document into `dev/source/` directly. D-026's privacy intent (corpus content never
  committed) is preserved by ignoring all of `dev/source/`; its folder structure is not.
- **`tests/assets/` is the single frozen home for test inputs.** Tests load inputs from here
  and only here — never from `dev/source/`. Files here are committed to git and frozen: once a
  test depends on a file, that file is never edited, renamed, or regenerated.
- **Promotion is problem-driven.** When analysing a working document surfaces a problem — an
  ocr-render-verify bug, a boundary case, a behaviour worth locking — the specific file that exposed it is
  copied into `tests/assets/` and a test is written against that copy for that specific thing.
  Files are not promoted pre-emptively.
- **Engine focus is Tesseract for now.** Syn_01.pdf carries no text layer (its text is
  outlined vector curves), so the OCR path is the operative one; the `syn_01` preset in
  `dev/tbox_overlay.py` uses the tesseract adapter. The PyMuPDF adapter remains built and
  correct for true born-digital PDFs.

**Consequence, accepted:** the old asset-pinned integration tests (`test_stage1/2/3/5`)
reference files that moved into `archive/` or were removed (`test_doc_v1.*`), and now fail or
skip. They are deliberately left unmodified and will be rewritten later against
`tests/assets/` once the important things to test have been identified from real analysis.
Unit tests are unaffected.

**Why:** two document folders with different rules invited drift, and pre-built corpus tiers
prescribed structure before evidence existed for what needs testing. One free working folder
plus one frozen asset folder makes the boundary mechanical: anything a test touches is frozen;
everything else may change.

### D-051 — Project halted; state archived for team-based restart

**Decision:** ocr-render-verify is halted by Kian Maleki's decision, July 2026, at v0.16.18. The halt is
a resourcing judgment, not a technical impossibility finding: the first analysis of the
Syn_01 synthetic document established that each new document style (color highlights, colored
section bars, dense tables) generates a family of edge cases across binarisation, background
detection, tbox growth, and degenerate-unit handling, and this per-style cost — multiplied by
the remaining roadmap (GCC redesign, nine-tier corpus, T_pass calibration, benchmarking
against multi-engine voting) — exceeds one person's sustainable capacity. The full rationale,
the honest technical reading of the Syn_01 evidence (which distinguishes the fixable
ocr-render-verify-side highlight-as-ink bug from engine unreliability, which was the project's founding
premise, not its refutation), the state inventory, and a team-based restart blueprint are in
`reasons_of_halt/project_halt.md` (location updated at v0.16.19), which is the authoritative halt record. Everything is preserved:
code, all 203 passing unit tests (286 tests are collected; the count was corrected in December
2026), the decision and limitation registers, the ground-truth
master and Syn_01 sample, and the overlay evidence. If restarted, work begins at
`reasons_of_halt/project_halt.md` Section 6, step 1 (reproduce the archived state), not by re-deciding
settled questions.

**Status of prior decisions:** all remain in force as the archived design. None are voided by
the halt.

**Location note (v0.16.19):** the halt record moved from `docs/project_halt.md` to
`reasons_of_halt/project_halt.md`. Everything halt-related now lives in `reasons_of_halt/`
at the repository root: the halt record, `final_report.md` (Kian's per-image visual
findings from the Syn_01 tbox analysis), and the eleven evidence images. v0.16.19 is the
final archived version, superseding v0.16.18 as final.
