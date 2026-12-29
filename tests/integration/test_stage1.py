"""
tests/integration/test_stage1.py
=================================
Stage 1 — Install and smoke test, on the synthetic page.

Runs the library end to end on the synthetic page written by dev/generate_test_doc.py
(300 DPI raster, PyMuPDF text-layer units) and checks the result against a baseline
measured on that page.

History: up to v0.16.19 this module ran on a private third-party page and its cached
Tesseract output (220 words, page IoU 0.651402). Neither file is distributed, so the
public suite pins the same checks to the synthetic page instead. The private-page numbers
are quoted in the README and in docs/; they cannot be reproduced from this repository.

Baseline on the synthetic page (measured December 2026; Linux, Python 3.10, PyMuPDF 1.28):
    Units supplied   : 253   (PyMuPDF text layer; the ground truth has 250 words)
    Units examined   : 252   (one unit abstains at the loader with A9 — its box crosses
                              the bottom edge of the page)
    Page IoU         : 0.4237
    Method dist      : GPA=143, NM=59, NMw=50   (GPA_BL wins no word on this page)

The page IoU is far below the private page's 0.65 because this page is built to be hard:
white text on a dark block, rotated text, 8 pt text and single letters.
"""

import json
import os

import pytest
from PIL import Image

# ---------------------------------------------------------------------------
# Baseline constants for the synthetic page
#
# Ranges, not exact values: the hybrid winner-selection pass can tip a borderline
# word to another method across Python, Pillow and FreeType versions, and PyMuPDF's
# word segmentation is a heuristic that may change between releases.
# ---------------------------------------------------------------------------
_BASELINE_PAGE_IOU_MIN  = 0.40
_BASELINE_PAGE_IOU_MAX  = 0.45
_BASELINE_MIN_EXAMINED  = 240     # of the 253 units PyMuPDF supplies
_BASELINE_MAX_DOOR      = 3       # units allowed to abstain at the loader
_BASELINE_GPA_MIN       = 120     # GPA must stay the dominant method
_ALLOWED_METHODS        = {'GPA', 'GPA_BL', 'NM', 'NMw'}

pytestmark = pytest.mark.usefixtures('stage3_outputs')


# ---------------------------------------------------------------------------
# Shared fixtures — run reconstruct() once per test session
# ---------------------------------------------------------------------------
@pytest.fixture(scope='module')
def units(stage3_outputs):
    """The PyMuPDF text-layer extraction of the synthetic page as schema-v1 units."""
    with open(os.path.join(stage3_outputs['results'], 'stage3_pymupdf.json'), encoding='utf-8') as f:
        ref = json.load(f)
    return [{'text': w['text'], 'bbox_norm': w['bbox_norm']} for w in ref['words']]


@pytest.fixture(scope='module')
def recon_result(stage3_outputs, units):
    """
    Run the full pipeline on the 300 DPI raster of the synthetic page.
    Cached for the whole module so the one-to-two-minute run happens once.
    """
    from ocr_render_verify import reconstruct

    img = Image.open(os.path.join(stage3_outputs['source'], 'test_doc_v1_300dpi.png'))
    return reconstruct(
        units, img,
        line_method='NM',
        word_methods=['GPA', 'GPA_BL', 'NMw'],
        run_gcc=False,
        verbose=False,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_library_importable():
    """Library installs cleanly and all public names are accessible."""
    import ocr_render_verify
    from ocr_render_verify import reconstruct
    from ocr_render_verify.types import (
        TextUnit, IouTriple, WordResult, RegionResult,
        ReconResult, CharPositions, GccFlag, GccWordResult,
    )
    from ocr_render_verify.config import CFG, GCC_CFG
    from ocr_render_verify.preprocessing import add_tight_bboxes, group_lines
    from ocr_render_verify.reconstruction import gpa_word, baseline_x_word, reconstruct_word
    from ocr_render_verify.certification import run_gcc
    from ocr_render_verify.metrics import page_iou, compute_word_metrics
    from ocr_render_verify._imaging import binarise, cp_runs, rp
    from ocr_render_verify._rendering import render_char, glyph_natural_dims


def test_word_count(recon_result, units):
    """
    Every supplied unit is accounted for: it is either examined or it abstained at the
    loader with a reason code. On this page one unit abstains (A9).
    """
    assert len(recon_result.all_units) == len(units)
    at_door = [u for u in recon_result.all_units if u.reason is not None]
    assert len(recon_result.words) + len(at_door) == len(units)
    assert len(at_door) <= _BASELINE_MAX_DOOR, (
        f"{len(at_door)} units abstained at the loader: {[u.reason for u in at_door]}"
    )
    assert len(recon_result.words) >= _BASELINE_MIN_EXAMINED


def test_page_iou(recon_result):
    """
    Page IoU is within the expected range for the synthetic page (baseline 0.4237).
    Values outside the range indicate a real regression — an algorithm bug, a font
    change, or a change to the page itself.
    """
    iou = recon_result.page_iou.iou
    assert iou >= _BASELINE_PAGE_IOU_MIN, (
        f"Page IoU {iou:.6f} below minimum {_BASELINE_PAGE_IOU_MIN:.4f} — "
        f"reconstruction has regressed significantly"
    )
    assert iou <= _BASELINE_PAGE_IOU_MAX, (
        f"Page IoU {iou:.6f} above maximum {_BASELINE_PAGE_IOU_MAX:.4f} — "
        f"unexpectedly high (check for accidental change in test data)"
    )


def test_method_distribution(recon_result):
    """
    Method distribution has the correct structure on any platform.

    Exact counts are not checked because borderline words can switch method between
    library versions. The structural checks below catch real algorithmic regressions.
    """
    dist = {}
    for w in recon_result.words:
        dist[w.method_name] = dist.get(w.method_name, 0) + 1

    # All examined words must be assigned a known method
    assert sum(dist.values()) == len(recon_result.words)
    assert set(dist) <= _ALLOWED_METHODS, f"Unknown method names: {set(dist) - _ALLOWED_METHODS}"

    # GPA must remain the dominant method (catches algorithmic failure)
    assert dist.get('GPA', 0) >= _BASELINE_GPA_MIN, (
        f"GPA won only {dist.get('GPA', 0)} words (expected >= {_BASELINE_GPA_MIN}). "
        f"Full distribution: {dist}"
    )
    assert max(dist, key=dist.get) == 'GPA', f"GPA is no longer the dominant method: {dist}"


def test_tbox_attribute(recon_result):
    """
    Every WordResult has .tbox (Stage 0 rename from tight_bbox_norm).
    The old attribute name must be gone.
    """
    for w in recon_result.words:
        assert hasattr(w, 'tbox'), f"Missing .tbox on WordResult for '{w.text}'"
        assert not hasattr(w, 'tight_bbox_norm'), (
            f"Old attribute 'tight_bbox_norm' still present on '{w.text}'"
        )
        assert len(w.tbox) == 4, f".tbox should be [x0,y0,x1,y1] for '{w.text}'"


def test_json_export_uses_tbox(recon_result):
    """JSON export uses 'tbox' key, not 'tight_bbox_norm' (Stage 0)."""
    import json as _json
    from ocr_render_verify.output.export import to_json
    exported = _json.loads(to_json(recon_result))
    first_word = exported['words'][0]
    assert 'tbox' in first_word, (
        f"JSON missing 'tbox' key. Present keys: {list(first_word.keys())}"
    )
    assert 'tight_bbox_norm' not in first_word, (
        "Old JSON key 'tight_bbox_norm' still present in export"
    )


def test_font_policy(recon_result):
    """
    All fonts come from the bundled ocr_render_verify/fonts/data/ directory.
    No system font paths. WEIGHTS is not exported (Stage 0b).
    """
    import ocr_render_verify.fonts as af

    assert not hasattr(af, 'WEIGHTS'), (
        "WEIGHTS still exported from ocr_render_verify.fonts — Stage 0b incomplete"
    )
    assert hasattr(af, 'verify_fonts'), (
        "verify_fonts() not exported from ocr_render_verify.fonts"
    )
    assert len(af.FONT_PATHS) == 20, (
        f"Expected 20 bundled fonts, got {len(af.FONT_PATHS)}"
    )
    for p in af.FONT_PATHS:
        assert 'fonts/data' in p.replace('\\', '/'), (
            f"Font path is outside bundled directory: {p}"
        )
        assert os.path.exists(p), f"Bundled font file missing on disk: {p}"


def test_iou_triple_sums_to_one(recon_result):
    """IoU + Surplus + Deficit = 1.0 for every word (mathematical invariant)."""
    for w in recon_result.words:
        total = w.iou_tight.iou + w.iou_tight.surplus + w.iou_tight.deficit
        assert abs(total - 1.0) < 1e-5, (
            f"IoU triple does not sum to 1.0 for '{w.text}': "
            f"iou={w.iou_tight.iou:.4f} s={w.iou_tight.surplus:.4f} "
            f"d={w.iou_tight.deficit:.4f} sum={total:.6f}"
        )


def test_gcc_not_run(recon_result):
    """GCC was not requested — gcc_results should be empty."""
    assert recon_result.gcc_results == [], (
        f"gcc_results is not empty: {len(recon_result.gcc_results)} entries"
    )
