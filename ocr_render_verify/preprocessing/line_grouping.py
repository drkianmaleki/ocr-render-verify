"""
line_grouping.py
================
Groups TextUnits into lines using tbox y-centres.

Adaptive threshold: half the median word height in normalised coordinates.
This automatically tightens for small text (tables) and relaxes for large
text (titles, headings) without manual tuning.

Height compatibility: words on the same text line share the same font size
and therefore have similar pixel heights. A word whose height differs by more
than max_height_ratio from the current line's median height is placed on a
new line even if its y-centre is close. This prevents logo or large-element
words (e.g. a company logo at 68 px) from being grouped with body-text words
(e.g. a street-address line at 19 px) purely because their y-centres coincide.

Requires tbox to be present on each unit (added by tight_bbox.py).
Falls back to bbox_norm if tbox is not available.
"""

from __future__ import annotations

from typing import List
import numpy as np

from ocr_render_verify.types import TextUnit
from ocr_render_verify.config import CFG


def group_lines(units: List[TextUnit],
                threshold_scale: float = None,
                max_height_ratio: float = None) -> List[List[TextUnit]]:
    """
    Group TextUnits into lines by y-centre proximity and height compatibility.

    Parameters
    ----------
    units             : TextUnits with tbox (or bbox_norm fallback)
    threshold_scale   : fraction of median word height used as y grouping
                        threshold. Defaults to CFG.line_grouping.threshold_scale.
    max_height_ratio  : maximum allowed ratio between a candidate word's height
                        and the current line's median height.
                        Defaults to CFG.line_grouping.max_height_ratio.

    Returns
    -------
    List of lines, each line a list of TextUnits sorted left to right.
    Lines are sorted top to bottom.
    """
    if threshold_scale is None:
        threshold_scale = CFG.line_grouping.threshold_scale
    if max_height_ratio is None:
        max_height_ratio = CFG.line_grouping.max_height_ratio
    if not units:
        return []

    def bbox(u):
        return u.get('tbox', u['bbox_norm'])

    def y_centre(u):
        b = bbox(u)
        return (b[1] + b[3]) / 2

    def word_height(u):
        b = bbox(u)
        return b[3] - b[1]

    # Adaptive y-threshold: half the median word height across all units
    heights   = [word_height(u) for u in units]
    median_h  = float(np.median(heights))
    threshold = median_h * threshold_scale

    # Sort by y-centre, then word height (shorter words first — tall outliers
    # processed last so they don't break chains of same-size words), then x
    sorted_units = sorted(units, key=lambda u: (y_centre(u), word_height(u), bbox(u)[0]))

    lines: List[List[TextUnit]] = []
    current: List[TextUnit]     = [sorted_units[0]]

    for u in sorted_units[1:]:
        # Gate 1: y-centre must be close to the last word in the current line
        y_ok = abs(y_centre(u) - y_centre(current[-1])) <= threshold

        # Gate 2: word height must be compatible with the current line's median
        if y_ok:
            line_median_h = float(np.median([word_height(w) for w in current]))
            h_u           = word_height(u)
            if line_median_h > 0 and h_u > 0:
                ratio = max(h_u, line_median_h) / min(h_u, line_median_h)
                h_ok  = ratio <= max_height_ratio
            else:
                h_ok = True
        else:
            h_ok = True  # irrelevant when y gate already failed

        if y_ok and h_ok:
            current.append(u)
        else:
            lines.append(sorted(current, key=lambda u: bbox(u)[0]))
            current = [u]

    lines.append(sorted(current, key=lambda u: bbox(u)[0]))

    return lines
