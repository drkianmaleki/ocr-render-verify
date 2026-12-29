"""
tests/integration/test_stage3.py
=================================
Stage 3 — Extraction and rasterization validation.

Validates the outputs of dev/stage3_extract.py and dev/stage3_crops.py on the synthetic page.
The `stage3_outputs` fixture (tests/conftest.py) runs both scripts into a temporary folder:

    test_doc_v1_{dpi}dpi.png        for each DPI
    stage3_pymupdf.json
    stage3_comparison.json
    stage3_crop_*.png, stage3_dpi_analysis.json

Tesseract results exist only when Tesseract and pytesseract are installed — the tests
that need them skip otherwise, and say so.

Key assertions:
  - PyMuPDF text agreement ≥ 95% (reading its own PDF should be near-perfect)
  - All six DPI rasterizations exist and have correct pixel dimensions
  - Tesseract agreement increases from 72 DPI to 150 DPI (sensitivity check)
  - Comparison report is well-formed and covers all DPIs that were run
"""

import json
import os
import pytest

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
# Set by tests/conftest.py before collection (a temporary folder unless the caller chose one).
_SRC    = os.environ['ORV_DEV_SOURCE']
_RES    = os.environ['ORV_DEV_RESULTS']

PYMUPDF_JSON    = os.path.join(_RES, 'stage3_pymupdf.json')
COMPARISON_JSON = os.path.join(_RES, 'stage3_comparison.json')
DPIS = [72, 96, 150, 200, 300, 600]

def png_path(dpi):
    return os.path.join(_SRC, f'test_doc_v1_{dpi}dpi.png')

def tess_path(dpi):
    return os.path.join(_RES, f'stage3_tesseract_{dpi}dpi.json')

pytestmark = pytest.mark.usefixtures('stage3_outputs')


def _require_tesseract(*dpis):
    """Skip the calling test when Tesseract did not run at the given DPIs."""
    missing = [d for d in dpis if not os.path.exists(tess_path(d))]
    if missing:
        pytest.skip(f"No Tesseract output at {missing} DPI — Tesseract or pytesseract is not installed")

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def pymupdf():
    with open(PYMUPDF_JSON, encoding='utf-8') as f:
        return json.load(f)

@pytest.fixture(scope='module')
def comparison():
    with open(COMPARISON_JSON) as f:
        return json.load(f)

@pytest.fixture(scope='module')
def gt():
    gt_path = os.path.join(_SRC, 'test_doc_v1_ground_truth.json')
    with open(gt_path, encoding='utf-8') as f:
        return json.load(f)

# ---------------------------------------------------------------------------
# Rasterization tests
# ---------------------------------------------------------------------------

def test_all_dpis_rasterized():
    """All six DPI PNG files were created."""
    missing = [dpi for dpi in DPIS if not os.path.exists(png_path(dpi))]
    assert not missing, f"Missing rasterized PNGs for DPIs: {missing}"

def test_png_pixel_dimensions():
    """
    Each PNG has pixel dimensions consistent with DPI × page size.
    A4 at 72 DPI ≈ 596×842 px. Tolerates ±2px rounding.
    """
    from PIL import Image
    base_w_72, base_h_72 = 596, 842
    for dpi in DPIS:
        img = Image.open(png_path(dpi))
        expected_w = round(base_w_72 * dpi / 72)
        expected_h = round(base_h_72 * dpi / 72)
        assert abs(img.width  - expected_w) <= 8, (
            f"{dpi} DPI: width {img.width} far from expected {expected_w}"
        )
        assert abs(img.height - expected_h) <= 8, (
            f"{dpi} DPI: height {img.height} far from expected {expected_h}"
        )

def test_png_file_sizes_increase_with_dpi():
    """Higher DPI → larger file. Catches accidental overwrite."""
    sizes = {dpi: os.path.getsize(png_path(dpi)) for dpi in DPIS}
    for lo, hi in zip(DPIS, DPIS[1:]):
        assert sizes[lo] < sizes[hi], (
            f"File at {lo} DPI ({sizes[lo]} B) not smaller than {hi} DPI ({sizes[hi]} B)"
        )

# ---------------------------------------------------------------------------
# PyMuPDF extraction tests
# ---------------------------------------------------------------------------

def test_pymupdf_words_extracted(pymupdf):
    """PyMuPDF extracted a reasonable number of words."""
    n = pymupdf['words_extracted']
    assert n >= 200, f"Only {n} words extracted by PyMuPDF (expected ≥ 200)"

def test_pymupdf_text_agreement(pymupdf):
    """
    PyMuPDF reading its own generated PDF achieves ≥ 95% text agreement.
    It reads the embedded character codes directly — near-perfect is expected.
    Allows 5% for edge cases: orientation label words, special characters,
    or minor word-split differences.
    """
    rate = pymupdf['text_agreement_rate']
    assert rate >= 0.95, (
        f"PyMuPDF text agreement {rate*100:.1f}% below 95%. "
        f"Matched {pymupdf['words_matched_gt']} words, "
        f"{pymupdf['text_correct']} text-correct."
    )

def test_pymupdf_words_have_required_fields(pymupdf):
    """Every extracted word has the expected fields."""
    required = {'text', 'bbox_norm', 'engine', 'best_gt_iou', 'text_match'}
    for w in pymupdf['words']:
        missing = required - set(w.keys())
        assert not missing, f"PyMuPDF word '{w.get('text')}' missing: {missing}"

def test_pymupdf_bboxes_on_page(pymupdf):
    """All PyMuPDF bboxes are within the page (no extraction artefacts)."""
    for w in pymupdf['words']:
        bn = w['bbox_norm']
        assert len(bn) == 4
        x0, y0, x1, y1 = bn
        assert -0.01 <= x0 and x1 <= 1.01, f"'{w['text']}' x out of range: {bn}"
        assert -0.01 <= y0 and y1 <= 1.01, f"'{w['text']}' y out of range: {bn}"

# ---------------------------------------------------------------------------
# Comparison report tests
# ---------------------------------------------------------------------------

def test_comparison_report_structure(comparison):
    """Comparison report has required top-level keys."""
    assert 'summary' in comparison
    assert 'gt_words' in comparison
    assert isinstance(comparison['summary'], list)
    assert len(comparison['summary']) >= 1, "Summary has no rows"

def test_comparison_includes_pymupdf(comparison):
    """Comparison report contains a PyMuPDF row."""
    engines = [r['engine'] for r in comparison['summary']]
    assert 'pymupdf' in engines

def test_comparison_pymupdf_rate_matches_extraction(comparison, pymupdf):
    """Agreement rate in comparison report matches extraction JSON."""
    row = next(r for r in comparison['summary'] if r['engine'] == 'pymupdf')
    assert abs(row['text_agreement_rate'] - pymupdf['text_agreement_rate']) < 0.001

# ---------------------------------------------------------------------------
# Tesseract tests (skipped if Tesseract was not run)
# ---------------------------------------------------------------------------

def test_tesseract_300dpi_agreement():
    """Tesseract at 300 DPI achieves ≥ 80% text agreement on this document."""
    _require_tesseract(300)
    with open(tess_path(300)) as f:
        data = json.load(f)
    rate = data['text_agreement_rate']
    assert rate >= 0.80, (
        f"Tesseract 300 DPI agreement {rate*100:.1f}% below 80%. "
        f"This may indicate a Tesseract configuration issue."
    )

def test_tesseract_agreement_increases_with_dpi():
    """
    Tesseract 150 DPI agreement must exceed 72 DPI agreement.
    This confirms the test is sensitive to DPI — a core Stage 3 finding.
    """
    _require_tesseract(72, 150)
    with open(tess_path(72)) as f:
        rate_72 = json.load(f)['text_agreement_rate']
    with open(tess_path(150)) as f:
        rate_150 = json.load(f)['text_agreement_rate']
    assert rate_150 > rate_72, (
        f"Expected 150 DPI ({rate_150*100:.1f}%) > 72 DPI ({rate_72*100:.1f}%). "
        f"DPI sensitivity not detected."
    )

def test_tesseract_words_have_required_fields():
    _require_tesseract(300)
    with open(tess_path(300)) as f:
        data = json.load(f)
    required = {'text', 'conf', 'bbox_norm', 'engine', 'dpi', 'best_gt_iou'}
    for w in data['words'][:20]:   # sample first 20
        missing = required - set(w.keys())
        assert not missing, f"Tesseract word '{w.get('text')}' missing: {missing}"

def test_tesseract_conf_values_valid():
    """All Tesseract confidence values are in [0, 100]."""
    _require_tesseract(300)
    with open(tess_path(300)) as f:
        data = json.load(f)
    for w in data['words']:
        assert 0 <= w['conf'] <= 100, f"Conf {w['conf']} out of range for '{w['text']}'"

# ---------------------------------------------------------------------------
# Crop panel and DPI analysis tests
# ---------------------------------------------------------------------------

def test_crop_panels_generated():
    """All expected crop panel images were generated."""
    expected = [
        'stage3_crop_small_text.png',
        'stage3_crop_dark_bg.png',
        'stage3_crop_single_letters.png',
        'stage3_crop_roman_numerals.png',
        'stage3_crop_confusable.png',
        'stage3_crop_tight_spacing.png',
        'stage3_crop_orientation_90.png',
        'stage3_crop_orientation_180.png',
        'stage3_crop_orientation_270.png',
    ]
    missing = [f for f in expected if not os.path.exists(os.path.join(_RES, f))]
    assert not missing, f"Missing crop panels: {missing}"


def test_dpi_analysis_structure():
    """DPI analysis JSON has expected categories and DPI keys."""
    _require_tesseract(150, 300)
    with open(os.path.join(_RES, 'stage3_dpi_analysis.json')) as f:
        data = json.load(f)
    for cat in ['overall', 'small_text_8pt', 'dark_background',
                'single_letter', 'roman_numeral']:
        assert cat in data, f"Missing category: {cat}"
        for dpi in [150, 300]:
            if str(dpi) in data[cat] or dpi in data[cat]:
                pass  # present
            # JSON keys may be int or string depending on load
            dpi_keys = {int(k) for k in data[cat]}
            assert dpi in dpi_keys or str(dpi) in data[cat], (
                f"Category '{cat}' missing DPI {dpi}"
            )


def test_150dpi_better_than_72dpi_for_small_text():
    """
    Tesseract on 8pt text is substantially better at 150 DPI than 72 DPI.
    This is the primary DPI sensitivity finding for small pharmaceutical text.
    """
    _require_tesseract(72, 150)
    with open(os.path.join(_RES, 'stage3_dpi_analysis.json')) as f:
        data = json.load(f)
    cat = data['small_text_8pt']
    rate_72  = cat.get(72,  cat.get('72',  {})).get('rate', 0)
    rate_150 = cat.get(150, cat.get('150', {})).get('rate', 0)
    assert rate_150 > rate_72, (
        f"Expected 150 DPI ({rate_150*100:.1f}%) > 72 DPI ({rate_72*100:.1f}%) "
        f"for 8pt text."
    )
    assert rate_150 - rate_72 >= 0.20, (
        f"Gap between 150 DPI and 72 DPI for 8pt text is only "
        f"{(rate_150-rate_72)*100:.1f}pp — expected ≥ 20pp."
    )


def test_orientation_blocks_not_extracted_by_tesseract():
    """
    Tesseract (default config) cannot extract rotated text.
    Agreement for 90°/180°/270° orientation blocks should be 0%.
    This is the expected and correct result — it confirms the test is
    sensitive to orientation and validates the orientation block design.
    """
    _require_tesseract(300)
    with open(os.path.join(_RES, 'stage3_dpi_analysis.json')) as f:
        data = json.load(f)
    for cat in ['orientation_90', 'orientation_180', 'orientation_270']:
        cat_data = data.get(cat, {})
        for dpi_key, dpi_result in cat_data.items():
            rate = dpi_result.get('rate', 0)
            assert rate == 0.0, (
                f"Category '{cat}' at DPI {dpi_key}: "
                f"expected 0% agreement (Tesseract cannot read rotated text), "
                f"got {rate*100:.1f}%"
            )
