"""
ocr-render-verify — failure and abstention code registry.

WHY THIS FILE EXISTS
--------------------
ocr-render-verify is a conservative binary certifier. It emits exactly two verdicts:

    PASS       — this extracted text is certified correct.
    AMBIGUOUS  — this extracted text is NOT certified. ocr-render-verify abstains.

The hard constraint is precision = 1.0 on the PASS class: a PASS must never be
wrong. Abstaining is always safe, so AMBIGUOUS is the fallback for everything
ocr-render-verify cannot certify, whatever the cause.

Every AMBIGUOUS verdict carries a mandatory explanation. This file is where those
explanations live, as a numbered table. A verdict of AMBIGUOUS is always
accompanied by exactly one code from this table, and the code identifies which
specific check concluded that the text could not be certified.

THE TABLE GROWS. IT NEVER RENUMBERS.
------------------------------------
As the library develops, new ways of concluding AMBIGUOUS will be discovered and
new codes must be appended for them. This is expected and is a normal part of
working on ocr-render-verify: whenever a new abstention path is added anywhere in the
library, a code is added here in the same change.

Numbers are permanent identifiers. Once a code is published it keeps its number
forever, even if it is retired, and even if the grouping ends up untidy as a
result. Never renumber, never reuse a retired number. A user reading "A9" in a
report from an old version must be able to look it up. Tidy grouping is
documentation; stable numbers are a contract.

THREE FAMILIES
--------------
E-codes — EXCEPTIONS, raised. File level.
    The file is not an ocr-render-verify input file at all. There is nothing to certify and
    no run happens. Raises OcrRenderVerifySchemaError. No output is produced.

A-codes — AMBIGUOUS, at the loader. Unit level, input defects.
    The unit is well-formed enough to exist but ocr-render-verify cannot examine it — most
    often because bbox_norm does not say where to look. ocr-render-verify never touches a
    pixel for these units.

C-codes — AMBIGUOUS, at reconstruction or certification. Unit level.
    ocr-render-verify examined the word and declined to certify it.

THE A/C SPLIT IS NOT TWO KINDS OF VERDICT.
------------------------------------------
There is exactly one AMBIGUOUS. ocr-render-verify can conclude AMBIGUOUS at many different
levels, and sometimes it does not need to run the whole analysis to reach that
conclusion — an unusable bbox is decidable at the door, without rendering
anything. Early abstention is still abstention, reached more cheaply. The
letter records *where* the conclusion was reached, not a different sort of
outcome. Both count identically against recall.

RECALL HAS ONE DENOMINATOR: EVERY UNIT SUPPLIED.
------------------------------------------------
    recall = units certified PASS / units supplied

Units that abstained at the door stay in the denominator. Do not compute a
"recall over examined units" that excludes them: such a metric improves as the
input gets worse, because every unit ocr-render-verify fails to parse would leave the
denominator. That is grading your own homework.

THE ZERO PASS CASE
------------------
If every unit abstains, the run still succeeds and reports PASS = 0, and
precision on the PASS class is trivially 1.0 — certifying nothing cannot produce
a false pass. This is the "zero pass" case. It is honest, not a bug, and recall
= 0.0 is the signal. The most common cause is pixel coordinates supplied where
normalised [0,1] coordinates were required (code A9): every unit trips it and
nothing is examined.
"""

from typing import Dict


class OcrRenderVerifySchemaError(Exception):
    """
    Raised when an input file is not an ocr-render-verify input file.

    Carries an E-code. This is a distinct exception type so that callers can
    catch schema problems specifically rather than guessing at ValueError.

    Never raised for a problem with an individual unit's content — those are
    A-codes and produce an AMBIGUOUS verdict, not an exception.
    """

    def __init__(self, code: str, detail: str = ''):
        self.code = code
        self.detail = detail
        msg = f"{code}: {E_CODES.get(code, 'unknown code')}"
        if detail:
            msg += f"\n  {detail}"
        super().__init__(msg)


# ---------------------------------------------------------------------------
# E-codes — exceptions. File level. Nothing runs.
# ---------------------------------------------------------------------------

E_CODES: Dict[str, str] = {
    'E1': 'file is not valid JSON',
    'E2': 'top level of the file is not a JSON object',
    'E3': 'schema_version key is missing',
    'E4': 'schema_version is not a recognised version',
    'E5': 'units key is missing',
    'E6': 'units is not a list',
    'E7': 'a member of units is not a JSON object',
}


# ---------------------------------------------------------------------------
# A-codes — AMBIGUOUS, concluded at the loader. No pixels examined.
# ---------------------------------------------------------------------------

A_CODES: Dict[str, str] = {
    'A1': 'text is empty',
    'A2': 'bbox_norm key is missing',
    'A3': 'bbox_norm is null',
    'A4': 'bbox_norm is not four values',
    'A5': 'bbox_norm contains a value that is not a finite number',
    'A6': 'bbox_norm has x0 >= x1 (zero or negative width)',
    'A7': 'bbox_norm has y0 >= y1 (zero or negative height)',
    'A8': 'RESERVED — never emitted. Originally "zero area", which is fully '
          'subsumed by A6 and A7: a zero-area box such as [0.5,0.5,0.5,0.5] has '
          'x0 == x1 and therefore trips A6 first. Retained as a permanent '
          'reservation rather than reused, because published numbers are never '
          'recycled.',
    'A9': 'bbox_norm has a value outside [0,1]. Most often this means pixel '
          'coordinates were supplied where normalised coordinates are required. '
          'ocr-render-verify does not normalise them itself: it cannot know which page width '
          'they were measured against, and guessing would produce plausible '
          'wrong coordinates silently. The adapter that ran the extraction knows '
          'the raster dimensions for certain and must normalise there.',
    'A10': 'text key is missing',
    'A11': 'text is not a string',
}


# ---------------------------------------------------------------------------
# C-codes — AMBIGUOUS, concluded after examination.
# ---------------------------------------------------------------------------
# Populated as certification paths are built. Reconstruction is rebuilt in
# Steps 4-6 and the Glyph Confusability Check is redesigned in Step 7; each
# abstention path added there appends its code here in the same change.

C_CODES: Dict[str, str] = {}


ALL_CODES: Dict[str, str] = {**E_CODES, **A_CODES, **C_CODES}


def describe(code: str) -> str:
    """Return the human-readable meaning of any code, or a clear marker if unknown."""
    return ALL_CODES.get(code, f'unknown code {code!r}')
