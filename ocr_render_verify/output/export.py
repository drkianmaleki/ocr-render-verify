"""
export.py
=========
JSON serialisation and deserialisation for ReconResult.

The JSON output contains all information needed to reconstruct
any other output without re-running the model.
"""

from __future__ import annotations
import json
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from ocr_render_verify.types import ReconResult


def to_json(result, path: Optional[str] = None) -> str:
    """
    Serialise ReconResult to JSON string.
    Saves to path if provided.
    """
    # Build a word_idx → GccWordResult lookup for O(1) access
    _gcc_map = {g.word_idx: g for g in (result.gcc_results or [])}

    data = {
        'page_iou':    result.page_iou._asdict(),
        'regions': {
            name: rr.to_dict()
            for name, rr in result.regions.items()
        },
        'words': [w.to_dict() for w in result.words],
        'units': [
            {
                **{k: v for k, v in u.items() if k not in ('_line_idx',)},
                'gcc': _gcc_map[i].to_dict() if i in _gcc_map
                       else {'ran': False, 'flags': []},
            }
            for i, u in enumerate(result.units)
        ],
    }

    json_str = json.dumps(data, indent=2, ensure_ascii=False)

    if path:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(json_str)

    return json_str
