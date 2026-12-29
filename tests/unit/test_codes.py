"""
Guards for the E/A/C code registry (ocr_render_verify/codes.py, decision D-043).

WHY THESE EXIST
---------------
The registry's entire value is one promise: every code appearing in a report is
lookupable, forever. Decision D-043 mandates that the table GROWS as work
continues — every new abstention path anywhere in the library appends a code in
the same change — and that numbers are NEVER renumbered or reused.

Growth is exactly what threatens the promise. Each addition is an opportunity to
introduce a duplicate (ALL_CODES merges three dicts, so a collision is swallowed
silently and one meaning is lost) or to emit a code from library source that
nobody added to the table (a report then prints "unknown code").

These tests get more valuable every time the table grows, not less.
"""

import pathlib
import re

import pytest

from ocr_render_verify.codes import (A_CODES, ALL_CODES, OcrRenderVerifySchemaError, C_CODES,
                         E_CODES, describe)

_FAMILIES = {'E': E_CODES, 'A': A_CODES, 'C': C_CODES}

# Codes that exist in the table but must never be emitted. D-043 forbids reusing
# a published number, so a code retired after publication stays here forever.
_RESERVED = {'A8'}


def _emitted_in_source():
    """Every code literal the library can actually produce, scraped from ocr_render_verify/."""
    pat = re.compile(r"""return\s+'([EAC]\d+)'"""
                     r"""|abstain\(\s*'([EAC]\d+)'"""
                     r"""|OcrRenderVerifySchemaError\(\s*'([EAC]\d+)'""")
    found = set()
    for f in pathlib.Path(__file__).parents[2].joinpath('ocr_render_verify').rglob('*.py'):
        if f.name == 'codes.py':
            continue
        for m in pat.finditer(f.read_text(encoding='utf-8')):
            found.add(next(g for g in m.groups() if g))
    return found


# --- the promise: no code is ever silently lost -----------------------------

def test_no_code_is_duplicated_across_families():
    """
    ALL_CODES is {**E, **A, **C}. A collision would silently drop one meaning and
    nothing else would notice. D-043 forbids reusing a published number.
    """
    total = len(E_CODES) + len(A_CODES) + len(C_CODES)
    assert len(ALL_CODES) == total, (
        f'{total - len(ALL_CODES)} code(s) collide across families and were '
        f'swallowed by the merge')


def test_no_code_is_duplicated_within_a_family():
    for letter, table in _FAMILIES.items():
        assert len(table) == len(set(table)), f'{letter}_CODES has a duplicate key'


def test_every_code_carries_a_non_empty_meaning():
    for code, meaning in ALL_CODES.items():
        assert isinstance(meaning, str) and meaning.strip(), f'{code} has no meaning'


def test_codes_use_the_expected_shape():
    for code in ALL_CODES:
        assert re.fullmatch(r'[EAC]\d+', code), f'{code!r} is not letter-plus-digits'


def test_every_code_sits_in_the_family_its_letter_names():
    for letter, table in _FAMILIES.items():
        for code in table:
            assert code.startswith(letter), f'{code} is in {letter}_CODES'


# --- the promise: source and table cannot drift apart -----------------------

def test_every_code_emitted_by_the_library_exists_in_the_table():
    """
    A code emitted from source but absent from the registry would print
    "unknown code" in a user's report. This is the guard that makes D-043's
    "append a code in the same change" rule enforceable rather than aspirational.
    """
    missing = _emitted_in_source() - set(ALL_CODES)
    assert not missing, (
        f'emitted by ocr_render_verify/ but not in the registry: {sorted(missing)} — '
        f'add them to ocr_render_verify/codes.py in the same change that emits them')


def test_reserved_codes_are_never_emitted():
    """
    A8 originally meant "zero area", which A6 fully subsumes: [0.5,0.5,0.5,0.5]
    has x0 == x1 and trips A6 first. It is kept as a permanent reservation rather
    than recycled, because published numbers are never reused.
    """
    wrongly_emitted = _RESERVED & _emitted_in_source()
    assert not wrongly_emitted, f'reserved code(s) emitted: {sorted(wrongly_emitted)}'


def test_reserved_codes_still_appear_in_the_table():
    """Retired does not mean deleted — an old report citing A8 must stay lookupable."""
    for code in _RESERVED:
        assert code in ALL_CODES


def test_the_source_scanner_actually_finds_codes():
    """Guard the guard: if the scanner silently matched nothing, the drift test passes vacuously."""
    found = _emitted_in_source()
    assert len(found) > 10, f'scanner found only {found} — its regex has probably rotted'


# --- describe() -------------------------------------------------------------

def test_describe_resolves_every_registered_code():
    for code in ALL_CODES:
        assert describe(code) == ALL_CODES[code]


def test_describe_marks_an_unknown_code_clearly():
    out = describe('Z99')
    assert 'unknown' in out.lower() and 'Z99' in out


# --- OcrRenderVerifySchemaError -------------------------------------------------------

def test_schema_error_exposes_its_code():
    e = OcrRenderVerifySchemaError('E3')
    assert e.code == 'E3'


def test_schema_error_message_carries_the_code_and_its_meaning():
    msg = str(OcrRenderVerifySchemaError('E3'))
    assert 'E3' in msg and E_CODES['E3'] in msg


def test_schema_error_includes_the_detail_when_given():
    assert 'doc.json' in str(OcrRenderVerifySchemaError('E1', 'doc.json: line 4'))


def test_schema_error_is_an_exception():
    with pytest.raises(OcrRenderVerifySchemaError):
        raise OcrRenderVerifySchemaError('E1')


def test_schema_error_is_catchable_specifically_not_just_as_valueerror():
    """Callers must be able to distinguish a schema problem from any other error."""
    assert not issubclass(OcrRenderVerifySchemaError, ValueError)


# --- the families mean what D-043 says they mean -----------------------------

def test_e_codes_are_file_level_and_a_codes_are_unit_level():
    assert E_CODES and A_CODES
    assert set(E_CODES).isdisjoint(A_CODES)


def test_c_codes_are_merged_even_while_empty():
    """C-codes fill in as reconstruction (Steps 4-6) and GCC (Step 7) are built."""
    for code in C_CODES:
        assert code in ALL_CODES
