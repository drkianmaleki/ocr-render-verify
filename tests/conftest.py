"""
tests/conftest.py
=================
Shared pytest configuration and fixtures for the ocr-render-verify test suite.

Fixture availability:
    bundled_font_path   : absolute path to DejaVuSans.ttf (always present)
    all_font_paths      : all 20 bundled font paths (always present)
    tiny_gray           : 20×40 uint8 grayscale numpy array (synthetic)
    tiny_binary         : 20×40 bool numpy array with 3 character-like ink runs
    synthetic_page      : the synthetic test page (PDF + ground truth), written once per session
    stage3_outputs      : rasters, extractions and crop panels made from that page

The integration tests run on the synthetic page from dev/generate_test_doc.py. Nothing is
read from, or written to, dev/source/ or dev/results/ in the checkout: the dev scripts are
pointed at a temporary folder through ORV_DEV_SOURCE / ORV_DEV_RESULTS for the session.
Set both variables yourself to reuse a folder between runs (it is then left in place).
"""

import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pytest

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
_DEV = os.path.join(_ROOT, 'dev')


# ---------------------------------------------------------------------------
# Synthetic page — generated into a scratch folder, once per session
# ---------------------------------------------------------------------------

def pytest_configure(config):
    """Runs before collection, so test modules can read the two folders at import time."""
    # Tesseract's OpenMP threads busy-wait; on a loaded machine that can turn a half-second
    # page into minutes. One thread is the usual advice and is plenty for a single page.
    os.environ.setdefault('OMP_THREAD_LIMIT', '1')
    if os.environ.get('ORV_DEV_SOURCE') and os.environ.get('ORV_DEV_RESULTS'):
        return
    base = tempfile.mkdtemp(prefix='orv-synthetic-')
    os.environ['ORV_DEV_SOURCE'] = os.path.join(base, 'source')
    os.environ['ORV_DEV_RESULTS'] = os.path.join(base, 'results')
    config._orv_scratch = base


def pytest_unconfigure(config):
    base = getattr(config, '_orv_scratch', None)
    if base:
        shutil.rmtree(base, ignore_errors=True)
        os.environ.pop('ORV_DEV_SOURCE', None)
        os.environ.pop('ORV_DEV_RESULTS', None)


def _run_dev(script, *args):
    """Run one dev script exactly as a user would, with the repository root importable."""
    env = dict(os.environ)
    env['PYTHONPATH'] = _ROOT + os.pathsep + env.get('PYTHONPATH', '')
    env['MPLBACKEND'] = 'Agg'
    proc = subprocess.run([sys.executable, os.path.join(_DEV, script), *args], env=env,
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if proc.returncode != 0:
        raise RuntimeError(f'dev/{script} failed\n{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}')


@pytest.fixture(scope='session')
def synthetic_page():
    """Paths of the synthetic page: {'source', 'pdf', 'ground_truth'}."""
    pytest.importorskip('reportlab', reason='reportlab writes the synthetic page: pip install reportlab')
    src = os.environ['ORV_DEV_SOURCE']
    pdf = os.path.join(src, 'test_doc_v1.pdf')
    gt = os.path.join(src, 'test_doc_v1_ground_truth.json')
    if not (os.path.exists(pdf) and os.path.exists(gt)):
        _run_dev('generate_test_doc.py')
    return {'source': src, 'pdf': pdf, 'ground_truth': gt}


@pytest.fixture(scope='session')
def stage3_outputs(synthetic_page):
    """
    Everything dev/stage3_extract.py and dev/stage3_crops.py write for the synthetic page.
    Tesseract results are present only when Tesseract and pytesseract are installed.
    """
    pytest.importorskip('fitz', reason='PyMuPDF rasterises the synthetic page: pip install pymupdf')
    res = os.environ['ORV_DEV_RESULTS']
    if not os.path.exists(os.path.join(res, 'stage3_comparison.json')):
        _run_dev('stage3_extract.py')
    if not os.path.exists(os.path.join(res, 'stage3_dpi_analysis.json')):
        _run_dev('stage3_crops.py')
    return dict(synthetic_page, results=res)


# ---------------------------------------------------------------------------
# Font fixtures — always available (bundled fonts ship with the library)
# ---------------------------------------------------------------------------

@pytest.fixture(scope='session')
def bundled_font_path():
    """Absolute path to the bundled DejaVuSans.ttf."""
    from ocr_render_verify.fonts import FONT_PATHS
    sans = [p for p in FONT_PATHS if 'DejaVuSans.ttf' in p]
    assert sans, "DejaVuSans.ttf not found in FONT_PATHS"
    return sans[0]


@pytest.fixture(scope='session')
def all_font_paths():
    """All 20 bundled font paths, verified to exist on disk."""
    from ocr_render_verify.fonts import get_font_paths
    paths = get_font_paths()
    assert len(paths) == 20
    return paths


# ---------------------------------------------------------------------------
# Synthetic image fixtures — deterministic, no file I/O
# ---------------------------------------------------------------------------

@pytest.fixture
def tiny_gray():
    """
    20×40 uint8 grayscale array simulating a word crop on white background.
    Three 'character' columns of dark ink with gaps between them.
    """
    arr = np.full((20, 40), 240, dtype=np.uint8)   # light background
    arr[4:16, 2:10]  = 30   # character 1
    arr[4:16, 14:22] = 30   # character 2
    arr[4:16, 26:36] = 30   # character 3
    return arr


@pytest.fixture
def tiny_binary(tiny_gray):
    """Binary mask of tiny_gray (ink=True) using default threshold."""
    from ocr_render_verify._imaging import binarise
    return binarise(tiny_gray, dark_background=False)
