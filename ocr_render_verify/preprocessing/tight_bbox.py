"""
tight_bbox.py
=============
Re-measures each TextUnit's bounding box by finding the tight ink boundary
directly from the source image pixels.

Tesseract bboxes are often loose — they include whitespace above/below glyphs
and can bleed into adjacent rows in compact tables. This module adds a
`tbox` field to each TextUnit without modifying the original
`bbox_norm` from the extractor.

Algorithm (per word)
--------------------
1. Use Tesseract's bbox_norm as the search region — a rough location hint.
2. Expand the search region slightly (padding) to avoid clipping real ink.
3. Crop that region from source.png.
4. Binarise the crop (with background detection + border line stripping).
5. Find the tight bounding box of the ink pixels.
6. Convert back to page-normalised coordinates.
7. Store as tbox = [x0, y0, x1, y1] in the TextUnit.

If no ink is found in the search region (empty crop or all stripped),
tbox is set equal to bbox_norm as a fallback.

Overlap resolution
------------------
resolve_bbox_overlaps() is called after add_tight_bboxes().
It handles the case where one tight bbox is fully contained inside another:
  - The containing box is truncated on the side closer to the contained
    box's centre, then its tight bbox is recalculated from pixels.
  - Partial overlaps (neither fully inside the other) are flagged as
    bbox_overlap_partial and left unresolved.
  - Iterates until no more containment cases remain.

TODO: Duplicate text detection not yet implemented. Currently assumes
overlapping words are not duplicates. The hard sub-case is when the same
glyph is detected twice, or when one word's text is a substring of the
other (e.g. "1" inside "121°C"). Text comparison alone is insufficient.
"""

from __future__ import annotations

from typing import List
import numpy as np
from PIL import Image

from ocr_render_verify.types import TextUnit
from ocr_render_verify._imaging import binarise
from ocr_render_verify.config import CFG

# Padding added to Tesseract bbox before cropping (in pixels)
_PAD_PX: int = CFG.tight_bbox.pad_px


# ---------------------------------------------------------------------------
# Two-phase background detection
# ---------------------------------------------------------------------------

def detect_background(crop_gray: np.ndarray,
                      sx0: int, sy0: int,
                      source_gray: np.ndarray,
                      page_w: int, page_h: int) -> bool:
    """
    Determine whether a word crop has a dark background.

    Algorithm
    ---------
    Sample every pixel in the 1-pixel border immediately outside the crop
    region (top row, bottom row, left column, right column) in source_gray.
    Average their gray values.

        mean < 128  →  dark background  (light ink)  → returns True
        mean ≥ 128  →  light background (dark ink)   → returns False

    This is reliable because the pixels just outside the crop are, by
    construction, background pixels.  Unlike the previous two-phase approach,
    no binarisation or tight-box computation is needed — the background colour
    is read directly from source pixels around the crop.

    Returns True if dark background (light ink on dark background).
    """
    sh, sw = crop_gray.shape
    sx1 = sx0 + sw
    sy1 = sy0 + sh

    samples = []
    if sy0 > 0:
        samples.append(source_gray[sy0 - 1, max(0, sx0):min(page_w, sx1)])
    if sy1 < page_h:
        samples.append(source_gray[sy1, max(0, sx0):min(page_w, sx1)])
    if sx0 > 0:
        samples.append(source_gray[max(0, sy0):min(page_h, sy1), sx0 - 1])
    if sx1 < page_w:
        samples.append(source_gray[max(0, sy0):min(page_h, sy1), sx1])

    if not samples:
        return False   # edge of page with no border — default light background

    mean_gray = float(np.concatenate([s.ravel() for s in samples]).mean())
    return mean_gray < 128


def add_tight_bboxes(units: List[TextUnit],
                     source_arr: np.ndarray,
                     page_w: int,
                     page_h: int) -> List[TextUnit]:
    """
    Add `tbox` to each TextUnit in-place.

    Parameters
    ----------
    units      : list of TextUnits (from TesseractExtractor or PyMuPDFExtractor)
    source_arr : numpy array (H, W, 3) of source.png
    page_w/h   : page dimensions in pixels

    Returns
    -------
    The same list with tbox added to each unit.
    Units where no ink is found fall back to bbox_norm.

    Overlap resolution is handled separately by resolve_bbox_overlaps(),
    which must be called after this function.
    """
    source_gray = np.mean(source_arr, axis=2).astype(np.uint8)

    for unit in units:
        unit['tbox'] = _measure_tight_bbox(
            unit, source_arr, source_gray, page_w, page_h)

    return units


def _measure_tight_bbox(unit: TextUnit,
                        source_arr: np.ndarray,
                        source_gray: np.ndarray,
                        page_w: int,
                        page_h: int) -> List[float]:
    """
    Measure the tight ink bbox for one TextUnit.
    Uses two-phase background detection (detect_background).
    Returns normalised [x0, y0, x1, y1].
    """
    b = unit['bbox_norm']
    sx0 = max(0,      round(b[0] * page_w) - _PAD_PX)
    sy0 = max(0,      round(b[1] * page_h) - _PAD_PX)
    sx1 = min(page_w, round(b[2] * page_w) + _PAD_PX)
    sy1 = min(page_h, round(b[3] * page_h) + _PAD_PX)

    if sx1 <= sx0 or sy1 <= sy0:
        return list(b)

    crop      = source_arr[sy0:sy1, sx0:sx1]
    crop_gray = source_gray[sy0:sy1, sx0:sx1]

    dark_bg  = detect_background(crop_gray, sx0, sy0, source_gray, page_w, page_h)
    bin_mask = binarise(crop_gray, dark_background=dark_bg)

    if not bin_mask.any():
        return list(b)

    dark_rows = np.where(bin_mask.any(axis=1))[0]
    dark_cols = np.where(bin_mask.any(axis=0))[0]

    return [
        round((sx0 + int(dark_cols[0]))      / page_w, 6),
        round((sy0 + int(dark_rows[0]))      / page_h, 6),
        round((sx0 + int(dark_cols[-1]) + 1) / page_w, 6),
        round((sy0 + int(dark_rows[-1]) + 1) / page_h, 6),
    ]



def _recalculate_tight_bbox(unit: TextUnit,
                            source_arr: np.ndarray,
                            page_w: int,
                            page_h: int,
                            new_x0_px: int = None,
                            new_x1_px: int = None) -> List[float]:
    """
    Recalculate tight bbox after x-axis truncation.
    Uses two-phase background detection.
    """
    tb = unit.get('tbox', unit['bbox_norm'])
    x0 = round(tb[0] * page_w);  y0 = round(tb[1] * page_h)
    x1 = round(tb[2] * page_w);  y1 = round(tb[3] * page_h)

    if new_x0_px is not None: x0 = max(x0, new_x0_px)
    if new_x1_px is not None: x1 = min(x1, new_x1_px)

    x0 = max(0, x0);  x1 = min(page_w, x1)
    y0 = max(0, y0);  y1 = min(page_h, y1)

    if x1 <= x0 or y1 <= y0:
        return list(tb)

    source_gray = np.mean(source_arr, axis=2).astype(np.uint8)
    crop_gray   = source_gray[y0:y1, x0:x1]

    dark_bg  = detect_background(crop_gray, x0, y0, source_gray, page_w, page_h)
    bin_mask = binarise(crop_gray, dark_background=dark_bg)

    if not bin_mask.any():
        return list(tb)

    dark_cols = np.where(bin_mask.any(axis=0))[0]
    dark_rows = np.where(bin_mask.any(axis=1))[0]

    return [
        round((x0 + int(dark_cols[0]))      / page_w, 6),
        round((y0 + int(dark_rows[0]))      / page_h, 6),
        round((x0 + int(dark_cols[-1]) + 1) / page_w, 6),
        round((y0 + int(dark_rows[-1]) + 1) / page_h, 6),
    ]


def resolve_bbox_overlaps(units: List[TextUnit],
                          source_arr: np.ndarray,
                          page_w: int,
                          page_h: int) -> List[TextUnit]:
    """
    Resolve overlapping tight bboxes using containment-based truncation.

    For each pair of words whose tight bboxes overlap:

    Case 1 — B's tight bbox is fully inside A's tight bbox:
        Truncate A on the side whose edge is closer to B's x-centre.
        Recalculate A's tight bbox from pixels within the new boundary.

    Case 2 — A's tight bbox is fully inside B's tight bbox:
        Same, truncating B instead.

    Case 3 — Partial overlap (neither fully inside the other):
        Set bbox_overlap_partial=True on both words.
        Do not attempt resolution.

    Iterates until no more containment cases remain.
    Multiple contained words (e.g. both '>' and '15' inside '121°C')
    are resolved one at a time; each recalculation may eliminate
    subsequent pairs automatically.

    Flags set on units
    ------------------
    bbox_overlap_resolved : list of str
        Texts of words that triggered a truncation of this unit.
        Present only on truncated words.
    bbox_overlap_partial : bool
        True when this word is in a partial-overlap pair that could
        not be resolved. Flagged for future investigation.

    TODO: Duplicate text case not yet handled. Currently assumes
    overlapping words are not duplicates of each other.
    """

    def _px(u):
        tb = u.get('tbox', u['bbox_norm'])
        return [round(tb[0]*page_w), round(tb[1]*page_h),
                round(tb[2]*page_w), round(tb[3]*page_h)]

    def _overlaps(a, b):
        return (a[0] < b[2] and b[0] < a[2] and
                a[1] < b[3] and b[1] < a[3])

    def _fully_inside(inner, outer):
        return (inner[0] >= outer[0] and inner[1] >= outer[1] and
                inner[2] <= outer[2] and inner[3] <= outer[3])

    MAX_ITER = CFG.tight_bbox.overlap_max_iterations

    for _ in range(MAX_ITER):

        # Collect all currently overlapping pairs
        pairs = [(i, j)
                 for i in range(len(units))
                 for j in range(i + 1, len(units))
                 if _overlaps(_px(units[i]), _px(units[j]))]

        if not pairs:
            break

        resolved_any = False

        for i, j in pairs:
            ta = _px(units[i])
            tb = _px(units[j])

            if not _overlaps(ta, tb):
                continue   # already resolved earlier in this pass

            b_in_a = _fully_inside(tb, ta)
            a_in_b = _fully_inside(ta, tb)

            if b_in_a:
                # B is inside A → truncate A
                cx_b = (tb[0] + tb[2]) / 2.0
                if (ta[2] - cx_b) <= (cx_b - ta[0]):
                    # B is in right half of A → cut A's right edge at B's left
                    units[i]['tbox'] = _recalculate_tight_bbox(
                        units[i], source_arr, page_w, page_h,
                        new_x1_px=tb[0])
                else:
                    # B is in left half of A → cut A's left edge at B's right
                    units[i]['tbox'] = _recalculate_tight_bbox(
                        units[i], source_arr, page_w, page_h,
                        new_x0_px=tb[2])
                units[i].setdefault('bbox_overlap_resolved', []).append(
                    units[j]['text'])
                resolved_any = True

            elif a_in_b:
                # A is inside B → truncate B
                cx_a = (ta[0] + ta[2]) / 2.0
                if (tb[2] - cx_a) <= (cx_a - tb[0]):
                    # A is in right half of B → cut B's right edge at A's left
                    units[j]['tbox'] = _recalculate_tight_bbox(
                        units[j], source_arr, page_w, page_h,
                        new_x1_px=ta[0])
                else:
                    # A is in left half of B → cut B's left edge at A's right
                    units[j]['tbox'] = _recalculate_tight_bbox(
                        units[j], source_arr, page_w, page_h,
                        new_x0_px=ta[2])
                units[j].setdefault('bbox_overlap_resolved', []).append(
                    units[i]['text'])
                resolved_any = True

            else:
                # Partial overlap — flag, do not resolve
                units[i]['bbox_overlap_partial'] = True
                units[j]['bbox_overlap_partial'] = True

        if not resolved_any:
            break

    return units


def detect_overlaps(units: List[TextUnit]) -> List[TextUnit]:
    """
    Flag words whose tight bboxes overlap with any other word's tight bbox.

    Sets  unit['bbox_overlap'] = True  on every member of an overlapping pair.
    Words without overlaps get  unit['bbox_overlap'] = False.

    Overlapping bboxes indicate a Tesseract segmentation error (the bbox of one
    word absorbed the pixels of a neighbouring word) or genuine document element
    overlap (e.g. a logo overlapping a nearby glyph).  Either way the source
    crop for that word contains ink that does not belong to it, which misleads
    orientation detection and IoU computation.
    """
    for u in units:
        u.setdefault('bbox_overlap', False)

    n = len(units)
    for i in range(n):
        for j in range(i + 1, n):
            a  = units[i];  b  = units[j]
            ta = a.get('tbox', a['bbox_norm'])
            tb = b.get('tbox', b['bbox_norm'])
            # Axis-aligned rectangle intersection test
            if (ta[0] < tb[2] and tb[0] < ta[2] and
                    ta[1] < tb[3] and tb[1] < ta[3]):
                a['bbox_overlap'] = True
                b['bbox_overlap'] = True

    return units
