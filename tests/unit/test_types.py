"""
Unit tests for ocr_render_verify.types.Unit — the Step 1 input contract (D-033).

Covers the three rules the constructor enforces at once: validate, drop, copy.
Unit-level problems must never raise; they set an AMBIGUOUS verdict carrying an
A-code from ocr_render_verify/codes.py.
"""

import pytest

from ocr_render_verify.types import Unit

GOOD_BBOX = [0.1, 0.2, 0.3, 0.4]


# --- the happy path -------------------------------------------------------

def test_valid_unit_is_certifiable():
    u = Unit('of', GOOD_BBOX)
    assert u.verdict is None and u.reason is None
    assert u.certifiable is True


def test_valid_unit_exposes_text_and_bbox():
    u = Unit('of', GOOD_BBOX)
    assert u.text == 'of'
    assert u.bbox_norm == (0.1, 0.2, 0.3, 0.4)


def test_text_may_contain_spaces():
    """ocr-render-verify is granularity-blind (D-029): a unit may be a word, a phrase or a line."""
    u = Unit('Certificate of Quality', GOOD_BBOX)
    assert u.certifiable and u.text == 'Certificate of Quality'


def test_integer_bbox_values_are_accepted_and_floated():
    u = Unit('of', [0, 0, 1, 1])
    assert u.certifiable
    assert u.bbox_norm == (0.0, 0.0, 1.0, 1.0)


# --- frozen input ---------------------------------------------------------

def test_text_is_read_only():
    with pytest.raises(AttributeError):
        Unit('of', GOOD_BBOX).text = 'changed'


def test_bbox_norm_is_read_only():
    with pytest.raises(AttributeError):
        Unit('of', GOOD_BBOX).bbox_norm = [0.0, 0.0, 1.0, 1.0]


def test_bbox_norm_is_a_tuple_so_it_cannot_be_mutated_in_place():
    u = Unit('of', GOOD_BBOX)
    with pytest.raises(TypeError):
        u.bbox_norm[0] = 0.9


def test_ocr_render_verify_working_state_starts_as_none():
    """None means 'not computed yet' — a half-filled Unit traces how far the pipeline got."""
    u = Unit('of', GOOD_BBOX)
    assert (u.tbox, u.orientation_deg, u.method, u.sd) == (None, None, None, None)
    assert u.dark_background is None


def test_ocr_render_verify_working_state_is_writable():
    u = Unit('of', GOOD_BBOX)
    u.tbox, u.method = [0.11, 0.21, 0.29, 0.39], 'GPA'
    u.dark_background = True
    assert u.tbox == [0.11, 0.21, 0.29, 0.39] and u.method == 'GPA'
    assert u.dark_background is True


# --- the drop rule --------------------------------------------------------

def test_from_raw_drops_every_non_contract_key():
    """conf, region, block_num and any stale key are ignored, silently and by design."""
    u = Unit.from_raw({
        'text': 'of', 'bbox_norm': GOOD_BBOX,
        'conf': 0.88, 'region': '', 'block_num': 1,
        'tight_bbox_norm': [0.0, 0.0, 0.1, 0.1],   # stale pre-Stage-0 key name
        '_method': 'GPA', 'gcc': {'ran': False},
        'something_nobody_has_invented_yet': 42,
    })
    assert u.certifiable
    assert u.to_dict() == {'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}


def test_from_raw_does_not_mutate_the_callers_dict():
    """Input is read-only (D-035): a caller's two-key dict stays a two-key dict."""
    raw = {'text': 'of', 'bbox_norm': GOOD_BBOX}
    before = dict(raw)
    Unit.from_raw(raw)
    assert raw == before


def test_bbox_is_copied_not_aliased():
    caller_bbox = [0.1, 0.2, 0.3, 0.4]
    u = Unit('of', caller_bbox)
    caller_bbox[0] = 0.99
    assert u.bbox_norm[0] == 0.1


# --- A-codes: bbox_norm is the question -----------------------------------

def test_missing_bbox_gives_A2():
    assert Unit.from_raw({'text': 'of'}).reason == 'A2'


def test_null_bbox_gives_A3():
    assert Unit.from_raw({'text': 'of', 'bbox_norm': None}).reason == 'A3'


@pytest.mark.parametrize('bad', [[], [0.1], [0.1, 0.2], [0.1, 0.2, 0.3], [0.1, 0.2, 0.3, 0.4, 0.5]])
def test_wrong_length_bbox_gives_A4(bad):
    assert Unit('of', bad).reason == 'A4'


def test_string_bbox_gives_A4():
    assert Unit('of', 'oops').reason == 'A4'


@pytest.mark.parametrize('bad', [
    [0.1, 'a', 0.3, 0.4],
    [0.1, None, 0.3, 0.4],
    [0.1, float('nan'), 0.3, 0.4],
    [0.1, float('inf'), 0.3, 0.4],
])
def test_non_finite_bbox_value_gives_A5(bad):
    assert Unit('of', bad).reason == 'A5'


def test_x0_equal_x1_gives_A6():
    assert Unit('of', [0.5, 0.2, 0.5, 0.4]).reason == 'A6'


def test_x0_greater_than_x1_gives_A6():
    assert Unit('of', [0.9, 0.2, 0.3, 0.4]).reason == 'A6'


def test_y0_greater_than_y1_gives_A7():
    assert Unit('of', [0.1, 0.9, 0.3, 0.4]).reason == 'A7'


def test_zero_area_box_gives_A6_not_A8():
    """A8 is permanently reserved and never emitted: zero area trips A6 first."""
    assert Unit('of', [0.5, 0.5, 0.5, 0.5]).reason == 'A6'


def test_pixel_coordinates_give_A9():
    """The zero-pass case: pixel coords supplied where normalised were required."""
    assert Unit('of', [120, 400, 300, 450]).reason == 'A9'


def test_slightly_negative_coordinate_gives_A9():
    assert Unit('of', [-0.0001, 0.2, 0.3, 0.4]).reason == 'A9'


# --- A-codes: text is the claim -------------------------------------------

def test_empty_text_gives_A1():
    assert Unit('', GOOD_BBOX).reason == 'A1'


def test_whitespace_only_text_gives_A1():
    assert Unit('   ', GOOD_BBOX).reason == 'A1'


def test_missing_text_gives_A10():
    assert Unit.from_raw({'bbox_norm': GOOD_BBOX}).reason == 'A10'


def test_non_string_text_gives_A11():
    assert Unit.from_raw({'text': 12345678, 'bbox_norm': GOOD_BBOX}).reason == 'A11'


def test_a_valid_box_survives_a_text_code():
    """A text code means the claim is absent, not the location — keep the box."""
    u = Unit('', GOOD_BBOX)
    assert u.reason == 'A1'
    assert u.bbox_norm == (0.1, 0.2, 0.3, 0.4)


def test_bbox_is_checked_before_text():
    """Without a location the unit cannot be examined at all; report that first."""
    assert Unit.from_raw({'text': '', 'bbox_norm': None}).reason == 'A3'


# --- first gate wins ------------------------------------------------------

def test_abstain_does_not_overwrite_an_existing_verdict():
    u = Unit('of', [0.1, 0.2])          # A4 at construction
    u.abstain('C1')
    assert u.reason == 'A4'


def test_abstain_sets_a_verdict_on_a_clean_unit():
    u = Unit('of', GOOD_BBOX)
    u.abstain('C1')
    assert (u.verdict, u.reason) == ('AMBIGUOUS', 'C1')
    assert u.certifiable is False


# --- unit-level problems never raise --------------------------------------

@pytest.mark.parametrize('text,bbox', [
    ('of', None), ('of', []), ('of', 'x'), ('of', [1, 2]),
    ('', GOOD_BBOX), (None, GOOD_BBOX), (123, GOOD_BBOX),
    ('of', [0.9, 0.2, 0.3, 0.4]),
])
def test_no_unit_level_problem_ever_raises(text, bbox):
    """One malformed unit costs a report line, not a whole run."""
    u = Unit(text, bbox)
    assert u.verdict == 'AMBIGUOUS' and u.reason is not None
