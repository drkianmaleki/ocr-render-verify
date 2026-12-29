"""
tests/integration/test_stage5.py
===================================
Stage 5 — Word inspector tool validation.

Runs the inspector on three representative words from the synthetic document
and verifies the output files are valid PNG images with reasonable dimensions.

Inputs come from the `stage3_outputs` fixture (tests/conftest.py): the 300 DPI raster of the
synthetic page and its PyMuPDF extraction, both written to a temporary folder. The
inspector needs matplotlib.
"""

import json
import os
import pytest
from PIL import Image

_ROOT       = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
# Set by tests/conftest.py before collection (a temporary folder unless the caller chose one).
_RES        = os.environ['ORV_DEV_RESULTS']
_IMAGE      = os.path.join(os.environ['ORV_DEV_SOURCE'], 'test_doc_v1_300dpi.png')
_EXTRACTION = os.path.join(_RES, 'stage3_pymupdf.json')

pytestmark = pytest.mark.usefixtures('stage3_outputs')

import sys
sys.path.insert(0, _ROOT)


def _out_path(text, idx):
    safe = text.replace('/', '_').replace('\\', '_').replace(':', '_')
    return os.path.join(_RES, f'inspect_{safe}_{idx}.png')


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def inspector():
    pytest.importorskip('matplotlib', reason='the word inspector draws with matplotlib')
    from dev.word_inspector import inspect as _inspect
    return _inspect


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_normal_word_runs_without_error(inspector):
    """Inspector runs on a standard 10pt body-text word (SynthMix, idx=6)."""
    out = inspector(_IMAGE, _EXTRACTION, 6, run_gcc_flag=False)
    assert os.path.exists(out), f"Output file not created: {out}"


def test_gcc_positive_word(inspector):
    """Inspector runs on LLG (GCC positive target, idx=99) with GCC enabled."""
    out = inspector(_IMAGE, _EXTRACTION, 99, run_gcc_flag=True)
    assert os.path.exists(out)


def test_dark_background_word(inspector):
    """Inspector runs on a word from the dark background section (idx=208)."""
    out = inspector(_IMAGE, _EXTRACTION, 208, run_gcc_flag=False)
    assert os.path.exists(out)


def test_output_is_valid_png(inspector):
    """Output file is a readable PNG image."""
    out = inspector(_IMAGE, _EXTRACTION, 6, run_gcc_flag=False)
    img = Image.open(out)
    assert img.format == 'PNG'
    assert img.mode  in ('RGB', 'RGBA'), f'Unexpected image mode: {img.mode}'


def test_output_has_reasonable_dimensions(inspector):
    """Output panel image is at least 800×600px (confirms all panels rendered)."""
    out = inspector(_IMAGE, _EXTRACTION, 6, run_gcc_flag=False)
    img = Image.open(out)
    assert img.width  >= 800,  f"Image too narrow: {img.width}px"
    assert img.height >= 600,  f"Image too short:  {img.height}px"


def test_find_word_by_text(inspector):
    """Inspector finds and runs on a word specified by text rather than index."""
    out = inspector(_IMAGE, _EXTRACTION, 'SynthMix', run_gcc_flag=False)
    assert os.path.exists(out)


def test_roman_numeral_word(inspector):
    """Inspector handles a short lowercase Roman numeral word (iii, idx=153)."""
    out = inspector(_IMAGE, _EXTRACTION, 153, run_gcc_flag=False)
    assert os.path.exists(out)


def test_orientation_word(inspector):
    """Inspector handles a 90° orientation word (CERTIFIED, idx=239)."""
    out = inspector(_IMAGE, _EXTRACTION, 239, run_gcc_flag=False)
    assert os.path.exists(out)


def test_gcc_flags_llg_as_ambiguous():
    """
    GCC must flag 'LLG' as AMBIGUOUS — the canonical finding of the project.
    This is not just a tool test; it confirms the GCC algorithm works end-to-end.
    """
    from ocr_render_verify.certification import run_gcc
    from ocr_render_verify._imaging import binarise, detect_background
    import numpy as np
    from PIL import Image as PILImage

    source_arr  = np.array(PILImage.open(_IMAGE).convert('RGB'))
    ph, pw      = source_arr.shape[:2]
    source_gray = source_arr.mean(axis=2).astype(np.uint8)

    with open(_EXTRACTION) as f:
        ext = json.load(f)
    words = ext if isinstance(ext, list) else ext.get('words', [])
    llg_entries = [(i, w) for i, w in enumerate(words) if w['text'] == 'LLG']
    assert llg_entries, "LLG not found in PyMuPDF extraction"

    idx, entry = llg_entries[0]
    from ocr_render_verify.preprocessing.tight_bbox import add_tight_bboxes
    unit  = add_tight_bboxes([dict(entry)], source_arr, pw, ph)[0]
    tbox  = unit.get('tbox', entry['bbox_norm'])
    x0    = round(tbox[0] * pw); y0 = round(tbox[1] * ph)
    x1    = round(tbox[2] * pw); y1 = round(tbox[3] * ph)
    gray  = source_gray[y0:y1, x0:x1]
    dark  = detect_background(gray, x0, y0, source_gray, pw, ph)
    tbin  = binarise(gray, dark_background=dark)

    gcc_r = run_gcc(idx, 'LLG', tbin, y1 - y0)
    assert gcc_r.is_ambiguous, (
        f"GCC did not flag 'LLG' as AMBIGUOUS. "
        f"Flags: {gcc_r.flags}. "
        "This is the canonical finding of the project — if this fails, "
        "the GCC algorithm has regressed."
    )
    assert gcc_r.flags[0].sub_wins >= 10, (
        f"Expected ≥ 10/20 fonts (ambiguity_threshold=0.5) to prefer C over G. "
        f"Got {gcc_r.flags[0].sub_wins}/20. "
        "Note: the 18/20 finding is on a private page (corporate font); "
        "the synthetic document uses DejaVuSans which is in the voting pool."
    )
