"""
Integration tests for the Step 1 door, exercised through reconstruct().

These cover the four guarantees that were previously verified only by hand and
pasted into a chat: the path form, read-only input, the partition of units that
abstained at the door, and all_units as the recall denominator.

Synthetic images only — no Tesseract, no source-2.png, so these run everywhere.
The point of that is deliberate: at v0.16.6 a removal broke 8 tests while the
suite reported green, because the only tests covering it skipped for a missing
file. Tests that skip are tests that do not exist.
"""

import json

import numpy as np
import pytest

from ocr_render_verify import reconstruct
from ocr_render_verify.codes import OcrRenderVerifySchemaError
from ocr_render_verify.types import Unit

RECON_KW = dict(verbose=False, line_method='none', word_methods=['GPA'])


@pytest.fixture
def page():
    """A white page with one black blob roughly where the fixture units point."""
    img = np.full((200, 400, 3), 255, np.uint8)
    img[80:120, 40:200] = 0
    return img


@pytest.fixture
def good_units():
    return [{'text': 'Hi', 'bbox_norm': [0.1, 0.4, 0.5, 0.6]}]


def _write(tmp_path, units, version=1):
    p = tmp_path / 'doc.json'
    p.write_text(json.dumps({'schema_version': version, 'units': units}), encoding='utf-8')
    return p


# --- one door: every accepted input shape reaches the same result ----------

def test_reconstruct_accepts_a_json_path(page, good_units, tmp_path):
    r = reconstruct(str(_write(tmp_path, good_units)), page, **RECON_KW)
    assert len(r.all_units) == 1


def test_path_form_and_list_form_agree(page, good_units, tmp_path):
    from_path = reconstruct(str(_write(tmp_path, good_units)), page, **RECON_KW)
    from_list = reconstruct(good_units, page, **RECON_KW)
    assert from_path.page_iou.iou == from_list.page_iou.iou


def test_unit_objects_are_accepted_directly(page):
    r = reconstruct([Unit('Hi', [0.1, 0.4, 0.5, 0.6])], page, **RECON_KW)
    assert len(r.all_units) == 1


def test_a_file_level_defect_raises_through_reconstruct(page, tmp_path):
    p = tmp_path / 'bad.json'
    p.write_text(json.dumps({'units': []}), encoding='utf-8')     # no schema_version
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        reconstruct(str(p), page, **RECON_KW)
    assert e.value.code == 'E3'


# --- read-only input (D-035) ----------------------------------------------

def test_reconstruct_does_not_mutate_the_callers_dicts(page):
    """
    The bug this closes: reconstruct() used to write tbox, orientation_deg,
    _line_idx and _method onto the caller's own dicts, so a two-key dict came
    back holding seven.
    """
    caller = [{'text': 'Hi', 'bbox_norm': [0.1, 0.4, 0.5, 0.6]}]
    before = json.dumps(caller, sort_keys=True)
    reconstruct(caller, page, **RECON_KW)
    assert json.dumps(caller, sort_keys=True) == before


def test_reconstruct_does_not_add_keys_to_the_callers_dicts(page):
    caller = [{'text': 'Hi', 'bbox_norm': [0.1, 0.4, 0.5, 0.6], 'conf': 0.9}]
    reconstruct(caller, page, **RECON_KW)
    assert set(caller[0]) == {'text', 'bbox_norm', 'conf'}


def test_reconstruct_does_not_mutate_the_callers_list(page, good_units):
    reconstruct(good_units, page, **RECON_KW)
    assert len(good_units) == 1


def test_the_same_input_can_be_reconstructed_twice_with_the_same_result(page, good_units):
    """Idempotence: run two must not inherit anything from run one."""
    a = reconstruct(good_units, page, **RECON_KW)
    b = reconstruct(good_units, page, **RECON_KW)
    assert a.page_iou.iou == b.page_iou.iou


# --- the partition: A-coded units are held aside, never examined ------------

def test_units_that_abstain_at_the_door_are_not_examined(page):
    units = [{'text': 'Hi', 'bbox_norm': [0.1, 0.4, 0.5, 0.6]},
             {'text': 'X',  'bbox_norm': [120, 400, 300, 450]},   # A9: pixel coords
             {'text': '',   'bbox_norm': [0.6, 0.4, 0.9, 0.6]}]   # A1: empty claim
    r = reconstruct(units, page, **RECON_KW)
    assert len(r.words) == 1
    assert [u.reason for u in r.all_units] == [None, 'A9', 'A1']


def test_all_units_holds_every_supplied_unit_in_input_order(page):
    units = [{'text': 'a',  'bbox_norm': [0.1, 0.4, 0.2, 0.6]},
             {'text': 'b',  'bbox_norm': None},                   # A3
             {'text': 'c',  'bbox_norm': [0.3, 0.4, 0.4, 0.6]}]
    r = reconstruct(units, page, **RECON_KW)
    assert [u.text for u in r.all_units] == ['a', 'b', 'c']


def test_all_units_is_the_recall_denominator(page):
    """
    Recall is units certified divided by units SUPPLIED. Units that abstained at
    the door stay in the denominator — a metric that excluded them would improve
    as the input got worse.
    """
    units = [{'text': 'Hi', 'bbox_norm': [0.1, 0.4, 0.5, 0.6]},
             {'text': 'X',  'bbox_norm': [120, 400, 300, 450]}]
    r = reconstruct(units, page, **RECON_KW)
    assert len(r.all_units) == 2
    assert len(r.words) == 1


def test_a_malformed_unit_does_not_stop_the_run(page):
    units = [{'text': 'Hi', 'bbox_norm': [0.1, 0.4, 0.5, 0.6]},
             {'text': 'X',  'bbox_norm': 'nonsense'}]             # A4
    r = reconstruct(units, page, **RECON_KW)
    assert r.all_units[1].reason == 'A4'
    assert len(r.words) == 1


# --- the zero pass case ----------------------------------------------------

def test_zero_pass_case_completes_without_error(page):
    """
    Every unit abstains — the commonest cause being pixel coordinates supplied
    where normalised were required. The run succeeds and reports nothing
    certified. That is honest, not a bug.
    """
    units = [{'text': 'a', 'bbox_norm': [120, 400, 300, 450]},
             {'text': 'b', 'bbox_norm': [140, 400, 320, 450]}]
    r = reconstruct(units, page, **RECON_KW)
    assert len(r.all_units) == 2
    assert all(u.reason == 'A9' for u in r.all_units)
    assert len(r.words) == 0


def test_an_empty_units_list_is_not_an_error(page, tmp_path):
    r = reconstruct(str(_write(tmp_path, [])), page, **RECON_KW)
    assert r.all_units == []


# --- the drop rule reaches the pipeline ------------------------------------

def test_extra_keys_never_reach_the_pipeline(page):
    """conf, region, block_num and stale keys are inert — the loader is the removal."""
    units = [{'text': 'Hi', 'bbox_norm': [0.1, 0.4, 0.5, 0.6],
              'conf': 0.9, 'region': '', 'block_num': 3,
              'tight_bbox_norm': [0.0, 0.0, 0.9, 0.9],   # stale pre-Stage-0 key
              '_method': 'NONSENSE'}]
    r = reconstruct(units, page, **RECON_KW)
    assert r.words[0].method_name != 'NONSENSE'


def test_a_stale_tight_bbox_norm_key_cannot_influence_the_result(page):
    """
    dev/results/source-2_tesseract_word.json still carries this key from a rename
    that predates Stage 0. Under the drop rule it must be inert.
    """
    clean = [{'text': 'Hi', 'bbox_norm': [0.1, 0.4, 0.5, 0.6]}]
    stale = [{'text': 'Hi', 'bbox_norm': [0.1, 0.4, 0.5, 0.6],
              'tight_bbox_norm': [0.9, 0.9, 0.99, 0.99]}]
    assert (reconstruct(clean, page, **RECON_KW).page_iou.iou ==
            reconstruct(stale, page, **RECON_KW).page_iou.iou)
