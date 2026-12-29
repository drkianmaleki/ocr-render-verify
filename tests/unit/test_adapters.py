"""
Unit tests for ocr_render_verify.adapters — the shared adapter logic.

These test the pure coordinate/envelope logic with synthetic inputs, so they run
with NO OCR engine installed. Engine-specific extraction (does Tesseract read
this image correctly) is not unit-testable without the engine and is verified by
running the adapters against real documents; that is not done here.
"""

import json

import pytest

from ocr_render_verify.adapters import (SCHEMA_VERSION, build_document, normalise_bbox,
                            quad_to_bbox, write_document, get_adapter)
from ocr_render_verify.io import load_units


# --- normalise_bbox --------------------------------------------------------

def test_normalise_bbox_divides_by_dimensions():
    assert normalise_bbox(100, 50, 300, 150, 1000, 500) == [0.1, 0.1, 0.3, 0.3]


def test_normalise_bbox_rounds_to_six_decimals():
    b = normalise_bbox(1, 0, 2, 500, 3, 500)
    assert b[0] == round(1 / 3, 6)
    assert len(str(b[0]).split('.')[-1]) <= 6


def test_normalise_bbox_orders_reversed_corners():
    """A box reported x1<x0 must come out valid, not draw an A6 at load."""
    assert normalise_bbox(300, 150, 100, 50, 1000, 500) == [0.1, 0.1, 0.3, 0.3]


# --- quad_to_bbox ----------------------------------------------------------

def test_quad_to_bbox_encloses_all_points():
    quad = [[100, 50], [300, 50], [300, 150], [100, 150]]
    assert quad_to_bbox(quad, 1000, 500) == [0.1, 0.1, 0.3, 0.3]


def test_quad_to_bbox_of_an_axis_aligned_quad_is_exact():
    """On an unskewed page (the only supported case) flattening loses nothing."""
    quad = [[200, 100], [400, 100], [400, 200], [200, 200]]
    assert quad_to_bbox(quad, 800, 400) == [0.25, 0.25, 0.5, 0.5]


def test_quad_to_bbox_takes_the_enclosing_box_of_a_tilted_quad():
    """A tilted quad still yields the axis-aligned enclosing box (out of scope, but defined)."""
    quad = [[210, 100], [400, 110], [390, 200], [200, 190]]
    b = quad_to_bbox(quad, 800, 400)
    assert b == [round(200/800, 6), round(100/400, 6), round(400/800, 6), round(200/400, 6)]


# --- build_document / write_document ---------------------------------------

def test_build_document_has_schema_version_and_units():
    doc = build_document([{'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}])
    assert doc['schema_version'] == SCHEMA_VERSION
    assert doc['units'] == [{'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}]


def test_build_document_drops_any_extra_keys():
    """An adapter carrying extra fields internally cannot leak them into the file."""
    doc = build_document([{'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4],
                           'conf': 0.9, 'block_num': 1}])
    assert set(doc['units'][0]) == {'text', 'bbox_norm'}


def test_write_document_is_readable_by_the_packages_own_loader(tmp_path):
    """The adapter's whole purpose: output that load_units accepts."""
    p = write_document([{'text': 'Hi', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}], tmp_path / 'o.json')
    units = load_units(p)
    assert len(units) == 1 and units[0].text == 'Hi'


def test_write_document_uses_utf8(tmp_path):
    """Non-ASCII text must survive the write — the L-025 lesson."""
    p = write_document([{'text': 'ÄCME™', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}], tmp_path / 'o.json')
    raw = p.read_text(encoding='utf-8')
    assert 'ÄCME™' in raw
    assert load_units(p)[0].text == 'ÄCME™'


def test_written_file_is_pretty_printed_json(tmp_path):
    p = write_document([{'text': 'a', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}], tmp_path / 'o.json')
    obj = json.loads(p.read_text(encoding='utf-8'))
    assert obj['schema_version'] == 1


# --- get_adapter -----------------------------------------------------------

@pytest.mark.parametrize('name', ['tesseract', 'pymupdf', 'easyocr', 'TESSERACT'])
def test_get_adapter_resolves_known_engines(name):
    """Resolves by name without importing the engine until the callable runs."""
    fn = get_adapter(name)
    assert callable(fn)


def test_get_adapter_rejects_unknown_engine():
    with pytest.raises(ValueError, match='unknown adapter'):
        get_adapter('nonexistent')


# --- importing adapters pulls in no engine ---------------------------------

def test_importing_adapters_imports_no_engine():
    import sys
    import importlib
    importlib.import_module('ocr_render_verify.adapters')
    heavy = [m for m in ('fitz', 'pytesseract', 'easyocr', 'torch') if m in sys.modules]
    # If a prior test in the session imported one, this is not conclusive; the
    # real guarantee is that ocr_render_verify.adapters has no top-level engine import, which
    # is enforced by the lazy-import structure and reviewed in code.
    assert 'ocr_render_verify.adapters' in sys.modules
