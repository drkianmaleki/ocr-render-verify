"""
Unit tests for ocr_render_verify.io — the loader and the single ingest door (D-033, D-034).

File-level problems raise OcrRenderVerifySchemaError with an E-code: the file is not an
ocr-render-verify input file, so nothing runs. Unit-level problems never raise; they arrive
as Units already carrying an AMBIGUOUS verdict and an A-code.
"""

import json
import pytest

from ocr_render_verify.codes import OcrRenderVerifySchemaError
from ocr_render_verify.io import load_units, _ingest
from ocr_render_verify.types import Unit


def _write(tmp_path, obj, name='doc.json'):
    """Write obj as JSON. Use _write_raw for text that is deliberately not JSON."""
    p = tmp_path / name
    p.write_text(json.dumps(obj), encoding='utf-8')
    return p


def _write_raw(tmp_path, text, name='doc.json'):
    p = tmp_path / name
    p.write_text(text, encoding='utf-8')
    return p


GOOD_DOC = {
    'schema_version': 1,
    'units': [
        {'text': 'Certificate', 'bbox_norm': [0.121, 0.084, 0.310, 0.112]},
        {'text': 'of',          'bbox_norm': [0.318, 0.084, 0.349, 0.112]},
    ],
}


# --- the happy path -------------------------------------------------------

def test_load_units_reads_a_conforming_file(tmp_path):
    units = load_units(_write(tmp_path, GOOD_DOC))
    assert len(units) == 2
    assert all(isinstance(u, Unit) for u in units)
    assert all(u.certifiable for u in units)
    assert units[0].text == 'Certificate'
    assert units[1].bbox_norm == (0.318, 0.084, 0.349, 0.112)


def test_load_units_preserves_input_order(tmp_path):
    doc = {'schema_version': 1,
           'units': [{'text': t, 'bbox_norm': [0.1, 0.2, 0.3, 0.4]} for t in 'abcde']}
    assert [u.text for u in load_units(_write(tmp_path, doc))] == list('abcde')


def test_load_units_drops_every_non_contract_key(tmp_path):
    doc = {'schema_version': 1, 'extractor': 'tesseract', 'page_iou': 0.65,
           'units': [{'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4],
                      'conf': 0.9, 'block_num': 1, 'tight_bbox_norm': [0, 0, 1, 1]}]}
    u = load_units(_write(tmp_path, doc))[0]
    assert u.to_dict() == {'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}


# --- E-codes: the file is not an ocr-render-verify input file --------------------------

def test_invalid_json_raises_E1(tmp_path):
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        load_units(_write_raw(tmp_path, '{not json at all'))
    assert e.value.code == 'E1'


@pytest.mark.parametrize('top', [[], 'hello', 42])
def test_non_object_top_level_raises_E2(tmp_path, top):
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        load_units(_write(tmp_path, top))
    assert e.value.code == 'E2'


def test_missing_schema_version_raises_E3(tmp_path):
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        load_units(_write(tmp_path, {'units': []}))
    assert e.value.code == 'E3'


@pytest.mark.parametrize('ver', [0, 2, 99, '1', None])
def test_unknown_schema_version_raises_E4(tmp_path, ver):
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        load_units(_write(tmp_path, {'schema_version': ver, 'units': []}))
    assert e.value.code == 'E4'


def test_missing_units_raises_E5(tmp_path):
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        load_units(_write(tmp_path, {'schema_version': 1}))
    assert e.value.code == 'E5'


@pytest.mark.parametrize('units', [{}, 'x', 5])
def test_units_not_a_list_raises_E6(tmp_path, units):
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        load_units(_write(tmp_path, {'schema_version': 1, 'units': units}))
    assert e.value.code == 'E6'


def test_non_object_unit_raises_E7(tmp_path):
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        load_units(_write(tmp_path, {'schema_version': 1, 'units': ['oops']}))
    assert e.value.code == 'E7'


def test_schema_error_message_names_the_code_and_the_meaning(tmp_path):
    with pytest.raises(OcrRenderVerifySchemaError, match='E3'):
        load_units(_write(tmp_path, {'units': []}))


def test_empty_units_list_is_legal(tmp_path):
    """A page with no extracted text is a valid input, not an error."""
    assert load_units(_write(tmp_path, {'schema_version': 1, 'units': []})) == []


# --- A-codes survive loading; one bad unit does not kill the run -----------

def test_a_malformed_unit_does_not_raise(tmp_path):
    doc = {'schema_version': 1, 'units': [
        {'text': 'good', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]},
        {'text': 'bad',  'bbox_norm': None},
        {'text': 'also good', 'bbox_norm': [0.5, 0.6, 0.7, 0.8]},
    ]}
    units = load_units(_write(tmp_path, doc))
    assert len(units) == 3
    assert [u.reason for u in units] == [None, 'A3', None]


def test_every_unit_is_returned_even_when_all_abstain(tmp_path):
    """The zero-pass case: pixel coords everywhere. Nothing vanishes."""
    doc = {'schema_version': 1, 'units': [
        {'text': 'a', 'bbox_norm': [120, 400, 300, 450]},
        {'text': 'b', 'bbox_norm': [140, 400, 320, 450]},
    ]}
    units = load_units(_write(tmp_path, doc))
    assert len(units) == 2
    assert all(u.reason == 'A9' for u in units)


# --- one door: every input shape gets identical treatment ------------------

def test_ingest_accepts_a_path_string(tmp_path):
    assert len(_ingest(str(_write(tmp_path, GOOD_DOC)))) == 2


def test_ingest_accepts_a_path_object(tmp_path):
    assert len(_ingest(_write(tmp_path, GOOD_DOC))) == 2


def test_ingest_accepts_a_list_of_dicts():
    units = _ingest([{'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}])
    assert len(units) == 1 and isinstance(units[0], Unit)


def test_ingest_passes_through_a_list_of_units():
    original = [Unit('of', [0.1, 0.2, 0.3, 0.4])]
    assert _ingest(original)[0] is original[0]


def test_ingest_accepts_an_empty_list():
    assert _ingest([]) == []


def test_list_path_is_validated_exactly_like_the_file_path():
    """A guarantee that depended on the call style would not be a guarantee."""
    assert _ingest([{'text': 'of', 'bbox_norm': [120, 400, 300, 450]}])[0].reason == 'A9'


def test_list_path_drops_extra_keys_exactly_like_the_file_path():
    u = _ingest([{'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4], 'conf': 0.9}])[0]
    assert u.to_dict() == {'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}


def test_list_path_does_not_mutate_the_callers_dicts():
    raw = [{'text': 'of', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}]
    before = [dict(d) for d in raw]
    _ingest(raw)
    assert raw == before


def test_ingest_raises_E7_on_a_non_mapping_in_a_list():
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        _ingest(['not a dict'])
    assert e.value.code == 'E7'


def test_file_and_list_paths_agree(tmp_path):
    from_file = load_units(_write(tmp_path, GOOD_DOC))
    from_list = _ingest(GOOD_DOC['units'])
    assert [u.to_dict() for u in from_file] == [u.to_dict() for u in from_list]


def test_ingest_accepts_a_list_mixing_units_and_dicts():
    """A Unit in a mixed list is not the malformed member and must not be blamed."""
    units = _ingest([Unit('a', [0.1, 0.2, 0.3, 0.4]),
                     {'text': 'b', 'bbox_norm': [0.5, 0.6, 0.7, 0.8]}])
    assert [u.text for u in units] == ['a', 'b']
    assert all(u.certifiable for u in units)


def test_e7_names_the_offending_index_in_a_mixed_list():
    with pytest.raises(OcrRenderVerifySchemaError) as e:
        _ingest([{'text': 'a', 'bbox_norm': [0.1, 0.2, 0.3, 0.4]}, 'oops'])
    assert e.value.code == 'E7'
    assert 'units[1]' in str(e.value)


def test_units_read_from_file_are_utf8_not_locale_encoded(tmp_path):
    """
    Root-cause guard for L-025.

    Reading a UTF-8 file through the platform locale codepage silently corrupts every
    non-ASCII unit — on Windows 'ACME\u2122' (5 chars) becomes 'ACME\u00e2\u201e\u00a2' (7 chars) — and ocr-render-verify
    then faithfully reconstructs the wrong string. This produced a fake 'Windows
    platform baseline' of 0.6483 that stood for months.
    """
    doc = {'schema_version': 1, 'units': [
        {'text': 'ACME\u2122',  'bbox_norm': [0.1, 0.2, 0.3, 0.4]},
        {'text': '121\u00b0C',  'bbox_norm': [0.5, 0.2, 0.7, 0.4]},
        {'text': '\u2014',      'bbox_norm': [0.1, 0.6, 0.2, 0.7]},
    ]}
    p = tmp_path / 'utf8.json'
    p.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')

    units = load_units(p)
    assert [u.text for u in units] == ['ACME\u2122', '121\u00b0C', '\u2014']
    assert [len(u.text) for u in units] == [5, 5, 1]
