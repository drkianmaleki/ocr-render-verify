# ocr-render-verify — Architecture Reference

**Created:** June 2026
**Last updated:** July 2026, v0.16.14 (adapters now accept both image and PDF sources via a
shared `load_raster` helper, D-048; `Unit` gains a storage-only `dark_background` field,
D-049. Previously v0.16.13: Step 1 loading path — `codes.py`, `io.py`, `adapters/` — and the
`Unit` class documented; `dev/tbox_overlay.py` listed.)
**Scope:** Where everything lives, what each module owns, what each module may import,
and the one rule that governs all import relationships. This is the authoritative architecture
document. The architecture report in `research/reports/` is a historical artifact written in
June 2026 and is no longer maintained.

---

## Workspace layout

The project root is `ocr-render-verify/`. It contains four top-level folders with strictly
separate concerns, plus root-level configuration files.

```
ocr-render-verify/
├── ocr_render_verify/          ← the library (the only folder that ships to users)
├── tests/          ← test suite, mirrors ocr_render_verify/ structure
├── dev/            ← development workspace (scripts, test images, results)
├── research/       ← academic artifacts (reports, paper, archive)
├── docs/           ← permanent project knowledge base (this folder)
├── pyproject.toml
├── README.md
└── .gitignore
```

**`ocr_render_verify/`** is the Python package installed with `pip install ocr-render-verify`. It has no knowledge
of the other folders.

**`tests/`** mirrors `ocr_render_verify/` internally so every module has a corresponding test file.
Tests use synthetic data and do not call Tesseract or any OCR engine.

**`dev/`** contains development tools, test images, and result outputs. `run_ocr_render_verify.py`
and `stage3_extract.py` are the only scripts that call Tesseract or other OCR engines
directly; all other scripts consume pre-computed extraction JSON files. Current scripts:
`generate_test_doc.py` (builds the synthetic test document via reportlab), `stage3_extract.py`
(PyMuPDF + Tesseract extraction across six DPI values), `stage3_crops.py` (zoomed region
comparison panels and per-category DPI analysis), `word_inspector.py` (per-word visual
inspection report — see dedicated section below), `run_ocr_render_verify.py` (CLI wrapper around
`reconstruct()`), `replay.py` (smoke-test runner using saved TextUnits, no Tesseract
required), `sort_words.py` (page-wide triage tool — runs NM-only reconstruction across a
full document, ranks all words worst-first by IoU triple, outputs a colour-coded console
table and PNG; use it to find which words to inspect in word_inspector.py; uses the same
`--doc` presets as word_inspector.py and loads pre-computed extraction JSON directly,
no live OCR). Subfolders: `source/` (test images and the synthetic PDF, not distributed
with the package), `results/` (script outputs, gitignored).

**`research/`** contains session reports, CLAUDE_CONTEXT transfer files, LaTeX paper
source, and archived old library versions. Nothing in `research/` is importable code.

**`docs/`** contains the permanent knowledge base. No code.

---

## Library internal structure

```
ocr_render_verify/
├── __init__.py           ← public API and pipeline orchestrator
├── types.py              ← all type definitions (zero logic)
├── codes.py              ← E/A/C error-code registry (D-043)
├── io.py                 ← input loader: JSON → validated Unit objects (the door)
├── _imaging.py           ← shared imaging primitives (foundation)
├── _rendering.py         ← shared font rendering utilities (foundation)
├── adapters/             ← extraction engine → schema-v1 JSON file (D-034)
│   ├── __init__.py       ← build_document, write_document, normalise_bbox, get_adapter
│   ├── tesseract.py      ← Tesseract adapter (word-level, subprocess TSV)
│   ├── pymupdf.py        ← PyMuPDF adapter (born-digital PDF text layer)
│   └── easyocr.py        ← EasyOCR adapter (line/phrase-level, quad → bbox)
├── config/               ← configuration singletons
│   ├── __init__.py
│   ├── recon.py          ← CFG singleton
│   ├── recon_config.yaml ← reconstruction parameters
│   ├── gcc.py            ← GCC_CFG singleton
│   └── gcc_config.yaml   ← GCC parameters and confusable groups
├── fonts/                ← font assets and management
│   ├── __init__.py       ← FONT_PATHS, get_font_paths(), verify_fonts()
│   ├── downloader.py     ← downloads font bundle from Ubuntu archive
│   └── data/             ← 20 bundled TTF font files
├── preprocessing/        ← OCR bbox → structured, oriented word crops
│   ├── __init__.py
│   ├── tight_bbox.py     ← computes tbox for each word
│   ├── line_grouping.py  ← groups words into text lines
│   └── orientation.py    ← detects word orientation (0/90/180/270°)
├── reconstruction/       ← text rendering algorithms
│   ├── __init__.py
│   ├── nm.py             ← NM line method and NMw word method
│   ├── gpa.py            ← GPA and GPA_BL methods
│   └── optimizer.py      ← Nelder-Mead minimiser (pure Python)
├── certification/        ← post-reconstruction verification
│   ├── __init__.py
│   └── gcc.py            ← GCC character-level voting
├── metrics/              ← pixel-level scoring
│   ├── __init__.py
│   ├── pixel.py          ← page/region/word IoU, profiles
│   └── matching.py       ← cross-extractor word alignment
└── output/               ← result visualisation and export
    ├── __init__.py
    ├── visualise.py      ← image panels (diff, method map, GCC overlay)
    └── export.py         ← JSON serialisation
```

**Algorithm acronyms used throughout this document** (full definitions, including the
visual/structural reasoning behind each, live in `glossary.md`): **GCC** = Glyph
Confusability Check, the character-level post-reconstruction verification layer. **GPA** =
Gap-Profile Anchoring, a direct (non-optimising) reconstruction method. **GPA_BL** = GPA's
baseline-row variant. **NM** = the Nelder-Mead line-level reconstruction method. **NMw** =
the Nelder-Mead word-level reconstruction method. **SDCP** = Source-Driven Character
Placement, a reconstruction method currently absent from the hybrid loop.

---

## The one import rule

**No module imports from a sibling at the same layer.**

`reconstruction/gpa.py` does not import from `reconstruction/nm.py`.
`certification/gcc.py` does not import from `reconstruction/gpa.py`.
`metrics/pixel.py` does not import from `certification/gcc.py`.
`output/visualise.py` does not import from `metrics/pixel.py`.

Every module at every layer imports only from the foundation layer and the infrastructure
layer. The orchestrator (`__init__.py`) is the only place that calls modules from multiple
layers in sequence.

This rule makes each module independently improvable: a developer working on GCC (Glyph
Confusability Check) can change `certification/gcc.py` with certainty that no other module
depends on its internals.

---

## What each module may import

| Module | May import from |
|---|---|
| `types.py` | Python standard library only |
| `codes.py` | Python standard library only |
| `io.py` | `types`, `codes` |
| `adapters/` | Python standard library, `types` — plus its own engine, imported lazily inside the function body (never at module top). `load_raster` also imports PyMuPDF lazily, but only when the source is a PDF. `import ocr_render_verify.adapters` pulls in no engine |
| `_imaging.py` | NumPy, PIL only |
| `_rendering.py` | NumPy, PIL, `config/` |
| `config/` | Python standard library only (yaml, os, pathlib) |
| `fonts/` | Python standard library, `config/` |
| `preprocessing/` | `types`, `_imaging`, `config` |
| `reconstruction/` | `types`, `_imaging`, `_rendering`, `fonts`, `config` |
| `certification/` | `types`, `_imaging`, `_rendering`, `fonts`, `config` |
| `metrics/` | `types`, `_imaging`, `config` |
| `output/` | `types`, `config`, `_imaging` |
| `__init__.py` | All of the above |

---

## Module descriptions

### `ocr_render_verify/types.py` — all type definitions

Every data shape the library uses. Zero computation, zero logic. All imports are from Python
standard library `typing` only.

Key types: `Unit` (the current input unit — a single class holding the caller's frozen
claim `text` and location `bbox_norm`, plus ocr-render-verify's mutable working state `tbox`,
`orientation_deg`, `dark_background`, `method`, `sd`, `verdict`, `reason`, each `None` until
its pipeline stage runs; validates itself in its constructor per D-042/D-043;
`dark_background` (D-049) stores per-unit background polarity so it is decided once and
reused, and like `tbox`/`orientation_deg` is storage-only until a stage runs on Units); `TextUnit` (the legacy input
word dict, `Dict[str, Any]`, still used by the not-yet-migrated pipeline stages — the D-042
`Unit.to_dict()` shim bridges the two while 81 dict-access sites are migrated incrementally,
with tight_bbox.py among them); `CharPositions` (character x-spans from GPA/GPA_BL),
`IouTriple` (iou+surplus+deficit always summing to 1.0), `WordResult` (per-word output),
`RegionResult` (per-region output), `GccFlag` (one character substitution finding),
`GccWordResult` (all GCC findings for one word), `ReconResult` (complete pipeline output).

### `ocr_render_verify/codes.py` — E/A/C error-code registry (D-043)

The single source of truth for every way ocr-render-verify can refuse or abstain. Two families:
**E-codes** are file-level and raise `OcrRenderVerifySchemaError` — the file is not a valid ocr-render-verify
input file, so nothing runs (E1 invalid JSON, E2 top level not an object, E3 missing
`schema_version`, E4 unsupported version, E5 missing `units`, E6 `units` not a list, E7 a
`units` member is not an object). **A-codes** are unit-level and never raise — they set an
`AMBIGUOUS` verdict with a numbered reason on the individual `Unit`, so one bad unit costs a
report line rather than the whole run (A1 empty text, A2 missing bbox, A3 null bbox, A4 bbox
not four numbers, A5 non-finite bbox value, A6 x0≥x1, A7 y0≥y1, A9 coordinate outside [0,1],
A10 missing text key, A11 text not a string; A8 is permanently reserved and never emitted).
**C-codes** are reserved for certification-stage abstentions and are empty until the
reconstruction/metric/GCC steps are built. Rule: codes are append-only — never renumber,
never reuse a retired number; every new abstention path anywhere in the library appends a
code here in the same change.

### `ocr_render_verify/io.py` — the input loader (the door)

Turns an ocr-render-verify input JSON file into validated `Unit` objects. Public entry point:
`load_units(path)` reads the file (always `encoding='utf-8'`), validates the file-level
envelope (raising an E-code on failure), and builds one `Unit` per member of the `units`
array. `_ingest(units)` is the single internal door used by `reconstruct()`: it accepts a
path (read the file), a list of dicts (validate, drop non-contract keys, copy into Units),
or a list of `Unit` (pass through, already valid) — so every entry route gets identical
validation and copying. Only `text` and `bbox_norm` are read from each unit; every other key
is dropped at the door by design. ocr-render-verify's certification path consumes JSON only and never
runs an engine itself (D-034); an engine is run as a separate step (see `adapters/`) whose
JSON output is written to disk and read back here. The file on disk is the seam.

### `ocr_render_verify/adapters/` — extraction engine → JSON file (D-034)

An adapter runs one OCR or text-extraction engine against a source document and writes a
schema-v1 JSON file (`{schema_version: 1, units: [{text, bbox_norm}]}`) that `io.py`
can read. That is its whole job; running an engine and certifying its output are two
separate steps with an inspectable, diffable file between them. Every adapter accepts both an
image and a PDF as its source (D-048): the shared helper `load_raster(source, dpi,
page_index)` opens an image directly or renders one PDF page to a raster at `dpi` via PyMuPDF
(imported lazily, PDF branch only). The OCR adapters (Tesseract, EasyOCR) recognise either;
on an image their behaviour is unchanged from before `load_raster` existed, so image-based
baselines do not move. The PyMuPDF adapter reads a PDF text layer and is not an OCR engine, so
given an image it raises a clear "use an OCR adapter" message rather than crashing. `__init__.py`
provides the shared, engine-free helpers: `build_document`/`write_document` (envelope + UTF-8
write with `ensure_ascii=False`), `normalise_bbox` (pixel/point box → [0,1] rectangle, corners
sorted, rounded to 6 decimals — the adapter normalises, never ocr-render-verify, per D-044), `quad_to_bbox`
(four-point polygon → axis-aligned enclosing box, exact on an unskewed page per D-045),
`load_raster` (source → PIL raster, rasterising a PDF page as needed), and `get_adapter(name)`
which lazily returns an engine's `extract_to_file` callable. Each engine module imports its
engine lazily inside the function body, so `import ocr_render_verify.adapters` pulls in no engine and
engines stay optional install extras (`ocr_render_verify[tesseract]`, `ocr_render_verify[pymupdf]`, `ocr_render_verify[easyocr]`).
The three adapters are **Tesseract** (word-level boxes via subprocess TSV, the reference
adapter), **PyMuPDF** (born-digital PDF text-layer word identities and boxes), and **EasyOCR**
(line/phrase-level units with four-point polygons flattened to boxes).

### `ocr_render_verify/_imaging.py` — shared imaging primitives

Functions that work directly on NumPy arrays. No dependencies on any other ocr-render-verify module.
Every module that needs binarisation, profile computation, or ink run detection imports from
here.

Functions: `binarise(gray, dark_background, threshold=180)` — converts grayscale to binary
ink mask. `detect_background(crop_gray, sx0, sy0, source_gray, page_w, page_h)` — detects
dark vs light background from 1-pixel border sampling. `baseline_row(bin_mask,
density_threshold=0.3)` — finds the text baseline row. `cp(mask)` — column profile (one value per column). `cp_runs(is_ink)` — finds contiguous ink-positive column groups. `rp(mask)`
— row-wise ink sums. `rgb_to_mask(rgb_arr, dark_bg_mask, threshold=180)` — converts full
RGB image to binary ink mask, handling mixed-polarity pages.

### `ocr_render_verify/_rendering.py` — shared font rendering utilities

Functions that render text into binary arrays using PIL and the bundled fonts. Imports
from `config/` for `RENDER_SIZE`. Both `reconstruction/` and `certification/` import from
here — this module replaced a situation where `gcc.py` was importing private functions from
`gpa.py`.

Constants: `RENDER_SIZE = 69` (points).

Functions: `glyph_natural_dims(char, font_path)` — natural tight width and height of a
character at RENDER_SIZE. `render_char(char, font_path, target_w, target_h, ...)` — renders
one character into a sized box with source-ink vertical positioning. `render_word(word,
font_path, tgt_w, tgt_h, render_threshold)` — renders an entire word string into a sized box.

**Non-obvious detail confirmed by Stage 4 unit testing:** `render_char`'s internal width
ratio check does NOT compare `target_w` against the glyph's natural width at RENDER_SIZE
(69pt). It compares `target_w` against the natural width *rescaled to whatever character
height (`char_h`) the function resolved for that call* — i.e.
`nat_w = round(glyph_natural_dims(char, font_path)[0] * char_h / glyph_natural_dims(char, font_path)[1])`,
then `ratio = target_w / nat_w`, rejected (returns `None`) if `ratio` falls outside
`[CFG.gpa.min_char_width_ratio, CFG.gpa.max_char_width_ratio]` (default `[0.5, 1.5]`).
`char_h` itself depends on which of the three vertical-positioning modes is active
(`word_char_h` if given, else `char_h_font` if given, else `target_h`). Any caller computing
a `target_w` from `glyph_natural_dims` directly at the 69pt scale, without first rescaling
to the call's actual `char_h`, will see spurious `None` returns from the ratio check.

### `ocr_render_verify/config/` — configuration singletons

`recon.py` exports `CFG` — the singleton for all reconstruction parameters. `gcc.py`
exports `GCC_CFG` — the singleton for all GCC parameters including the 36 confusable groups.
Both use the same YAML-loading pattern: search order is environment variable, current working
directory, bundled default. Falls back to hardcoded defaults if no YAML file is found.

Access pattern: `CFG.gpa.min_char_width_ratio`, `GCC_CFG.gcc.ambiguity_threshold`.

### `ocr_render_verify/fonts/` — font assets and management

`__init__.py` exports: `FONT_PATHS` (list of 20 absolute paths, populated at import time if
fonts exist), `get_font_paths()` (calls `verify_fonts()` then returns all 20 paths),
`verify_fonts()` (checks all 20 fonts exist, auto-downloads if missing, raises RuntimeError
if download fails). System fonts are never used. No fallback to system fonts exists.

`downloader.py` downloads the 20 fonts from the Ubuntu package archive. Critical rule:
`import urllib.request` must remain inside the function body, never at module level —
module-level import crashes Python 3.14 on Windows.

### `ocr_render_verify/preprocessing/` — preparing OCR output for reconstruction

Takes raw `List[TextUnit]` from the caller and prepares them for reconstruction. Does not
render anything. Does not know about reconstruction algorithms or GCC.

`tight_bbox.py`: `add_tight_bboxes()` finds the exact ink boundary inside each extractor
bbox and sets `tbox`. `resolve_bbox_overlaps()` trims adjacent overlapping tight boxes.

`line_grouping.py`: `group_lines()` groups words into lines by vertical position.
Threshold = 0.5 × median word height (configurable).

`orientation.py`: `add_orientations()` classifies each word as 0°/90°/180°/270°.
`split_by_orientation()` separates into four buckets. Known weakness: orientation detection
is unreliable for isolated single-letter words due to font-dependent borderline behaviour.

### `ocr_render_verify/reconstruction/` — text rendering algorithms

Three methods compete per word. Each takes a word's text and source binary crop and returns
a canvas with its IoU triple. The orchestrator runs all three and keeps the highest-IoU
winner that passes the triple_reject_threshold.

`optimizer.py`: Pure Python Nelder-Mead minimiser. No scipy dependency. Called by both NM
methods.

`nm.py`: `reconstruct_line()` — NM line method, optimises x_start and inter-word gaps for
a full text line. `reconstruct_word()` — NMw word method, tries all 20 fonts per word and
optimises x_start per font. `mask_iou()` — utility for computing IoU triple between two
binary arrays.

`gpa.py`: `gpa_word()` — GPA method, uses cp (column profile) clustering. `baseline_x_word()`
— GPA_BL method, uses baseline row blob counting. Both return `(canvas, info_dict)` where
`info_dict` includes a `CharPositions` object that GCC can use without re-segmenting.

### `ocr_render_verify/certification/gcc.py` — character-level verification

`run_gcc(word_idx, text, tight_bin, tgt_h)` — runs GCC on one word. For each character in a
confusable group: isolates column range via `cp_runs()`, renders original and
substitute via `render_char()` across all fonts, counts votes, issues `GccFlag` if vote
fraction ≥ `GCC_CFG.gcc.ambiguity_threshold`. Returns a `GccWordResult`.

GCC is off by default (`run_gcc=False` in `reconstruct()`). It adds significant runtime
(20-font voting per confusable character across all words). Enabled explicitly by the caller.

Known issue: the 1/l/I confusable group produces systematic false positives because all 20
bundled fonts are sans-serif or weakly-serifed, making capital I and lowercase l visually
identical. A context filter (restrict to {1, 0} in digit-context words) is planned.

Multi-character confusable groups (rn/m, li/h, etc.) are defined in `gcc_config.yaml` but
are not yet implemented in `gcc.py`.

### `ocr_render_verify/metrics/` — pixel-level scoring

`pixel.py`: `page_iou()` — full-page IoU triple. `compute_region_metrics()` — per-region
IoU. `compute_word_metrics()` — per-word IoU, profiles, and method assignment.
`compute_profiles()` — cp and rp for source and reconstruction.

`matching.py`: `match()` — aligns word lists from two different extractors using text
similarity + spatial proximity (Hungarian algorithm). Used for comparing Tesseract vs
PyMuPDF extraction on the same document.

### `ocr_render_verify/output/` — producing human-readable results

`visualise.py`: Renders image panels via `image_output()`. Available panels: `source`,
`recon`, `overlay`, `diff`, `diff_page_iou`, `diff_region_iou`, `diff_word_iou`,
`diff_word_iou_method` (method colour map), `boxes_original`, `boxes_tight`, `diff_gcc`.

`export.py`: `to_json()` — serialises a `ReconResult` to JSON. Every word entry has a `gcc`
key (empty dict if GCC did not run).

### `ocr_render_verify/__init__.py` — the orchestrator

The only file that imports from all subpackages and sequences the pipeline. Exports the
public API: `reconstruct()` and all public types.

Pipeline steps:
```
[1]  Load source image
[2]  Compute tbox for all words
[3]  Detect orientation for all words
[4]  NM line reconstruction (all orientations)
[5]  Hybrid per-word pass: GPA, GPA_BL, NMw compete; best IoU wins
[6]  GCC (if run_gcc=True)
[7]  Page IoU
[8]  Region metrics (if regions dict provided)
[9]  Word metrics
[10] Return ReconResult
```

---

## `dev/word_inspector.py` — per-word visual inspection tool

A standalone dev script (not part of the `ocr_render_verify` package; not imported by any library
module) that generates one PNG report per word for manual visual review. Entry point:
`inspect(source_path, extraction_path, word_idx_or_text, run_gcc_flag=False,
allow_rotate=True, out_dir=...)`. CLI: `python dev/word_inspector.py --doc {test_doc|source2}
--word-idx N | --word-text TEXT [--gcc] [--no-rotate]`.

**What it computes vs what it only displays.** The tool finds the word's bbox in the chosen
extraction JSON, computes its tbox via `add_tight_bboxes()`, binarises the crop via
`detect_background()` + `binarise()`, then runs `gpa_word()`, `baseline_x_word()`, and
`reconstruct_word()` (all 20 fonts) on that crop exactly as the real pipeline's per-word
hybrid pass would — except for one confirmed gap: it does **not** apply the
orientation-to-canonical rotation that `ocr_render_verify/__init__.py` applies before calling these same
functions (see `limitations.md` L-015). The winning canvas is the one with the highest IoU
that does not trip `triple_reject_threshold`.

**Seven report panels**, in order: (1) source crop, native size and upscaled; (2) binary
mask, native size and upscaled, background-polarity labelled; (3) bbox (orange) vs tbox
(cyan) overlaid on the source crop; (4) GPA / GPA_BL / NMw canvases side by side, IoU/S/D
labelled, winner highlighted with a green border and ★; (5) cp bar chart, source vs winner,
character-run boundaries marked; (6) rp bar chart, source vs winner, baseline row marked,
Pearson r in the title; (7) GCC vote summary, only present when `--gcc` is passed.

**Display conventions, both purely cosmetic and never affecting any computed number:**
- Every boolean mask (source binary, all three method canvases) is rendered ink-black on
  white via `_ink_to_gray()` — `True→0 (black)`, `False→255 (white)` — regardless of
  whether the source word's true background is light or dark. This matches how the actual
  printed document looks. Earlier versions rendered the raw `True→255/False→0` mapping
  directly, which displayed ink as white-on-black and could be mistaken for a
  background-detection error; it was not — `detect_background()` was always correct, only
  the display mapping was confusing.
- Every image panel uses `aspect='equal'` in `imshow`, and panel box dimensions are computed
  by `_panel_dims(tw, th)` from the word's actual pixel aspect ratio, so no panel ever
  stretches or squishes a word's true proportions.
- The cp and rp bar chart axes are locked to the same width:height ratio as the image
  panels via `ax.set_box_aspect(disp_th/disp_tw)`, so the column/row axes line up physically
  with the images above them.
- If a tbox is portrait (`th > tw`), every panel is rotated 90° CCW for display only — see
  `glossary.md`, "Display rotation (word inspector)", and `limitations.md` L-015 for the
  distinction between this cosmetic rotation and the separate, currently-missing
  orientation-to-canonical rotation that affects actual reconstruction. Disable with
  `--no-rotate`.

---

## `dev/tbox_overlay.py` — whole-page bbox-vs-tbox visual verification tool

A standalone dev script (not part of the `ocr_render_verify` package; not imported by any library
module) that draws every unit's extractor bounding box against its computed tbox on the full
source page, so an entire document can be scanned at once for bad boxes. It complements
`word_inspector.py` (one word, deep) and `sort_words.py` (a ranked crop table): this tool is
whole-page and tbox-only. CLI: `python dev/tbox_overlay.py [--doc {source2|test_doc}] |
[--source PATH --image PATH --adapter {tesseract|pymupdf|easyocr}] [--dpi N] [--page N]
[--out PATH] [--json PATH] [--width N]`. A PDF `--source` is handled automatically: the tool
renders the chosen page (`--page`, default 0) at `--dpi` (default 300) to a PNG, draws on
that PNG, and — for the OCR adapters — feeds that same PNG to the engine so the OCR raster and
the draw raster are identical; PyMuPDF instead keeps the PDF as its source (text layer) and
draws on the rendered PNG.

**What it exercises — the whole built pipeline, end to end.** Unlike the other dev tools it
does not reconstruct; it runs only the parts that exist through Step 2, for real: (1) the
named **adapter** runs the engine on the source and writes a schema-v1 JSON file to disk
(ocr-render-verify does not accept a hand-made JSON — the adapter generates it, D-034); (2) `io.load_units`
reads that JSON back into validated `Unit` objects (Step 1: E-codes, per-unit A-codes,
read-only fields); (3) the D-042 `Unit.to_dict()` shim converts each `Unit` to the legacy
`{text, bbox_norm}` dict the not-yet-migrated tbox pass consumes; (4) `add_tight_bboxes` and
`resolve_bbox_overlaps` measure and de-overlap. One run therefore tests the loaders, the
`Unit` class, the input contract, the shim, and the tbox pass together.

**Two source files may be involved.** `--source` is the file the engine runs on; `--image`
is the raster drawn on and measured for ink. For a born-digital PDF, PyMuPDF reads boxes from
the PDF text layer (`--source doc.pdf`) while ink is measured from a raster of the page
(`--image doc_300dpi.png`); `bbox_norm` is normalised to [0,1], so it maps onto any raster of
that page. For an image document (Tesseract/EasyOCR) the two files are the same.

**Colour key.** orange = extractor bbox; cyan = tbox; magenta = tbox fell back to the
extractor box because *no ink* was found in the search region (the real concern); red = a
partial overlap `resolve_bbox_overlaps` could not resolve (neither box fully inside the
other). The magenta case is deliberately distinguished from the common, benign case where
tbox equals the extractor box simply because that box was *already* ink-tight (ink present) —
the tool re-runs the module's crop + `detect_background` + `binarise` + `.any()` test,
read-only, to tell the two apart. Units that abstained at the loader on a bbox A-code (no
usable box) are reported in the console summary but not drawn.

---

## Public API

```python
from ocr_render_verify import reconstruct
from ocr_render_verify.types import (
    TextUnit, ReconResult, WordResult, IouTriple,
    CharPositions, GccFlag, GccWordResult,
)
```

Callers never import from internal submodules directly. `from ocr_render_verify.reconstruction.gpa
import gpa_word` is not part of the public API.

---

## Test suite structure

```
tests/
├── conftest.py               ← shared fixtures: bundled_font_path, all_font_paths,
│                                tiny_gray, tiny_binary
├── unit/
│   ├── test_imaging.py       ← POPULATED — 56 tests, every function in _imaging.py
│   ├── test_rendering.py     ← POPULATED — 31 tests, every function in _rendering.py
│   ├── test_types.py         ← placeholder, empty — pending Stage 6
│   ├── preprocessing/        ← test_tight_bbox.py, test_line_grouping.py,
│   │                            test_orientation.py — all placeholders, empty, pending
│   │                            Stage 6.1/6.2/6.3/6.4
│   ├── reconstruction/       ← test_gpa.py, test_nm.py, test_optimizer.py — all
│   │                            placeholders, empty, pending Stage 6.5/6.6/6.7
│   ├── certification/        ← test_gcc.py — placeholder, empty, pending Stage 6.8/6.9
│   ├── metrics/               ← test_pixel.py, test_matching.py — placeholders, empty
│   └── output/                ← test_export.py — placeholder, empty
└── integration/
    ├── test_stage1.py        ← POPULATED — 9 tests, smoke test on source-2.png via saved
    │                            TextUnits (local-only, skipped if source-2.png absent)
    ├── test_stage2.py        ← POPULATED — 31 tests, synthetic test document content and
    │                            structure validation
    ├── test_stage3.py        ← POPULATED — 18 tests, PyMuPDF/Tesseract extraction and
    │                            rasterization validation (skipped if Stage 3 outputs absent)
    ├── test_stage5.py        ← POPULATED — 9 tests, word_inspector.py output validation
    │                            (skipped if Stage 3 outputs absent)
    └── test_pipeline.py      ← placeholder, empty — pending Stage 9 (source-2 continuity)
```

"Placeholder, empty" means the file contains only a module docstring describing its intended
future scope and collects zero pytest items — confirmed directly (`pytest --collect-only`
reports 0 items for each). These are scaffolding left from the original architecture
restructure for the per-module unit tests scheduled in Stage 6 of the testing plan; they are
not missing files, they are intentionally unwritten until their stage is reached.

Total as of Stage 5 completion: 154 tests collected, 154 passing (87 unit + 67 integration).
Unit tests use synthetic numpy arrays. No OCR engine is needed. No source documents are
distributed. Integration tests are skipped when their required local files are absent.
