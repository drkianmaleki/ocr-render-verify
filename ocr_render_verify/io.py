"""
ocr-render-verify — input loading. The door.

ocr-render-verify's certification path consumes a JSON file and never runs an extraction
engine (decision D-034). An engine may be run as a separate step, but its output
is written to disk as JSON and read back here. The file on disk is the seam. That
keeps runs reproducible: the extraction becomes a frozen artifact that can be
inspected, diffed, and re-run against later, instead of ocr-render-verify's output silently
depending on an engine's version and platform.

THE INPUT FILE
--------------
    {
      "schema_version": 1,
      "units": [
        {"text": "Certificate", "bbox_norm": [0.121, 0.084, 0.310, 0.112]},
        {"text": "of",          "bbox_norm": [0.318, 0.084, 0.349, 0.112]}
      ]
    }

Only `text` and `bbox_norm` are read from each unit. Every other key is dropped
at the door, silently and by design, so that a caller cannot disturb ocr-render-verify by
including extra fields. That rule also makes stale or foreign keys inert — for
example the committed extraction artifact in dev/results/ still carries a
`tight_bbox_norm` key from a rename that happened long ago, and it simply never
gets picked up.

`bbox_norm` is normalised to [0,1], not pixels. The rasterisation DPI is chosen
by the user (default 300), so pixel coordinates would bind a file to one raster
and be wrong at any other DPI. Normalised coordinates survive every DPI.

`schema_version` is a single integer meaning "this file follows input format
number N". The format will change, and at that point users will hold files on
disk that ocr-render-verify did not write. With a version, ocr-render-verify knows what it is reading and
can say precisely what is wrong. Without one it would have to sniff key names and
guess, and guessing produces a wrong answer with no error raised.

ONE DOOR
--------
`reconstruct()` accepts either a path or an already-built list. Both go through
`_ingest`, so both are validated, dropped, and copied identically. This is not a
convenience detail: a guarantee that depends on which call style a user picked is
not a guarantee. There is exactly one entrance.

TWO LEVELS OF FAILURE
---------------------
File-level problems raise OcrRenderVerifySchemaError with an E-code: the file is not an
ocr-render-verify input file, so nothing runs and no output is produced.

Unit-level problems do NOT raise. They produce an AMBIGUOUS verdict with an
A-code, because a unit ocr-render-verify cannot certify is exactly what the AMBIGUOUS class
is for. One malformed unit therefore costs a report line, not a whole run.

See ocr_render_verify/codes.py for the full table.
"""

import json
from pathlib import Path
from typing import Any, Iterable, List, Union

from .codes import OcrRenderVerifySchemaError
from .types import Unit

# Input format versions this build can read.
SUPPORTED_SCHEMA_VERSIONS = (1,)


def load_units(path: Union[str, Path]) -> List[Unit]:
    """
    Read an ocr-render-verify input JSON file and return validated Units.

    Public API. Usable on its own — dev tooling and tests want the loader without
    running a reconstruction, and `reconstruct(units='doc.json')` is exactly this
    function called for you.

    Raises OcrRenderVerifySchemaError (E-codes) if the file is not an ocr-render-verify input file.
    Never raises for a problem inside an individual unit: those units come back
    already carrying an AMBIGUOUS verdict and an A-code.
    """
    p = Path(path)
    try:
        with open(p, 'r', encoding='utf-8') as f:
            raw = json.load(f)
    except json.JSONDecodeError as e:
        raise OcrRenderVerifySchemaError('E1', f'{p}: {e}') from e

    return _units_from_document(raw, source=str(p))


def _units_from_document(raw: Any, source: str = '<input>') -> List[Unit]:
    """Validate the file-level envelope and build Units from its `units` array."""
    if not isinstance(raw, dict):
        raise OcrRenderVerifySchemaError(
            'E2', f'{source}: top level is {type(raw).__name__}, expected an object')
    if 'schema_version' not in raw:
        raise OcrRenderVerifySchemaError(
            'E3', f'{source}: expected a schema_version key, e.g. "schema_version": 1')
    if raw['schema_version'] not in SUPPORTED_SCHEMA_VERSIONS:
        raise OcrRenderVerifySchemaError(
            'E4', f'{source}: schema_version is {raw["schema_version"]!r}; '
                  f'this build reads {list(SUPPORTED_SCHEMA_VERSIONS)}')
    if 'units' not in raw:
        raise OcrRenderVerifySchemaError('E5', f'{source}: expected a units key')
    if not isinstance(raw['units'], list):
        raise OcrRenderVerifySchemaError(
            'E6', f'{source}: units is {type(raw["units"]).__name__}, expected a list')

    return _units_from_list(raw['units'], source=source)


def _units_from_list(items: Iterable[Any], source: str = '<input>') -> List[Unit]:
    """Build Units from an iterable of caller-supplied mappings."""
    out = []
    for i, item in enumerate(items):
        if isinstance(item, Unit):
            # Already valid by construction. Accepted per-item rather than only for a
            # wholly-Unit list, so that a mixed list is handled correctly instead of
            # reporting E7 against the Unit — which is not the malformed member.
            out.append(item)
        elif isinstance(item, dict):
            out.append(Unit.from_raw(item))
        else:
            raise OcrRenderVerifySchemaError(
                'E7', f'{source}: units[{i}] is {type(item).__name__}, expected an object')
    return out


def _ingest(units: Union[str, Path, Iterable[Any]]) -> List[Unit]:
    """
    The one door. Normalise any accepted input shape into validated Units.

    Accepts, mirroring how `source_img` already accepts a path or an image object:

        str | Path      -> read the file, validate the envelope, build Units
        list of dict    -> validate, drop non-contract keys, copy into Units
        list of Unit    -> pass through; already valid by construction

    A caller who hands over a hand-built list gets the same validation, the same
    key dropping, and the same copy as a caller who reads from a file. The rules
    hold unconditionally rather than only when someone happens to use the loader.
    """
    if isinstance(units, (str, Path)):
        return load_units(units)
    return _units_from_list(list(units))
