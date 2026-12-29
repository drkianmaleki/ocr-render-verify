# Changelog

All notable changes to ocr-render-verify are recorded here, one entry per version, newest first.
Format follows semantic versioning (MAJOR.MINOR.PATCH) as defined in the project's working
agreement: PATCH for small approved fixes, MINOR for completed numbered testing-plan stages,
MAJOR only by explicit decision.

## [0.16.20] — 2026-12-29

**Public release. The project remains halted (D-051) and no algorithm changed.** This entry
records what differs between the archived v0.16.19 and the public repository.

- **Renamed.** The library is now `ocr-render-verify`, imported as `ocr_render_verify`. The
  working name used up to v0.16.19 is retired everywhere: package, imports, the schema error
  class (now `OcrRenderVerifySchemaError`), `pyproject.toml`, scripts and documents. The new
  name states the method: OCR output is rendered and verified against the page.
- **Third-party documents removed.** The two vendor certificates used as regression pages,
  and every result file made from them, are not in this repository. Where comments, tests
  and documents named the vendors or their products, the names were replaced by neutral
  wording. `research/` (session notes and an early paper draft) and `dev/source/` are not
  included either; documents that mention those folders describe the private working tree.
- **Synthetic page cleaned.** `dev/generate_test_doc.py` had carried text copied from one of
  those certificates: a company name in two places, a catalogue number, a product
  description, an address fragment, the certification paragraph and two further sentences.
  All of it was replaced by invented wording with the same number of words on each line, so
  the page keeps its 250 ground-truth words and its layout. Numbers recorded in `docs/` for
  "the synthetic document" were measured on the earlier page. On the cleaned page PyMuPDF
  extracts the same 253 words (248 matched, 246 correct, rate 0.9919); Tesseract agreement
  moves by a point or two.
- **Tests run on the synthetic page.** The integration tests no longer read `dev/source/` or
  `dev/results/`: `tests/conftest.py` generates the page into a temporary folder for the
  session. `test_stage1.py` used to pin a baseline measured on a private page (220 words,
  page IoU 0.651402); it now pins the same checks to the synthetic page (253 units supplied,
  252 examined, page IoU 0.4237). New: `test_demo_character_check.py`. The suite has 290
  tests, 203 unit and 87 integration; all pass when Tesseract is installed, and seven skip
  without it.
- **Public demo.** `dev/demo_character_check.py` reports the word-level score and the
  character-check vote for the page's `LLG` word, under the correct claim and under an
  injected misread, at four resolutions. The README gives the result: on this page the
  word-level score ranks the correct reading first at every resolution, and the character
  check changes its answer with the resolution.
- **Dev scripts.** `ORV_DEV_SOURCE` and `ORV_DEV_RESULTS` redirect the two working folders.
  `tbox_overlay.py` and `sort_words.py` default to the synthetic page. In
  `run_ocr_render_verify.py` the package loader and one panel name were repaired; the script
  had not started since an earlier rename. `stage3_extract.py` limits Tesseract to one
  OpenMP thread, because its threads busy-wait and stall on a loaded machine.
- **Corrections.** The statement "286 unit tests passing" at halt was wrong. 286 tests were
  collected: 203 unit tests, all passing, and 83 integration tests, of which 31 passed, 49
  skipped and 3 failed for missing inputs. Fixed in `reasons_of_halt/project_halt.md`,
  `docs/status.md`, `docs/decisions.md` and the v0.16.18 entry below. The font downloader
  described the Liberation fonts as SIL OFL; the bundled files are Liberation 1.07.4, which
  is GPL v2 with exceptions.
- **Licensing.** MIT licence for the code (`LICENSE`). Licence texts and a notice for the 20
  bundled fonts (`NOTICE.md`, `ocr_render_verify/fonts/licenses/`).
- **Documents.** A local path was removed from the halt record. The story behind the old
  name was replaced by two sentences on the new one.
- **Packaging.** Font and configuration files are declared as package data, so an ordinary
  (non-editable) install works. The `dev` extra lists what the tests need. A GitHub Actions
  workflow runs the suite on Python 3.10 and 3.13.

## [0.16.19] — 2026-07-27

**FINAL ARCHIVED VERSION (supersedes 0.16.18 as final). No library code changed.**

- Created `reasons_of_halt/` at the repository root — everything halt-related in one folder:
  - `project_halt.md` — moved from `docs/`; the strategic halt record (rationale, state
    inventory, restart blueprint), references updated.
  - `final_report.md` — the evidence report: Kian's per-image visual-inspection findings
    from the Syn_01 tbox analysis, including his assessments (green-highlight confusion =
    easy ocr-render-verify fix; extractor boxes that clip or halve glyphs = the hard, inherited
    problem; missed lines invisible to per-unit certification; hallucinated 1-px units
    triggering manual inspection of nothing).
  - `image_01`–`image_11` — the full-page Syn_01 overlay and ten zoomed diagnostic crops
    (orange = extractor bbox, cyan = tbox).
- D-051 location note appended in `decisions.md`; `status.md` and `project.md` updated.

## [0.16.18] — 2026-07-26

**FINAL ARCHIVED VERSION — project halted (D-051).**

- Added `reasons_of_halt/project_halt.md`: the authoritative halt record — why the project stopped (a
  resourcing decision driven by the per-document-style edge-case cost revealed by the Syn_01
  analysis, not technical impossibility), an honest technical reading of the Syn_01 evidence
  (the tbox-snaps-to-highlight failure is a fixable ocr-render-verify-side grayscale bug; engine
  unreliability was the founding premise), the complete state inventory at halt, what has
  enduring value, and a restart blueprint for a 3–4 person team with concrete first steps.
- D-051 recorded in `decisions.md`; `status.md` and `project.md` marked HALTED.
- State at halt: 286 tests are collected: the 203 unit tests pass, and of the 83 integration tests 31 pass, 49 skip and 3 fail because their input files had been moved out (D-050) (corrected December 2026;
  this line used to read "286 unit tests passing"); Step 1 complete; Step 2 (tbox) mid-review with
  diagnosed defects documented; old asset-pinned integration tests failing/skipping by
  accepted decision (D-050); `tests/assets/` in place and empty; Syn_01 findings archived in
  `dev/results/` and the halt record.
- No library code changed in this delivery.

## [0.16.17] — 2026-07-26

**Storage policy locked (D-050). No library code changed.**

- `dev/sample_corpus/` removed: the nine-tier scaffold is superseded by the docx-master
  workflow (samples generated from `SYNTHETIC OCR GROUND TRUTH.docx` into `dev/source/`).
- `tests/assets/` created — the single frozen home for test inputs, committed to git, with a
  README documenting the problem-driven promotion rule: a working file is copied here only
  when analysis exposes a problem, a test is written against that copy for that specific
  thing, and the copy is never changed afterwards. Currently empty.
- `.gitignore`: the whole `dev/source/` folder is now ignored (replacing the per-file and
  sample_corpus rules). Delivered zips still include it so work stays reproducible.
- `dev/tbox_overlay.py`: `syn_01` preset switched to the tesseract adapter (engine focus is
  Tesseract for now; Syn_01.pdf has no text layer).
- D-050 recorded in `decisions.md`; `status.md` updated. Known next: visual inspection of
  Syn_01 shows serious tbox-detection problems — diagnosing and fixing them is the next work
  item (Step 2 proper).

## [0.16.16] — 2026-07-20

**`dev/source/` restructured to the cleaned layout; first tbox run on the new Syn_01 sample.
No library code changed.**

- `dev/source/` replaced with the cleaned layout: `SYNTHETIC OCR GROUND TRUTH.docx` (master,
  120 pages), `Syn_01.pdf` + `Syn_01.txt` (a generated sample and its plain-text ground
  truth), and `dev/source/archive/` holding the historical third-party regression images
  (source-2.png, sample-4.png). `test_doc_v1.*` dropped from source/ (regenerable via
  `dev/generate_test_doc.py`).
- `.gitignore`: the per-file third-party image rules replaced by ignoring the whole
  `dev/source/archive/` folder. (Zips still include it, so historical baselines remain runnable.)
- `dev/tbox_overlay.py`: presets updated to the new layout — `syn_01` (Syn_01.pdf, pymupdf),
  `source2` and `sample4` (archived images, tesseract); the removed `test_doc` preset dropped.
- Tests: the asset-pinned integration tests (`test_stage1/2/3/5`) reference the moved/removed
  source files and will now fail or skip. Left unmodified by decision — to be rewritten later
  against a dedicated frozen test-asset folder. Unit tests are unaffected (no library change).

Findings from the first tbox run on Syn_01:
- `Syn_01.pdf` has no text layer: its text was exported as ~1924 vector outline paths (no
  fonts, no raster images). The PyMuPDF adapter correctly returns 0 units; Tesseract OCR of the
  rendered 300-DPI raster yields 322 units. This is an artifact of how the PDF was generated
  from the docx, not an ocr-render-verify defect.
- Tesseract on Syn_01 gave the corpus's first no-ink (magenta) tbox fallbacks: 2 units, both a
  hallucinated `|` on white table-column gaps (1px-wide box on mean-gray-255 pixels). ocr-render-verify's
  tbox pass correctly detected no ink and flagged them; no partial overlaps.

## [0.16.15] — 2026-07-20

**Consistency delivery. No library, test, or behavioural change since v0.16.14.**

- Fixed `docs/project.md`, which the v0.16.14 delivery left showing `Current version: 0.16.13`
  and `Last updated: v0.16.13`; both now read v0.16.15.
- Added the `sample-4` (a vendor certificate) overlay to the inspected corpus in `dev/results/`
  (`tbox_overlay_sample-4.png` / `.json`), completing whole-page tbox inspection of all three
  existing source documents. Result: 284 units, 115 tightened, 169 already ink-tight, 0 no-ink
  fallbacks, 4 partial overlaps (all logo/footer wordmark clusters, correctly flagged).
- Version bumped to 0.16.15 (all delivered zips increment at least PATCH, per the working
  agreement).

## [0.16.14] — 2026-07-18

**All adapters now accept both image and PDF sources; `Unit` gains a storage-only
`dark_background` field; `dev/tbox_overlay.py` auto-renders PDF sources. All 286 tests pass;
source-2 baseline unchanged.**

Adapters — both image and PDF input (D-048):
- New shared helper **`ocr_render_verify/adapters/load_raster(source, dpi, page_index)`** — opens an image
  directly, or renders one PDF page to a raster at `dpi` via PyMuPDF (imported lazily, PDF
  branch only, so `import ocr_render_verify.adapters` still imports no engine).
- **Tesseract** and **EasyOCR** now rasterise a PDF page and recognise it. On an image their
  behaviour is byte-for-byte unchanged (Tesseract's DPI-metadata path is untouched), so the
  source-2 baseline (220 units) does not move. EasyOCR now hands the engine a NumPy array so
  the same call path serves both inputs.
- **PyMuPDF** reads a PDF text layer and is not an OCR engine; given an image it now raises a
  clear, actionable `RuntimeError` ("use the tesseract or easyocr adapter") instead of
  crashing or silently returning zero units.
- Fixes the reported `PIL.UnidentifiedImageError` raised three call layers down when a PDF was
  fed to the Tesseract adapter.

`Unit` — per-unit background polarity (D-049):
- Added a mutable working-state field **`dark_background`** (`Optional[bool]`: True = dark
  background/light ink, False = light background/dark ink, None = not computed), parallel to
  `tbox`/`orientation_deg`. Excluded from `to_dict()` (which stays exactly `{text, bbox_norm}`;
  three tests assert this). Storage-only in this delivery — not yet populated by the running
  pipeline; wiring it is part of the gated Step 2 tbox work.

Dev tool:
- **`dev/tbox_overlay.py`** now auto-renders a PDF `--source` page (new `--dpi`, default 300;
  new `--page`, default 0) and uses that raster for both drawing and OCR, so a PDF can be
  passed directly to any adapter. Adapter errors are reported as a one-line message instead of
  a traceback.

Docs: D-048 and D-049 recorded in `decisions.md`; `architecture.md` (adapter both-input
support, `load_raster`, `Unit.dark_background`, tool `--dpi`/`--page`), `glossary.md`
(**dark_background**, **load_raster**, expanded **Adapter**), and `status.md` updated.

Verification: full suite 286 passed. PDF→Tesseract runs end to end (253 units); source-2→
Tesseract unchanged (220 units, 78 tightened, 142 already-tight, 0 no-ink, 2 partial);
`import ocr_render_verify.adapters` imports no engine; PyMuPDF-on-image raises the clear message.

## [0.16.13] — 2026-07-18

**Step 2 (tbox pass) review begun. Added a whole-page tbox verification dev tool; fixed
version-discrepancy housekeeping across docs/. No library code changed — `ocr_render_verify/` untouched.**

New dev tool:
- **`dev/tbox_overlay.py`** — draws every unit's extractor bbox (orange) against its computed
  tbox (cyan) on the full source page, for whole-page visual inspection. Runs the built
  pipeline end to end and for real: an extraction adapter (Tesseract/PyMuPDF/EasyOCR) writes a
  schema-v1 JSON file (D-034), `ocr_render_verify/io.py::load_units` loads and validates it into `Unit`
  objects (Step 1), the D-042 `Unit.to_dict()` shim converts them to the legacy dicts the
  not-yet-migrated tbox pass consumes, and `add_tight_bboxes` + `resolve_bbox_overlaps` run.
  One run exercises both loaders, the `Unit` class, the input contract, the shim, and the tbox
  pass together. Standalone; nothing in `ocr_render_verify/` imports it.
- The tool distinguishes a genuine no-ink fallback (tbox fell back to the extractor box
  because binarise found no ink — magenta) from the common benign case where tbox equals the
  extractor box because that box was already ink-tight (cyan), by re-running the module's own
  crop + `detect_background` + `binarise` + `.any()` test read-only. An early version
  conflated the two and mislabelled all already-tight boxes as no-ink; corrected before use.

Verified end to end in the sandbox (no library behaviour changed, so no baseline shift):
- **source-2 via Tesseract:** 220 units — matches the committed baseline exactly. 78 tboxes
  tightened, 142 already ink-tight, 0 no-ink fallbacks, 2 partial overlaps flagged (the
  vendor's footer logo — correctly flagged as unresolved rather than mangled).
- **test_doc via PyMuPDF:** 253 units, 1 loader abstention — and it is exactly the documented
  A9 at `y1=1.003116` (D-046). 252 drawn, all tightened (PyMuPDF's text-layer boxes do not
  align to raster ink, a clean contrast with Tesseract measuring on the raster itself).

Housekeeping — version discrepancies fixed (docs only):
- **`pyproject.toml` and `ocr_render_verify/__init__.py`** — `version`/`__version__` bumped 0.16.12 →
  0.16.13 (kept in lockstep).
- **`docs/project.md`** — `Last updated` June 2026 → July 2026 v0.16.13; `Current version`
  0.16.1 → 0.16.13 (was three releases stale).
- **`docs/status.md`** — header advanced from v0.16.6 (which contradicted its own body,
  already at v0.16.12) to v0.16.13, recording the tbox review and the new tool.
- **`docs/limitations.md`** — header advanced from v0.16.4 to v0.16.13 (header sync only; the
  last substantive change remains L-025 at v0.16.9).
- **`docs/architecture.md`** — reconciled the body to the Step 1 code that shipped through
  v0.16.12: `codes.py`, `io.py`, and the `adapters/` subpackage added to the structure tree,
  import table, and module descriptions; the `Unit` class documented alongside legacy
  `TextUnit`; a section for `dev/tbox_overlay.py` added.
- **`docs/glossary.md`** — added the Step-1 input-contract vocabulary (**Unit**, **Adapter**,
  **Input JSON / schema_version**, **Loader (io.py / load_units)**, **E-code / A-code /
  C-code**) and expanded the legacy **TextUnit** entry to point at **Unit** and the shim.

Not changed: Step 2's status remains NOT STARTED — the tbox *pass* itself was not modified;
only a verification tool was added and the existing behaviour inspected.

## [0.16.12] — 2026-07-18

**EasyOCR adapter built and verified. All three launch adapters complete. Step 1 —
loading and input contract — is COMPLETE.**

- **`ocr_render_verify/adapters/easyocr.py`** — line/phrase-level units, four-point polygons flattened
  to axis-aligned enclosing boxes via the shared `quad_to_bbox`. Lazy import verified:
  importing the adapter module loads neither `easyocr` nor `torch`. Engine confidence is
  read and discarded per D-038.

Verified on source-2.png, and the first run was itself a finding (D-047):
- **47 phrase/line units** where Tesseract gives 220 word units on the same page —
  'Certificate of Quality' as one unit. All 47 loaded clean; the granularity-blind
  contract (D-029) handled line-level input with zero special-casing. This was the
  entire reason EasyOCR was chosen as the third adapter, and it held.
- **Boxes visually inspected** (drawn on the page): tight, on the ink, no inflation —
  exactly D-045's prediction that quads on an unskewed page flatten losslessly.
- **Engine characteristic discovered: EasyOCR cannot read the vertical sidebar.** Where
  Tesseract correctly extracts the 270°-rotated approval text, EasyOCR produced stray
  single-character units with implausible boxes, one horizontal misreading straight
  through the vertical text, and missed the rest. Not an adapter defect — the adapter
  reports what the engine saw; abstaining on the resulting garbage is ocr-render-verify's job. First
  concrete cross-engine behavioural difference in the project's evidence.

Tests: **286 passed**, 0 skipped (the `get_adapter('easyocr')` resolution test now active).
Baseline: page IoU 0.651402 exact.

Environment: built and verified on the Linux sandbox (Python 3.12, easyocr 1.7.2). Kian's
local runs EasyOCR after the move to Python 3.12.

## [0.16.11] — 2026-07-18

Two of three extraction adapters built. Step 1 nearly closed — only EasyOCR remains.

New package **`ocr_render_verify/adapters/`**:
- **`__init__.py`** — shared adapter logic. `normalise_bbox` (pixel/point box to a rounded
  [0,1] rectangle, corners ordered so the output is always a valid box), `quad_to_bbox`
  (four points to their axis-aligned enclosing box), `build_document`/`write_document` (the
  schema-v1 envelope, written UTF-8 with `ensure_ascii=False`), `get_adapter` (lazy dispatch
  by name). Importing this package imports **no** engine — verified.
- **`tesseract.py`** — word-level, axis-aligned. Subprocess-based (no pytesseract/pandas),
  Python 3.14-compatible, preserving the proven DPI-metadata handling. Verified on
  source-2.png: 220 units, all load clean, first unit matches the committed baseline
  extraction exactly.
- **`pymupdf.py`** — word-level from a PDF text layer (not OCR). Verified on the project's
  own test_doc_v1.pdf: 253 units from a 250-word document — the exact L-022 segmentation
  floor. One unit ("QUALIT") loads AMBIGUOUS/A9 because PyMuPDF reported y1=1.003116, just
  past the page edge; the door flags it rather than silently clamping. A concrete instance
  of D-044's sub-pixel boundary case.

Engines are OPTIONAL. `pip install ocr-render-verify` pulls in no engine (D-034/D-046). New extras:
`ocr_render_verify[pymupdf]`, `ocr_render_verify[easyocr]`; Tesseract's extra is empty because it is a system
binary. Every adapter imports its engine lazily, so a missing engine gives an actionable
message rather than an import-time crash.

Decisions:
- **D-045** — ocr-render-verify's input is horizontal or vertical text; de-skewing is the caller's
  responsibility, upstream. Skew is out of scope because rp/cp and the {0,90,180,270}
  orientation buckets only carry meaning for axis-aligned text. Consequence: on an
  in-scope page a quad is already axis-aligned, so EasyOCR's flatten is lossless — the
  inflation concern only arises for out-of-scope input.
- **D-046** — the adapter package structure, the optional-extras + lazy-import design, and
  the per-engine verification above.

**EasyOCR deferred**, not skipped: it needs PyTorch, which does not install on Kian's
Python 3.14 local. Kian is moving to Python 3.12, after which the adapter is built and its
reported boxes visually inspected before any quad-handling decision.

Tests: **285 passed**, 0 skipped. New `tests/unit/test_adapters.py` (16 tests) covers the
coordinate and envelope logic with synthetic inputs, so it runs with no engine installed.
Baseline `dev/replay.py`: page IoU 0.651402 exact.

## [0.16.10] — 2026-07-18

Tests only. Zero library changes. Suite 235 -> 269.

- **`tests/unit/test_codes.py`** (18 tests) — guards for the E/A/C registry, which had
  none. D-043 mandates the table grows as work continues, and growth is what threatens the
  registry's one promise: that every code in a report is lookupable forever. The guards:
  no code duplicated across families (`ALL_CODES` merges three dicts, so a collision would
  silently drop one meaning and nothing would notice); **every code emitted anywhere in
  `ocr_render_verify/` exists in the table**, scraped from source, which makes D-043's "append a code
  in the same change" rule enforceable rather than aspirational; reserved codes are never
  emitted but never disappear either (A8); `describe()` is total; `OcrRenderVerifySchemaError` is
  catchable specifically and is not a `ValueError` subclass. Includes a guard-the-guard
  test: if the source scanner's regex ever rots and matches nothing, the drift test would
  pass vacuously.
- **`tests/integration/test_pipeline.py`** (16 tests) — fills the last placeholder stub
  touching Step 1. Covers the four guarantees previously verified only by hand: the path
  form of `reconstruct(units='doc.json')`; **read-only input through `reconstruct()`**, not
  just `Unit` in isolation; the partition, where units abstaining at the door are never
  examined but stay in `all_units`; `all_units` as the recall denominator; the zero-pass
  case end to end; and that a stale `tight_bbox_norm` key cannot influence a result.
  Synthetic images only — no Tesseract, no `source-2.png` — deliberately, so they can
  never skip. At v0.16.6 a removal broke 8 tests while the suite reported green, because
  the only tests covering it skipped for a missing file.

**v0.16.9's root-cause fix confirmed on Windows.** Kian's run after the encoding fix:
word 10 (a trademarked product name) NM IoU=0.539 S=0.115 D=0.347 and word 83 `121°C` GPA_BL IoU=0.441 S=0.282
D=0.278 — identical to Linux on every value, with the text rendering correctly. The
platform divergence is gone. One baseline, every OS.

## [0.16.9] — 2026-07-17

**Root cause found: ocr-render-verify IS platform-invariant. The "Windows baseline" never existed.**

`dev/replay.py:82` read the UTF-8 extraction JSON with `open(_REF_JSON)` and **no
`encoding=` argument**. Python's text-mode `open()` defaults to the platform locale
encoding — UTF-8 on Linux and macOS, **cp1252 on Windows**. So Windows decoded UTF-8 bytes
through cp1252 and every non-ASCII word arrived mojibake *in memory, before ocr-render-verify saw it*:
a product name ending in `™` (5 characters) came to end in `â„¢` (7 characters); `121°C` became `121Â°C`. ocr-render-verify then
faithfully reconstructed the wrong string. GPA requires ink-run count to equal character
count, so 5 characters becoming 7 changes which method can win.

**Proof:** reading the same JSON as cp1252 **on Linux** reproduces the Windows result
exactly — page IoU 0.648263 (rounds to the observed 0.6483) with method distribution
GPA=139, GPA_BL=2, NM=37, NMw=42, matching Kian's Windows run precisely.

Consequences:
- **There is ONE baseline: page IoU 0.651402, GPA=138/GPA_BL=3/NM=37/NMw=42, everywhere.**
  The 0.6483 recorded since Stage 0b as "the Windows baseline" is the signature of this
  bug and has been corrupting every Windows run for months.
- **Stage 0b is vindicated.** The bundled 20-font pool does deliver render identity. The
  font hypothesis was wrong.
- **Verdicts are platform-invariant** — the claim that this reached precision = 1.0 is
  withdrawn. macOS needs no separate investigation; it defaults to UTF-8.

Fixed:
- `encoding='utf-8'` made explicit at every text-mode read in `dev/`: `replay.py:82` (the
  root cause), `run_ocr_render_verify.py:503`, `stage3_crops.py:66`. The library was already clean —
  `ocr_render_verify/io.py` and both config loaders specify it, and every write site already used it.
- `ocr_render_verify/io.py` — E7 no longer accuses a valid `Unit` in a list mixing Units and dicts.
  `_units_from_list` now accepts either per item; E7 names the actual offending index.
- `.gitignore` — the three third-party source documents. They ship in delivered zips so the
  baseline can be run, but must never be committed: `source-2.png` is a vendor certificate
  of quality, `sample-4.png` a vendor certificate of processing.

Docs — three corrections, all of them to things this project had believed for months:
- **L-025 rewritten in full, RESOLVED.** Its original cause (FreeType/hinting/Pillow render
  divergence) was wrong. Records why it stood: the bug is invisible on the development
  platform, produced a plausible wrong number rather than a crash, was never printed
  because `replay.py` crashed first (L-026), and its strongest clue — "all three affected
  words are non-ASCII" — was written down, called the strongest available clue, and then
  reasoned past. A font difference would not confine itself to exactly the non-ASCII words;
  a text *decoding* difference does so by definition.
- **D-022 property 8 corrected.** The T_pass plateau-margin requirement cited "the ~0.003
  cross-platform page-IoU difference (0.6514 vs 0.6483)" as documented floating-point
  jitter the margin must exceed. That number was a phantom. The property stands; its
  magnitude is withdrawn, and Step 9 must measure the noise floor rather than inherit it.
  An observation had silently become a constraint on an unrelated design.
- **D-041 VOIDED** — it deferred the platform question to Step 4 as a font issue. There was
  nothing to defer. The font/platform item is removed from Step 4's scope.
- `docs/status.md` baselines table rewritten; L-026 item 2 (the "Linux-only baseline
  constant") void — the constant is correct everywhere.

Tests: 235 passed. New guard
`test_io.py::test_units_read_from_file_are_utf8_not_locale_encoded`, plus two for the
mixed-list E7. `dev/replay.py` on Linux: page IoU **0.651402** exact.

## [0.16.8] — 2026-07-17

**Step 1 (loading and input contract) built.** ocr-render-verify has a door.

New:
- **`ocr_render_verify/codes.py`** — the E/A/C registry (D-043). Every AMBIGUOUS verdict now carries a
  numbered reason. E1-E7 raise `OcrRenderVerifySchemaError` (the file is not an ocr-render-verify input file;
  nothing runs). A1-A11 are AMBIGUOUS concluded at the loader, no pixels examined. C-codes
  are empty until reconstruction and GCC are rebuilt. **The table is expanded as work
  continues; numbers are permanent and are never renumbered or reused.** A8 is the worked
  example: it meant "zero area", which A6 fully subsumes, so it is permanently reserved
  and never emitted rather than recycled.
- **`ocr_render_verify/types.py::Unit`** — the input contract as a class. `text` and `bbox_norm` are
  frozen properties with no setters; `bbox_norm` is a tuple. ocr-render-verify's working state
  (`tbox`, `orientation_deg`, `method`, `sd`, `verdict`, `reason`) is mutable and starts
  as `None`, so a half-filled Unit traces how far the pipeline got. Validation is the
  constructor and cannot be bypassed. `Unit.from_raw` reads exactly two keys — that single
  expression is the drop rule, the copy rule and the validator at once.
- **`ocr_render_verify/io.py`** — `load_units()` (public) and `_ingest()` (the one door). `reconstruct`
  now accepts a path, a list of dicts, or a list of Units; all three are validated,
  dropped and copied identically, because a guarantee that depended on the call style
  would not be a guarantee.
- **78 new tests** filling two placeholder stubs. Suite: **154 → 232, all passing.**

Fixed:
- **`reconstruct()` no longer mutates the caller's dicts** (D-035). Verified end-to-end: a
  caller's four-key dict returns with four keys. Previously it grew to seven.
- `conf`, `region`, `block_num` are dropped at the door (D-038). The loader is the removal.

Decisions:
- **D-042** — the transitional shim `units = [u.to_dict() for u in live_units]`.
  **Scaffolding with a death date: delete at Step 6.** It exists because 36 of the 81 dict
  sites live in code scheduled for rewriting (orientation.py 30 at Step 3, nm.py 6 at Step
  4.1), so converting them now would be patching in order to avoid a patch. It compromises
  nothing that matters — the dicts are ocr-render-verify's own, so read-only holds — but `Unit.verdict`
  does not survive it, which is Step 6 work.
- **D-043** — the code registry. Records Kian's framing that settles the A/C question:
  ocr-render-verify can conclude AMBIGUOUS at many levels and need not run the whole analysis to do
  so; early abstention is still abstention. A proposed "AMBIGUOUS (input)" / "AMBIGUOUS
  (certify)" report split was rejected as duplicating the code. A proposed "recall over
  examined units" metric was rejected as misleading — it would improve as the input got
  worse. Recall has one denominator: every unit supplied. Also records the **zero pass
  case** (Kian's name) and the principle separating raise from AMBIGUOUS: bbox_norm is the
  question, text is the claim.
- **D-044** — ocr-render-verify never normalises coordinates; the adapter does. Precedent: the
  `_binarise()` auto-detection that returned IoU 0.348 for a two-letter word — plausible, wrong, silent.
  Records Kian's sub-pixel reasoning: six decimals is sub-pixel at any realistic DPI, and
  the loader cannot do a sub-pixel check because W is unknown at the door.
- **D-036 superseded in part** by D-043 — its empty-bbox rule is reversed and its open
  `x0 > x1` edge resolved (A6).

Verification: full suite 232 passed, 0 failed. `dev/replay.py` on Linux — page IoU
**0.651402** exact, 220 words, GPA=138/GPA_BL=3/NM=37/NMw=42 exact. The door moved nothing.

## [0.16.7] — 2026-07-16

Baseline verified on both platforms; a blast-radius failure and a significant
cross-platform finding recorded. One test fixture fixed.

- `tests/integration/test_stage1.py` — removed `extractor='tesseract'` from the fixture.
  The v0.16.6 removal of that parameter broke 8 of these 9 tests, and the failure was
  invisible because the tests skip wherever `dev/source/source-2.png` is absent. With the
  file present the suite is now **154 passed, 0 skipped, 0 failed** — the first full run
  in the project's history.
- **v0.16.6 removals verified inert.** Linux `dev/replay.py`: page IoU 0.651402 exact,
  220 words, GPA=138/GPA_BL=3/NM=37/NMw=42 exact. Windows: page IoU 0.648300, matching its
  own recorded platform baseline.
- `docs/limitations.md` — L-025: **reconstruction is not platform-invariant.** Same
  inputs, same bundled fonts, same code; Linux gives page IoU 0.651402 and Windows
  0.648300, and three words select different reconstruction methods — a trademarked product name (NM vs GPA),
  `121°C` (GPA_BL vs GPA), and an em dash (GPA vs NM). All three are non-ASCII. Stage 0b's
  font bundle bought font-file identity, not render identity. This reaches the
  precision = 1.0 constraint, since a word whose winning method differs by platform can
  have a different verdict. A second-order finding: the aggregate distribution moved by
  one while three words disagreed — the flips partly cancelled, so count-based regression
  checks can pass while words underneath them disagree. L-026: `dev/replay.py` cannot
  function as a baseline check on Windows — it crashes with `UnicodeEncodeError` whenever
  output is redirected (12+ lines print `─`, `✓`, `→` against cp1252), its baseline
  constant is the Linux value so Windows always reports a deviation, and its method check
  compares totals rather than words.
- `docs/decisions.md` — D-041: the cross-platform divergence is deferred to Step 4
  (Reconstruction methods), where the font and Linux/Windows/macOS questions are addressed
  together; macOS is in scope and currently unmeasured. D-038 annotated with both-platform
  verification and with a recorded **blast-radius failure**: the disclosure claimed "zero
  tests reference any of the five", which was false — it rested on grepping `tests/` for
  `granularity` and never for `extractor`, and the suite reported green because the
  relevant tests were skipping. A partial grep is not a blast radius, and a green suite
  proves nothing when tests skip.

## [0.16.6] — 2026-07-16

**First behavioural code change since v0.16.2.** Executes the five code removals locked by
decision D-038 (Step 1, loading and input contract).

Removed — all five were provably unused by any computation:
- **`granularity`** parameter of `reconstruct()`, its ValueError guard, its `ReconResult`
  attribute, and its key in `export.py` output. D-020 had left `'word'` as the only legal
  value; D-029 makes ocr-render-verify granularity-blind, so the parameter named a concept that no
  longer exists. `ocr_render_verify/metrics/pixel.py`'s `level` parameter (profile granularity:
  word/line/region/page) is a different concept and is untouched.
- **`extractor`** parameter and **`_SUPPORTED_EXTRACTORS`** (`{'tesseract', 'pymupdf',
  'custom'}`). Nothing computed with `extractor`. The allowlist guard meant a user running
  EasyOCR and passing `extractor='easyocr'` got a `ValueError` — a hardcoded three-engine
  allowlist inside a library whose stated property (D-031) is that any engine emitting
  text and a bbox must work.
- **`_normalise_units()`** — the per-engine coordinate-normalisation hook, body
  `return units`. D-034 (JSON-only certification path) removed its purpose.
- **`model`** — documented in `types.py` as "always 5 (current locked model)", hardcoded
  as `model=5`. A fossil from the earlier numbered-model era.

Files touched: `ocr_render_verify/__init__.py`, `ocr_render_verify/types.py`, `ocr_render_verify/output/export.py`,
`ocr_render_verify/output/visualise.py`, `dev/replay.py`, `dev/run_ocr_render_verify.py`.

Two findings recorded in D-038 because they generalise:
- `units = _normalise_units(list(units), extractor, page_w, page_h)` — deleting the no-op
  hook naively would have deleted the `list(units)` shallow copy with it and silently
  changed what `ReconResult.units` is. Replaced with `units = list(units)`. A no-op
  wrapper can carry a load-bearing argument.
- The case-insensitive verification grep (mandated by the D-019 correction lesson) caught
  **three residual references that the hand-written blast-radius assessment missed**,
  including one inside `ocr_render_verify/`: `visualise.py` rendered `f'Reconstruction (Model
  {result.model})'`, and `dev/run_ocr_render_verify.py` printed `result.extractor` and `result.model`.
  All three would have raised `AttributeError` at runtime and **no test would have caught
  them** — `test_export.py` and the visualise tests are empty placeholders. Direct evidence
  for D-039's coverage finding.

Docs:
- `docs/decisions.md` — **D-035 factual correction.** The entry claimed
  `ReconResult.units` is the caller's own list object. Verified empirically: it is
  **not** — `result.units is units` is False because `__init__.py` rebinds
  `units = list(units)`. What is shared is the dicts: `result.units[0] is units[0]` is
  True, and a two-key input dict holds seven keys afterwards. The mutation is real; the
  mechanism was described wrongly. D-038 annotated with execution status and the
  code-removals / JSON-key-removals distinction it originally failed to draw.
- `docs/status.md` — Step 1 marked IN PROGRESS; removals marked done; `conf`/`region`/
  `block_num` reclassified as blocked on the loader rather than pending removal.

**Verification status:** full suite green (145 passed, 9 skipped, 0 failed). The 220-word
baseline regression (page IoU 0.651402, GPA=138/GPA_BL=3/NM=37/NMw=42, canvas 124472) is
**NOT verified** — `dev/source/source-2.png` is local-only, so `tests/integration/
test_stage1.py`'s 9 tests skip in the sandbox. Run `python dev/replay.py` on Windows to
confirm the removals are behaviourally inert as claimed.

## [0.16.5] — 2026-07-16

Plan renumbered; Step 1 (loading and input contract) designed end to end. Documentation
only; zero behavioural code changes.

- `docs/testing_plan.md` — restructured under decision D-032. One forward noun, **Step**,
  flat 1..14 with sub-steps as N.N. The "Phase"/`P-N` scheme from v0.16.2 is retired.
  Completed Stages 0, 0b, 1, D-A, 2, 3, 4, 5 are frozen under their original names and
  explicitly not renumbered — 34 files on disk encode those numbers and renaming them is
  itself Step 8. The pipeline's internal `[1]`..`[10]` comment numbering is retired in
  favour of names (the loader, the tbox pass, the orientation pass, the line pass, the
  hybrid pass, the GCC pass, the metrics pass), because it collided with plan numbers and
  because D-030 removes the line pass, which silently shifts every number after it. A
  permanent old→new mapping table was added so the ~105 existing references stay
  resolvable.
- `docs/decisions.md` — nine new entries. D-032 (renumbering scheme, including the
  recorded scope correction: D-027 defined P-1 as the reconstruction methods only, but the
  review was run as a walk through the whole pipeline from document loading, which is
  wider — now Steps 1–6). D-033 (input contract: `{schema_version, units:[{text,
  bbox_norm}]}`, all other keys dropped at the door; normalised coordinates required by
  the user-selectable DPI; four-point polygons deferred, adapter flattens to the
  axis-aligned bbox). D-034 (certification path consumes JSON only and never runs an
  engine; engines are adapters that write a JSON file to disk; launch adapters Tesseract,
  PyMuPDF, EasyOCR — the third chosen because it differs on both axes that stress the
  contract). D-035 (input is read-only; input format is not output format; records the
  `words`/`units` duplication in `export.py` and the stale pre-Stage-0 `tight_bbox_norm`
  key). D-036 (empty text or empty bbox → AMBIGUOUS with a reason; structurally
  unreadable → raise at load). D-037 (source is a separate file, PDF supported, DPI
  user-selectable defaulting to 300). D-038 (removals: `granularity`, `extractor`,
  `_SUPPORTED_EXTRACTORS`, `_normalise_units`, `model`, `conf`, `region`, `block_num`;
  `regions` left undecided). D-039 (test strategy: keep the 87 foundation tests, do not
  delete-and-rewrite; records that 11 of 18 test files are empty placeholders and that
  nothing covers the code Steps 4–6 will change). D-040 (AMBIGUOUS retained; ABSTAIN
  proposed and declined; reversal cost recorded).
- `docs/status.md` — replaced in place. "Testing plan stages" became "Plan progress",
  split into frozen historical stages and the Step 1..14 plan. Input-contract section
  updated with every Step 1 ruling.
- `ocr_render_verify/__init__.py` — `__version__` tracks the package version. Metadata only.

## [0.16.4] — 2026-07-15

Phase P-1 opened — the D-027 entry point (lay out the reconstruction pipeline end-to-end
as a shared map before changing anything) was executed by reading `reconstruct()` and its
dependencies against the source. Documentation only; zero behavioural code changes.

- `docs/decisions.md` — four new entries. D-028 (unit-independence invariant: ocr-render-verify
  analyses each unit from its own bbox and pixels and never uses a non-overlapping bbox;
  sole exception is overlapping bboxes, which are coupled by construction; reading pixels
  just outside a bbox for background detection is permitted). D-029 (granularity-blind
  input contract: input is a text string, which may contain spaces, plus a bbox; ocr-render-verify
  does not know word from line from phrase and never splits; recall consequences belong
  to the caller). D-030 (step [4], the Nelder-Mead line pass, marked for removal — it
  optimises gaps *between* units and so violates D-028; execution deferred to the point
  in P-1 that reaches it; lists the dependent code that must be resolved). D-031 (ocr-render-verify
  ships as a public open-source library on GitHub; engine-agnosticism is a required
  property, currently asserted rather than demonstrated; engine list undecided; PyMuPDF
  must not be dropped).
- `docs/limitations.md` — seven new entries. L-018 (the metric that selects the winner is
  `_word_iou`, a closure in `ocr_render_verify/__init__.py`; the metric that gets reported is
  `_iou_triple` in `ocr_render_verify/metrics/pixel.py`; the Nelder-Mead line objective minimises a
  third, unnormalised quantity). L-019 (the line result seeds the per-word winner race
  ungated — `triple_reject_threshold` applies only to the challengers). L-020
  (`dark_bg_mask` is allocated all-False, threaded through five call sites, and never
  populated; every reported metric therefore assumes a light background everywhere, while
  step [5] detects polarity correctly per unit). L-021 (the per-word hybrid pass wraps
  each challenger in a bare `except Exception: pass`, so a crash is indistinguishable
  from a loss). L-022 (PyMuPDF ground-truth extraction has a measured error floor:
  0.9919 agreement, 253 words extracted where 250 exist, on a PDF this project
  generated). L-023 (orientation Pass 2 decides a unit's polarity by a page-level vote
  among the 30 longest units — violates D-028, and removal is not free because the vote
  is currently the only mechanism resolving 0° vs 180°). L-024 (how recall behaves at
  line vs word granularity is an open empirical question with effects pushing both ways;
  not answerable until GCC and T_pass are final).
- `docs/status.md` — replaced in place. New "Input contract and unit independence"
  section. NM line method reclassified LOCKED → PLANNED REMOVAL. Hybrid pass ordering
  annotated (all four methods open to change in P-1). Phase P-1 marked IN PROGRESS with
  the map entry point complete.
- `docs/corpus.md` — corrected an internal contradiction. The file asserted that PyMuPDF
  text-layer extraction has "no error model" while separately justifying the .txt
  cross-check on the grounds that text layers have quirks that "silently poison
  ground-truth labels". Now states the accurate narrower claim (no *recognition* error
  model) and carries the measured Stage 3 numbers, with the .txt cross-check identified
  as load-bearing rather than optional.
- `docs/testing_plan.md` — verification log records a Stage 3 acceptance-criterion drift:
  the plan states "PyMuPDF perfect match", `test_stage3.py` asserts `rate >= 0.95`,
  actual is 0.9919, and the stage is marked COMPLETE. Recorded, not resolved.
- `ocr_render_verify/__init__.py` — `__version__` corrected from '0.16.2' to track the package
  version. Two version strings exist (`pyproject.toml` and this one) and the v0.16.3
  delivery bumped only the first. Metadata only: nothing imports `__version__` and no
  test asserts it.

## [0.16.3] — 2026-07-15

Documentation housekeeping — zero code changes, zero behavioural change.

- `docs/testing_plan.md` — corrected a stale freshness header. The file's
  `**Last updated:**` line still read "June 2026" after the v0.16.2 revision added the
  "Pre-Stage-6 phases" section (P-1 through P-4, per decision D-027). The line now
  records both the v0.16.3 header correction and the v0.16.2 content change that
  preceded it. Metadata only; the stage table, the acceptance criteria, the P-phase
  section, and stage numbering are all untouched.

Two further housekeeping items were identified and deliberately **not** actioned in this
release, both awaiting Kian's ruling:

- **Metric-vocabulary drift in the Stage 6.1–6.9 acceptance criteria.** These criteria
  are phrased in pre-D-023 terms (for example, Stage 6.7 reads "IoU improvement > 0.01").
  D-023 makes the SD metric (S = substitution, D = deletion) the internal representation
  and IoU presentation-only. Restating the criteria is blocked, not merely deferred: the
  S/D equivalents of these thresholds depend on the winner-ranking rule, which D-025
  assigns to an empirical disagreement experiment inside phase P-1 that has not been run,
  and on whether normalization is union-based or source-ink-based (s = surplus/|A|),
  which is one of the contested points of that experiment. Restating now would require
  inventing thresholds and recording them where a future reader would read them as
  settled. Correct slot: phase P-4 (T_pass and metric finalization).
- **`research/reports/report_organised_1.tex` presents the ten input perturbation types
  as implemented and approved.** Decision D-027 shelves them (leaning toward removal) and
  voids the old lock. The .tex file was not annotated: it is a historical session report
  describing a directory structure that no longer exists (`src/perturb/`,
  `tools/generate_perturbation_grid.py`, `data/synthetic/`), in the same expired-artifact
  category `docs/README.md` assigns to `research/reports/CLAUDE_CONTEXT_*.md`. It never
  claims a lock; it records what was true when written. `docs/decisions.md` is the
  authoritative file and already carries the reversal. Open question: whether
  `research/reports/` is a sealed archive or a folder that gets annotated.

## [0.16.2] — 2026-07-02

Design-session recording — documentation only, zero code changes. A single design
discussion produced the largest decision set since the certifier reframing; this
delivery writes all of it into the knowledge base.

- `docs/decisions.md` — seven new entries: D-021 (two-class output PASS/AMBIGUOUS,
  FLAG removed, single threshold, precision/recall vocabulary locked), D-022 (T_pass
  reframed as fast-path routing gate with nine required properties incl. the
  plateau/result-invariance property), D-023 (SD metric adopted; IoU presentation-only;
  reject rule unchanged), D-024 (union and source ink |A| retained as a distinct
  scale/reliability quantity class), D-025 (winner-ranking framework: dominance
  mandatory; rule chosen by disagreement-driven visual experiment; source-ink
  normalization contender), D-026 (ground-truth corpus solution path: born-digital
  PDFs + txt, PyMuPDF truth, in-pipeline rasterization, tiered categories, private
  storage), D-027 (work order P-1 reconstruction review → P-2 GCC redesign → P-3
  rename → P-4 T_pass/metric finalization → Stage 6; perturbation types shelved; RRS
  reaffirmed undecided). D-001 and D-003 annotated as partially superseded.
- `docs/corpus.md` — new file: full corpus design (purpose, deliverables, text-layer
  hard condition, four ground-truth categories, nine-tier structure, processing
  pipeline, caveats). Added to the docs/README.md file index.
- `docs/limitations.md` — L-001 rewritten for the T_pass reframe (solution path now
  defined); L-002 moved to Resolved (obsolete — T_flag eliminated by design, not
  solved); L-013 resolution path replaced with the D-026 pipeline; new L-016 (union
  and |A| computed but discarded) and L-017 (corpus is born-digital only — scope
  boundary).
- `docs/glossary.md` — verdicts section rewritten for two classes (FLAG and T_flag kept
  as retired terms per never-delete discipline); new entries: SD metric, source ink,
  union as stored quantity, source-ink normalization, dominance, fast/slow path,
  result-invariance.
- `docs/testing_plan.md` — pre-Stage-6 phase section inserted (P-1..P-4 with exit
  criteria and the winner-rule experiment's acceptance criteria); stage numbering
  deliberately unchanged.
- `docs/status.md` — certification section rewritten as "Certification and metrics";
  new "Ground-truth corpus" section; P-phase rows added to the stage table with
  Stage 6 explicitly gated; open-questions table updated.
- `dev/sample_corpus/` — new nine-tier folder skeleton (tier0_control … tier8_nontext),
  each with a README stating contents, ground-truth category, and deliverable rules;
  top-level README with the non-negotiable rules (PDF+txt only, text-layer check, one
  tier one stress). `.gitignore` preemptively excludes all corpus content files while
  keeping the READMEs.

## [0.16.1] — 2026-07-02

Documentation updates to reflect v0.16.0 changes and working agreement:
- `docs/status.md` — added pipeline entries for granularity removal, sort_words.py
  modernisation, CHANGELOG.md creation, and working agreement adoption
- `docs/decisions.md` — added D-020 (granularity='region' removed) with full reasoning
- `docs/architecture.md` — corrected opening claim about Tesseract; expanded
  sort_words.py description from "(utility)" to accurate functional description

## [0.16.0] — 2026-06-30

Removed `granularity='region'` from the public API. `'word'` is now the only valid
value and the explicit default. `'character'` granularity is planned for a future
version. This is a MINOR bump because it breaks any call that passed
`granularity='region'` — those now raise `ValueError`.

Changes:
- `ocr_render_verify/__init__.py` — `granularity` default changed from `'region'` to `'word'`;
  validation updated; `run_hybrid` guard and word-metrics block now unconditional
- `ocr_render_verify/types.py`, `ocr_render_verify/metrics/pixel.py` — docstrings updated
- `dev/sort_words.py` — full rewrite: dropped live Tesseract extraction, dropped
  `--tesseract_cmd`, aligned with word_inspector.py's `--doc` preset pattern, fixed
  stale `ocr_render_verify.font_config` import, fixed stale `use_hybrid=False` parameter, fixed
  stale `tight_bbox_norm` attribute (now `tbox`), removed explicit `granularity='word'`
- `dev/replay.py` — removed explicit `granularity='word'` (now default)
- `dev/run_ocr_render_verify.py` — removed `--granularity` CLI argument and all eight references
- `tests/integration/test_stage1.py` — removed explicit `granularity='word'`
- `docs/glossary.md` — updated `ReconResult.granularity` description

## [0.15.1] — 2026-06-30

Project-wide cleanup of leftover internal version numbers from the codebase as it was
before an earlier rename (old internal generation counters like "v11"/"v10"/"v13", and a stale
`__version__ = '5.0.0'` that was never updated when `pyproject.toml`'s real version was
established). These were confusable with the package's actual semantic version and, in
docs/, violated the project's own self-containment standard — "v11 refactor" means nothing
to a reader with no access to the old codebase's internal numbering.

- `ocr_render_verify/__init__.py` — removed the stale `Version 5.0.0 (v11 — ...)` docstring line;
  reframed the "v11 changes vs v10" changelog-style header as plain architectural
  documentation ("Orientation handling") describing current behavior, not historical
  versioning
- `dev/sort_words.py` — fixed a stale fallback cache path referencing a leftover
  `output_v13/` directory from before the restructure, pointing it at the actual current
  cache location (`results/source-2_tesseract_word.json`). Separately noted but not
  fixed here: this script also imports from `ocr_render_verify.font_config` and `ocr_render_verify.extraction`,
  neither of which exist in the current architecture, and calls `reconstruct()` with a
  `use_hybrid` keyword argument that no longer exists — the script does not currently run
  against the present codebase regardless of the path fix
- `docs/status.md`, `docs/limitations.md`, `docs/glossary.md` — SDCP's removal was
  described as happening "during the v11 refactor" in three places; reworded to "an
  earlier refactor (before an earlier rename)" in all three, preserving the actual information
  (what was removed, why, what's pending) without the meaningless version label

## [0.15.0] — 2026-06-30

Backfilled version stamp. The versioning rule (working agreement, Rule 7) did not exist
while the work below happened, so this is a single consolidated catch-up entry rather than
a real-time record of each individual delivery. From this version onward, every approved
delivery gets its own proper bump.

- Stage 2 (synthetic document generation) complete — 250 words, 31/31 pytest
- Stage 3 (extraction and rasterization) complete — PyMuPDF/Tesseract DPI comparison,
  zoomed region panels, L-014 limitation identified (tbox vs. raw bbox comparison gap)
- Stage 4 (foundation unit tests) complete — 87 tests across `_imaging.py` and
  `_rendering.py`
- Stage 5 (word inspector tool) complete — 7-panel visual report; later hardened with
  aspect-ratio preservation (`set_box_aspect`), corrected ink-color display convention
  (black-on-white regardless of source polarity), and automatic 90° CCW display rotation
  for portrait tboxes with multi-layered warnings (`--no-rotate` to disable)
- `vprofile`/`hprofile` renamed to `cp`/`rp` throughout (D-019), including a follow-up fix
  for three test classes the original rename missed due to a case-sensitive verification
  grep (`TestVprofile`/`TestVprofileRuns`/`TestHprofile` → `TestCp`/`TestCpRuns`/`TestRp`)
- Full documentation audit — corrected stale Stage 4/5 status entries, fixed a stale word
  count, fixed four GCC self-containment gaps across `architecture.md`, `decisions.md`,
  `glossary.md`, and `limitations.md`; added `docs/testing_plan.md` (the testing plan's
  per-stage acceptance criteria had never been saved as a file anywhere in the project)
- L-015 limitation identified — `word_inspector.py` does not apply orientation-to-canonical
  rotation before reconstruction, unlike the real `reconstruct()` pipeline
- `ocr_render_verify/__init__.py`'s `__version__` synced from a stale `5.0.0` (leftover from the
  pre-restructure codebase) to match `pyproject.toml`
- Working agreement adopted: zip protocol, approval gating, documentation discipline, test
  token budgeting, this versioning scheme
