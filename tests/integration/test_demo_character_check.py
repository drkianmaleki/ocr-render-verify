"""
tests/integration/test_demo_character_check.py
===============================================
The public demo (dev/demo_character_check.py) on the synthetic page.

These tests pin the structure of what the demo reports and the one behaviour that held at
every resolution measured: on this page the correct reading 'LLG' scores a higher word
IoU than the injected misread 'LLC'. The per-font vote of the character check is NOT
pinned to a verdict here, because it changes with resolution (see the README): the test
only checks that a vote over the 20 bundled fonts was taken.
"""

import os
import sys

import pytest

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, _ROOT)

pytestmark = pytest.mark.usefixtures('stage3_outputs')


@pytest.fixture(scope='module')
def demo():
    pytest.importorskip('fitz', reason='PyMuPDF rasterises the synthetic page: pip install pymupdf')
    import dev.demo_character_check as mod
    return mod


@pytest.fixture(scope='module')
def rows(demo):
    return demo.llg_case(demo.ensure_page(), [150, 300])


def test_demo_reports_both_claims_at_each_resolution(rows):
    assert [(r['dpi'], r['claim']) for r in rows] == [
        (150, 'LLG'), (150, 'LLC'), (300, 'LLG'), (300, 'LLC')]
    for r in rows:
        assert abs(r['iou'] + r['surplus'] + r['deficit'] - 1.0) < 1e-3


def test_character_check_takes_a_vote_over_all_bundled_fonts(rows):
    for r in rows:
        assert r['gcc_ran'] and len(r['flags']) == 1
        flag = r['flags'][0]
        assert {flag['claimed'], flag['substitute']} == {'C', 'G'}
        assert flag['fonts'] == 20
        assert flag['substitute_wins'] + flag['claimed_wins'] + flag['tied'] == 20


def test_word_iou_ranks_the_correct_reading_first_on_this_page(rows):
    by = {(r['dpi'], r['claim']): r['iou'] for r in rows}
    for dpi in (150, 300):
        assert by[(dpi, 'LLG')] > by[(dpi, 'LLC')], (
            f"At {dpi} DPI the misread scored at least as high as the correct reading: {by}"
        )


def test_swap_helper():
    import dev.demo_character_check as mod
    assert mod.swap_first_cg('LLG') == 'LLC'
    assert mod.swap_first_cg('Class') == 'Glass'
    assert mod.swap_first_cg('lot') is None
