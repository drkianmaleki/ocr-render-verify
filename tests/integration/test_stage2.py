"""
tests/integration/test_stage2.py
=================================
Stage 2 — Synthetic document validation.

Validates the ground truth JSON produced by dev/generate_test_doc.py.
All tests operate on the JSON only — no library code, no OCR, no PDF parsing.

The ground truth is written by the `synthetic_page` fixture (tests/conftest.py), which runs
dev/generate_test_doc.py into a temporary folder. The tests skip only when reportlab is
not installed.

Test coverage:
  - JSON structure is valid and complete
  - All words have required fields with correct types
  - All bounding boxes are normalised in [0, 1]
  - All four orientations are represented
  - All typographic variations are present (font/size/style)
  - GCC positive test case exists and has correct metadata
  - Single-letter words present (upper and lower)
  - Roman numerals present (upper and lower)
  - Dark background and gray background words present
  - Confusable character words present
  - Tight-spacing words present
  - Long words (10+ chars) present
"""

import json
import os
import pytest

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def gt(synthetic_page):
    with open(synthetic_page['ground_truth'], encoding='utf-8') as f:
        return json.load(f)

@pytest.fixture(scope='module')
def words(gt):
    return gt['words']

@pytest.fixture(scope='module')
def vs(gt):
    """Validation summary section."""
    return gt['validation_summary']

# ---------------------------------------------------------------------------
# Structure tests
# ---------------------------------------------------------------------------

def test_top_level_keys(gt):
    """Required top-level keys are present."""
    required = {'document', 'version', 'page_width_pt', 'page_height_pt',
                'total_words', 'words', 'validation_summary'}
    assert required <= set(gt.keys()), (
        f"Missing keys: {required - set(gt.keys())}"
    )

def test_document_name(gt):
    assert gt['document'] == 'test_doc_v1'

def test_page_dimensions(gt):
    """Page dimensions are A4 in points."""
    assert 590 < gt['page_width_pt']  < 600, f"Unexpected page width {gt['page_width_pt']}"
    assert 835 < gt['page_height_pt'] < 848, f"Unexpected page height {gt['page_height_pt']}"

def test_word_count_matches(gt, words):
    assert gt['total_words'] == len(words), (
        f"total_words {gt['total_words']} does not match words list length {len(words)}"
    )

def test_minimum_word_count(words):
    """At least 150 words — catches accidental partial generation."""
    assert len(words) >= 150, f"Only {len(words)} words — document may be incomplete"

# ---------------------------------------------------------------------------
# Per-word field tests
# ---------------------------------------------------------------------------

def test_all_words_have_required_fields(words):
    required = {'word_id', 'text', 'bbox_norm', 'font', 'size_pt',
                'dark_background', 'orientation_deg', 'section', 'tags'}
    for w in words:
        missing = required - set(w.keys())
        assert not missing, f"Word {w.get('word_id')} '{w.get('text')}' missing: {missing}"

def test_no_empty_text(words):
    """No word has an empty or whitespace-only text string."""
    for w in words:
        assert w['text'].strip(), (
            f"Word {w['word_id']} has empty text"
        )

def test_all_bboxes_normalised(words):
    """
    All bbox_norm coordinates are well-formed and on or near the page.

    A small tolerance of 0.02 (≈17pt on an A4 page) is allowed beyond
    the [0, 1] range. This covers deliberate test conditions where a
    rotated word at the bottom of an orientation block extends past the
    page margin — for example, 'QUALITY' in the 90° column extends ~8pt
    below the bottom margin. These cases are intentional: they test how
    the library handles words whose bounding box touches or crosses the
    physical page edge.
    """
    TOLERANCE = 0.02
    for w in words:
        bn = w['bbox_norm']
        assert len(bn) == 4, f"Word {w['word_id']} bbox_norm has {len(bn)} elements"
        x0, y0, x1, y1 = bn
        assert -TOLERANCE <= x0 <= 1 + TOLERANCE, f"Word {w['word_id']} x0={x0:.4f} out of range"
        assert -TOLERANCE <= y0 <= 1 + TOLERANCE, f"Word {w['word_id']} y0={y0:.4f} out of range"
        assert -TOLERANCE <= x1 <= 1 + TOLERANCE, f"Word {w['word_id']} x1={x1:.4f} out of range"
        assert -TOLERANCE <= y1 <= 1 + TOLERANCE, f"Word {w['word_id']} y1={y1:.4f} out of range"
        assert x0 < x1, f"Word {w['word_id']} '{w['text']}': x0 >= x1 ({x0:.4f} >= {x1:.4f})"
        assert y0 < y1, f"Word {w['word_id']} '{w['text']}': y0 >= y1 ({y0:.4f} >= {y1:.4f})"

def test_word_ids_unique_sequential(words):
    ids = [w['word_id'] for w in words]
    assert ids == list(range(len(words))), "word_ids are not sequential from 0"

def test_orientation_values_valid(words):
    valid = {0, 90, 180, 270}
    for w in words:
        assert w['orientation_deg'] in valid, (
            f"Word {w['word_id']} has invalid orientation {w['orientation_deg']}"
        )

def test_font_names_are_strings(words):
    for w in words:
        assert isinstance(w['font'], str) and w['font'], (
            f"Word {w['word_id']} has invalid font: {w['font']!r}"
        )

def test_size_is_positive_number(words):
    for w in words:
        assert isinstance(w['size_pt'], (int, float)) and w['size_pt'] > 0, (
            f"Word {w['word_id']} has invalid size: {w['size_pt']}"
        )

# ---------------------------------------------------------------------------
# Typographic variation tests
# ---------------------------------------------------------------------------

def test_all_four_orientations_present(vs):
    present = set(vs['orientations_present'])
    assert present == {0, 90, 180, 270}, (
        f"Not all orientations present. Found: {present}"
    )

def test_multiple_font_sizes_present(vs):
    sizes = set(vs['sizes_used_pt'])
    assert len(sizes) >= 3, f"Only {len(sizes)} distinct sizes: {sizes}"
    assert min(sizes) <= 8, f"No small text (≤8pt). Smallest: {min(sizes)}"
    assert max(sizes) >= 12, f"No large text (≥12pt). Largest: {max(sizes)}"

def test_multiple_fonts_present(vs):
    assert len(vs['fonts_used']) >= 3, (
        f"Only {len(vs['fonts_used'])} fonts used: {vs['fonts_used']}"
    )

# ---------------------------------------------------------------------------
# Background variation tests
# ---------------------------------------------------------------------------

def test_dark_background_present(vs):
    assert vs['has_dark_background'], "No dark-background words in document"

def test_gray_background_present(vs):
    assert vs['has_gray_background'], "No gray-background words in document"

# ---------------------------------------------------------------------------
# GCC test target tests
# ---------------------------------------------------------------------------

def test_gcc_positive_test_exists(vs, words):
    assert vs['has_gcc_positive_test'], (
        "No GCC positive test target (gcc_positive tag) in document"
    )

def test_gcc_positive_word_is_llg(words):
    """The GCC positive test target must be 'LLG' with correct_text='LLC'."""
    gcc_words = [w for w in words if 'gcc_positive' in w['tags']]
    assert len(gcc_words) >= 1, "No word has gcc_positive tag"
    llg = next((w for w in gcc_words if w['text'] == 'LLG'), None)
    assert llg is not None, f"Expected 'LLG' as GCC target. Found: {[w['text'] for w in gcc_words]}"
    assert 'gcc_test' in llg, "GCC positive word missing gcc_test metadata"
    assert llg['gcc_test'].get('correct_text') == 'LLC', (
        f"Expected correct_text='LLC', got {llg['gcc_test'].get('correct_text')}"
    )
    assert llg['gcc_test'].get('expected_verdict') == 'AMBIGUOUS'

# ---------------------------------------------------------------------------
# Word length stress test tests
# ---------------------------------------------------------------------------

def test_single_letters_upper_present(vs, words):
    assert vs['has_single_letter_upper'], "No single-letter uppercase words"
    single_upper = [w for w in words if 'single_letter_upper' in w['tags']]
    texts = [w['text'] for w in single_upper]
    for ch in ['A', 'B', 'C', 'I', 'V', 'X']:
        assert ch in texts, f"Missing single uppercase letter: {ch}"

def test_single_letters_lower_present(vs, words):
    assert vs['has_single_letter_lower'], "No single-letter lowercase words"
    single_lower = [w for w in words if 'single_letter_lower' in w['tags']]
    texts = [w['text'] for w in single_lower]
    for ch in ['a', 'b', 'c', 'i', 'v', 'x']:
        assert ch in texts, f"Missing single lowercase letter: {ch}"

def test_roman_numerals_upper_present(vs, words):
    assert vs['has_roman_numeral_upper'], "No Roman numerals (uppercase)"
    roman = [w for w in words if 'roman_upper' in w['tags']]
    texts = [w['text'] for w in roman]
    for r in ['I', 'II', 'III', 'IV']:
        assert r in texts, f"Missing uppercase Roman numeral: {r}"

def test_roman_numerals_lower_present(vs, words):
    assert vs['has_roman_numeral_lower'], "No Roman numerals (lowercase)"
    roman = [w for w in words if 'roman_lower' in w['tags']]
    texts = [w['text'] for w in roman]
    for r in ['i', 'ii', 'iii', 'iv']:
        assert r in texts, f"Missing lowercase Roman numeral: {r}"

def test_long_words_present(vs, words):
    assert vs['has_long_words'], "No long words (10+ chars)"
    long_words = [w for w in words if 'long_word' in w['tags']]
    assert any(len(w['text']) >= 10 for w in long_words), (
        f"No word with 10+ chars in long_word group: {[w['text'] for w in long_words]}"
    )

# ---------------------------------------------------------------------------
# Confusable character tests
# ---------------------------------------------------------------------------

def test_confusable_words_present(vs, words):
    assert vs['has_confusable_chars'], "No confusable character words"

def test_multiple_confusable_groups_covered(words):
    """Confusable words cover multiple confusable groups."""
    confusable = [w['text'] for w in words if 'confusable' in w['tags']]
    assert len(confusable) >= 4, (
        f"Only {len(confusable)} confusable words. Expected at least 4."
    )

# ---------------------------------------------------------------------------
# Orientation block tests
# ---------------------------------------------------------------------------

def test_orientation_90_words_exist(words):
    orient_90 = [w for w in words if w['orientation_deg'] == 90]
    assert len(orient_90) >= 3, (
        f"Only {len(orient_90)} words with orientation_deg=90 (expected ≥ 3)"
    )

def test_orientation_180_words_exist(words):
    orient_180 = [w for w in words if w['orientation_deg'] == 180]
    assert len(orient_180) >= 3, (
        f"Only {len(orient_180)} words with orientation_deg=180 (expected ≥ 3)"
    )

def test_orientation_270_words_exist(words):
    orient_270 = [w for w in words if w['orientation_deg'] == 270]
    assert len(orient_270) >= 3, (
        f"Only {len(orient_270)} words with orientation_deg=270 (expected ≥ 3)"
    )

def test_orientation_blocks_have_pharmaceutical_content(words):
    """Orientation blocks contain real words, not just orientation labels."""
    orient_words = [
        w['text'] for w in words
        if w['orientation_deg'] in {90, 180, 270}
        and 'orientation_label' not in w['tags']
    ]
    assert len(orient_words) >= 8, (
        f"Only {len(orient_words)} non-label orientation words (expected ≥ 8)"
    )

# ---------------------------------------------------------------------------
# Tight spacing test
# ---------------------------------------------------------------------------

def test_tight_spacing_words_present(vs, words):
    assert vs['has_tight_spacing'], "No tight-spacing words in document"
    tight = [w for w in words if 'tight_spacing' in w['tags']]
    assert len(tight) >= 10, (
        f"Only {len(tight)} tight-spacing words (expected ≥ 10)"
    )
