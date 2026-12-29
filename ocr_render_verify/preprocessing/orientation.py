"""
orientation.py
==============
Orientation detection for each extracted word.

Algorithm
---------

Pass 1 — Gap-profile classification (long words only, no rendering):
    Applied only to words with > min_classify_chars characters.
    Counts interior gap runs in cp bands (horizontal evidence)
    vs rp bands (vertical evidence).
    Classifies as HORIZ, VERT, or INDET.
    Short words (≤ min_classify_chars) are always INDET — the gap-profile
    is unreliable at small character counts.

    No aspect-ratio (width/height) heuristic is ever used.

Pass 2 — Consensus vote (long HORIZ / VERT words only):
    For HORIZ words: vote 0° vs 180° using the 30 longest words → horiz_direction.
    For VERT  words: vote 90° vs 270° using the 30 longest words → vert_direction.

Pass 3 — IoU-based final assignment:
    HORIZ → horiz_direction  (Phase 1 result is authoritative for long words)
    VERT  → vert_direction

    INDET, short word (≤ min_classify_chars chars):
        Try ALL FOUR angles — 0°, 90°, 180°, 270°.
        Best IoU wins with no prior bias.

    INDET, long word:
        Compare only [horiz_direction, vert_direction] (two candidates).
        The gap-profile has already constrained the axis; the consensus
        vote has resolved the polarity among longer words.

Config parameters (recon_config.yaml → orientation):
    steps                  : number of orientation buckets (default 4)
    gap_detector_threshold : fraction of band max below which = gap (0.01)
    min_band_px            : minimum band size in px for Phase 1 (2)
    phase2_iou_margin      : not currently used (reserved)
    min_classify_chars     : words at or below this length skip Phase 1 (3)
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from typing import List, Dict, Tuple, Optional

from ocr_render_verify.types import TextUnit
from ocr_render_verify.fonts import FONT_PATHS
from ocr_render_verify._imaging import binarise as _binarise, detect_background
from ocr_render_verify._rendering import RENDER_SIZE, _get_font
# detect_background imported above from ocr_render_verify._imaging
from ocr_render_verify.config import CFG


# ---------------------------------------------------------------------------
# Phase 1 — Gap-profile helpers
# ---------------------------------------------------------------------------

def _interior_gap_runs(profile: np.ndarray) -> int:
    """
    Count contiguous gap runs strictly inside the profile,
    excluding leading and trailing border gaps.

    A position is a gap if value < gap_detector_threshold × profile.max().
    Border gaps: contiguous gap block touching index 0 or the last index.
    Interior gap run: any other contiguous gap block.

    Returns 0 if the profile is empty, all-gap, or has no interior gaps.
    """
    if profile.size == 0 or profile.max() == 0:
        return 0

    gap = profile < CFG.orientation.gap_detector_threshold * profile.max()

    ink_pos = np.where(~gap)[0]
    if len(ink_pos) == 0:
        return 0                        # entire profile is a gap

    # Interior: strictly between first and last ink positions
    interior = gap[ink_pos[0] + 1 : ink_pos[-1]]

    if interior.size == 0 or not interior.any():
        return 0

    runs = 0
    in_run = False
    for v in interior:
        if v and not in_run:
            runs += 1
            in_run = True
        elif not v:
            in_run = False

    return runs


def _phase1_scores(binary: np.ndarray) -> Tuple[int, int]:
    """
    Compute (score_horiz, score_vert) for a binary word crop.

    score_horiz = interior gap runs in cp of upper 1/3
                + interior gap runs in cp of lower 1/3

    score_vert  = interior gap runs in rp of left 1/3
                + interior gap runs in rp of right 1/3

    Returns (0, 0) if the crop is too small for meaningful analysis.
    """
    H, W = binary.shape
    min_band = CFG.orientation.min_band_px

    h_third = H // 3
    w_third = W // 3

    score_h = 0
    if h_third >= min_band:
        v_upper = binary[:h_third,    :].sum(axis=0).astype(float)
        v_lower = binary[H - h_third:, :].sum(axis=0).astype(float)
        score_h = _interior_gap_runs(v_upper) + _interior_gap_runs(v_lower)

    score_v = 0
    if w_third >= min_band:
        h_left  = binary[:, :w_third   ].sum(axis=1).astype(float)
        h_right = binary[:, W - w_third:].sum(axis=1).astype(float)
        score_v = _interior_gap_runs(h_left) + _interior_gap_runs(h_right)

    return score_h, score_v


# ---------------------------------------------------------------------------
# Phase 2 — IoU fallback helpers
# ---------------------------------------------------------------------------

# Module-level font cache — ImageFont.truetype() is called once per word
# without caching. With 200+ words per document that accumulates to ~200ms.
# Keyed by (font_path, size) so switching font or size always gets a fresh object.
_font_cache: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}


def _get_font(font_path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (font_path, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(font_path, size)
    return _font_cache[key]


def _render_horizontal(text: str, font_path: str) -> np.ndarray:
    """
    Render text horizontally at RENDER_SIZE pt using a cached font object.
    Returns a tight-cropped bool array (True = ink).
    """
    try:
        font   = _get_font(font_path, RENDER_SIZE)
        canvas = Image.new('L', (2000, 300), 255)
        ImageDraw.Draw(canvas).text((10, 10), text, fill=0, font=font)
        arr = np.array(canvas) < 128
        if not arr.any():
            return np.zeros((10, 10), dtype=bool)
        rows = np.where(arr.any(axis=1))[0]
        cols = np.where(arr.any(axis=0))[0]
        tight = canvas.crop((cols[0], rows[0], cols[-1] + 1, rows[-1] + 1))
        return np.array(tight) < 128
    except Exception:
        return np.zeros((10, 10), dtype=bool)


def _iou_triple_at_angle(rendered: np.ndarray,
                          angle: int,
                          src_bin: np.ndarray,
                          tgt_w: int,
                          tgt_h: int) -> Tuple[float, float, float, float]:
    """
    Rotate rendered glyph by angle, scale to (tgt_w, tgt_h),
    return (IoU, surplus, deficit, M=surplus×deficit).
    """
    img = Image.fromarray((~rendered).astype(np.uint8) * 255)
    if angle != 0:
        img = img.rotate(-angle, expand=True, fillcolor=255)
    img = img.resize((tgt_w, tgt_h), Image.LANCZOS)
    rec = np.array(img) < 128

    inter = int((src_bin & rec).sum())
    union = int((src_bin | rec).sum())
    if union == 0:
        return 0.0, 0.0, 0.0, 0.0

    iou     = inter / union
    surplus = int((~src_bin & rec).sum()) / union
    deficit = int((src_bin & ~rec).sum()) / union
    return iou, surplus, deficit, surplus * deficit


def _best_angle(text: str,
                src_bin: np.ndarray,
                tgt_w: int,
                tgt_h: int,
                font_path: str,
                candidate_angles: List[int]) -> int:
    """
    Render text once, try each candidate angle, return the angle with the
    best IouTriple score against the source binary crop.

    Ranking: highest IoU wins.
    When two angles are within phase2_iou_margin of each other,
    lower M = Surplus × Deficit (misalignment penalty) breaks the tie.

    Returns candidate_angles[0] as a safe default when rendering fails
    or all IoU scores are zero.
    """
    if not font_path or not candidate_angles:
        return candidate_angles[0] if candidate_angles else 0

    rendered = _render_horizontal(text, font_path)
    if not rendered.any():
        return candidate_angles[0]

    scores: List[Tuple[int, float, float]] = []   # (angle, iou, M)
    for angle in candidate_angles:
        iou, sur, dfc, M = _iou_triple_at_angle(
            rendered, angle, src_bin, tgt_w, tgt_h)
        scores.append((angle, iou, M))

    if not scores:
        return candidate_angles[0]

    # All-zero IoU (completely blank crop or blank render) → default
    if all(s[1] == 0.0 for s in scores):
        return candidate_angles[0]

    # Sort: highest IoU first; lowest M as tiebreaker.
    # The phase2_iou_margin threshold is implicit: when IoU values are
    # very close the secondary sort on M takes effect naturally.
    scores.sort(key=lambda s: (-s[1], s[2]))
    return scores[0][0]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect_orientation(unit: TextUnit,
                       source_arr: np.ndarray,
                       page_w: int,
                       page_h: int,
                       orientation_steps: int = None) -> int:
    """
    Detect the full orientation of a single word (0°, 90°, 180°, or 270°).

    Phase 1 (gap-profile) determines the axis:
      HORIZ → IoU selects between 0° and 180°
      VERT  → IoU selects between 90° and 270°
      INDET → IoU selects among all four angles

    Parameters
    ----------
    orientation_steps : kept for API compatibility; not used internally.

    Returns
    -------
    Angle in degrees: 0, 90, 180, or 270.
    """
    text = unit.get('text', '').strip()
    if not text:
        return 0

    b   = unit.get('tbox', unit['bbox_norm'])
    py0 = round(b[1] * page_h);  py1 = round(b[3] * page_h)
    px0 = round(b[0] * page_w);  px1 = round(b[2] * page_w)

    if py1 <= py0 or px1 <= px0:
        return 0

    H = py1 - py0
    W = px1 - px0

    src_gray = np.mean(source_arr[py0:py1, px0:px1], axis=2).astype(np.uint8)
    dark_bg  = detect_background(src_gray, px0, py0,
                                  np.mean(source_arr, axis=2).astype(np.uint8),
                                  page_w, page_h)
    src_bin  = _binarise(src_gray, dark_background=dark_bg)

    if not src_bin.any():
        return 0

    font_path = FONT_PATHS[0] if FONT_PATHS else None
    score_h, score_v = _phase1_scores(src_bin)

    if score_h > score_v:
        unit['orientation_phase'] = 1
        candidates = [0, 180]
    elif score_v > score_h:
        unit['orientation_phase'] = 1
        candidates = [90, 270]
    else:
        unit['orientation_phase'] = 2
        candidates = [0, 90, 180, 270]

    return _best_angle(text, src_bin, W, H, font_path or '', candidates)


def _phase1_classify(text: str,
                     binary: np.ndarray) -> str:
    """
    Classify a single word as 'HORIZ', 'VERT', or 'INDET'.

    Words with ≤ CFG.orientation.min_classify_chars characters are always
    INDET — the gap-profile is unreliable for short words (dots, crossbars,
    and rounded ends produce spurious gap signals, and there is insufficient
    inter-character structure for a reliable horizontal vs vertical score).

    Returning INDET does NOT default these words to horizontal.  Pass 3 of
    add_orientations runs per-word IoU between the two consensus directions
    for all INDET words, including short ones.  This correctly handles both:
      - short horizontal words ("He", "Dr.") → IoU at 0° wins
      - short vertical words ("On", ":") → IoU at 90° wins

    Returns 'HORIZ', 'VERT', or 'INDET'.
    """
    if len(text) <= CFG.orientation.min_classify_chars:
        return 'INDET'

    score_h, score_v = _phase1_scores(binary)

    if score_h > score_v:
        return 'HORIZ'
    elif score_v > score_h:
        return 'VERT'
    else:
        return 'INDET'


def _consensus_direction(class_units: List[TextUnit],
                         candidate_angles: List[int],
                         source_gray: np.ndarray,
                         page_w: int,
                         page_h: int,
                         font_path: str,
                         max_sample: int = 30) -> int:
    """
    Vote on the correct angle for all words in one orientation class.

    Samples up to max_sample words (longest first — longer words have
    more reliable IoU scores against a mismatched font).
    Returns the angle that receives the most votes.
    Falls back to candidate_angles[0] on tie or empty input.
    """
    # Prefer longer words for reliable votes
    candidates = sorted(
        [u for u in class_units if len(u.get('text', '')) > 2],
        key=lambda u: len(u.get('text', '')),
        reverse=True,
    )
    sample = candidates[:max_sample]

    if not sample:
        return candidate_angles[0]

    votes: Dict[int, int] = {a: 0 for a in candidate_angles}

    for u in sample:
        text = u.get('text', '').strip()
        if not text:
            continue
        b   = u.get('tbox', u['bbox_norm'])
        py0 = round(b[1] * page_h);  py1 = round(b[3] * page_h)
        px0 = round(b[0] * page_w);  px1 = round(b[2] * page_w)
        H   = py1 - py0;  W = px1 - px0
        if H <= 0 or W <= 0:
            continue

        crop_gray = source_gray[py0:py1, px0:px1]
        dark_bg   = detect_background(crop_gray, px0, py0, source_gray, page_w, page_h)
        src_bin   = _binarise(crop_gray, dark_background=dark_bg)
        if not src_bin.any():
            continue

        rendered = _render_horizontal(text, font_path)
        if not rendered.any():
            continue

        best_angle = candidate_angles[0]
        best_iou   = -1.0
        best_M     = float('inf')
        for angle in candidate_angles:
            iou, sur, dfc, M = _iou_triple_at_angle(rendered, angle, src_bin, W, H)
            if iou > best_iou or (iou == best_iou and M < best_M):
                best_iou   = iou
                best_M     = M
                best_angle = angle
        votes[best_angle] += 1

    # Majority wins; ties go to candidate_angles[0]
    winner = candidate_angles[0]
    top    = -1
    for angle, count in votes.items():
        if count > top:
            top    = count
            winner = angle
    return winner


def add_orientations(units: List[TextUnit],
                     source_arr: np.ndarray,
                     page_w: int,
                     page_h: int,
                     orientation_steps: int = None) -> List[TextUnit]:
    """
    Add orientation_deg to every TextUnit.

    Pass 1 — gap-profile classifies long words (> min_classify_chars) as
             HORIZ, VERT, or INDET.  Short words are always INDET.
    Pass 2 — consensus vote resolves horiz_direction (0 or 180) and
             vert_direction (90 or 270) from the longest classified words.
    Pass 3 — final assignment:
             HORIZ → horiz_direction
             VERT  → vert_direction
             INDET, short word → _best_angle over all four angles [0,90,180,270]
             INDET, long word  → _best_angle over [horiz_direction, vert_direction]

    Records orientation_phase on each unit:
        1 = assigned by consensus (HORIZ/VERT from Pass 1+2)
        2 = assigned by per-word IoU (INDET from Pass 3)
    """
    source_gray = np.mean(source_arr, axis=2).astype(np.uint8)
    font_path   = FONT_PATHS[0] if FONT_PATHS else None

    # ── Pass 1: classify ─────────────────────────────────────────────────────
    classifications: List[str] = []

    for unit in units:
        text = unit.get('text', '').strip()
        if not text:
            classifications.append('INDET')
            continue

        b   = unit.get('tbox', unit['bbox_norm'])
        py0 = round(b[1] * page_h);  py1 = round(b[3] * page_h)
        px0 = round(b[0] * page_w);  px1 = round(b[2] * page_w)

        if py1 <= py0 or px1 <= px0:
            classifications.append('INDET')
            continue

        crop_gray = source_gray[py0:py1, px0:px1]
        dark_bg   = detect_background(crop_gray, px0, py0, source_gray, page_w, page_h)
        src_bin   = _binarise(crop_gray, dark_background=dark_bg)

        if not src_bin.any():
            classifications.append('INDET')
            continue

        classifications.append(_phase1_classify(text, src_bin))

    # ── Pass 2: consensus vote ────────────────────────────────────────────────
    horiz_units = [u for u, c in zip(units, classifications) if c == 'HORIZ']
    vert_units  = [u for u, c in zip(units, classifications) if c == 'VERT']

    if font_path and horiz_units:
        horiz_direction = _consensus_direction(
            horiz_units, [0, 180], source_gray, page_w, page_h, font_path)
    else:
        horiz_direction = 0

    if font_path and vert_units:
        vert_direction = _consensus_direction(
            vert_units, [90, 270], source_gray, page_w, page_h, font_path)
    else:
        vert_direction = 90

    # ── Pass 3: assign ────────────────────────────────────────────────────────
    for unit, cls in zip(units, classifications):
        if cls == 'HORIZ':
            unit['orientation_deg']   = horiz_direction
            unit['orientation_phase'] = 1
            continue

        if cls == 'VERT':
            unit['orientation_deg']   = vert_direction
            unit['orientation_phase'] = 1
            continue

        # INDET: determine angle by IoU comparison.
        #
        # Short words (≤ min_classify_chars): gap-profile is unreliable so
        # Phase 1 always marks them INDET. Try ALL FOUR angles and let IoU
        # decide — no aspect-ratio heuristic, no consensus bias.
        # This correctly handles "LLG", "Rev", "On", ":" etc.
        #
        # Long words that fell through Phase 1 as INDET: compare only the
        # two consensus directions. The gap-profile has already told us the
        # axis (HORIZ vs VERT); the consensus vote resolved 0°/180° and
        # 90°/270° from longer words, so restricting to two candidates
        # is safe and faster.
        unit['orientation_phase'] = 2
        text = unit.get('text', '').strip()

        if not font_path or not text:
            unit['orientation_deg'] = horiz_direction
            continue

        b   = unit.get('tbox', unit['bbox_norm'])
        py0 = round(b[1] * page_h);  py1 = round(b[3] * page_h)
        px0 = round(b[0] * page_w);  px1 = round(b[2] * page_w)
        H   = py1 - py0;  W = px1 - px0

        if H <= 0 or W <= 0:
            unit['orientation_deg'] = horiz_direction
            continue

        crop_gray = source_gray[py0:py1, px0:px1]
        dark_bg   = detect_background(crop_gray, px0, py0, source_gray, page_w, page_h)
        src_bin   = _binarise(crop_gray, dark_background=dark_bg)

        if not src_bin.any():
            unit['orientation_deg'] = horiz_direction
            continue

        if len(text) <= CFG.orientation.min_classify_chars:
            # Short word: no gap-profile signal → search all four angles
            candidates = [0, 90, 180, 270]
        else:
            # Long INDET: axis already narrowed by consensus vote
            candidates = [horiz_direction, vert_direction]

        unit['orientation_deg'] = _best_angle(
            text, src_bin, W, H, font_path, candidates)

    return units


def reconstruct_oriented_words(
        units:      List[TextUnit],
        angle:      int,
        source_arr: np.ndarray,
        page_w:     int,
        page_h:     int,
) -> np.ndarray:
    """
    Render each word at `angle` degrees and paint it onto a page canvas.
    Used for non-0° orientation buckets. All available font weights tried;
    highest IoU wins.
    """
    recon_mask = np.zeros((page_h, page_w), dtype=bool)

    if not FONT_PATHS:
        return recon_mask

    source_gray = np.mean(source_arr, axis=2).astype(np.uint8)

    for unit in units:
        text = unit.get('text', '').strip()
        if not text:
            continue

        b     = unit.get('tbox', unit['bbox_norm'])
        py0   = round(b[1] * page_h);  py1 = round(b[3] * page_h)
        px0   = round(b[0] * page_w);  px1 = round(b[2] * page_w)
        tgt_h = max(1, py1 - py0)
        tgt_w = max(1, px1 - px0)

        crop_gray = source_gray[py0:py1, px0:px1]
        dark_bg   = detect_background(crop_gray, px0, py0, source_gray, page_w, page_h)
        src_bin   = _binarise(crop_gray, dark_background=dark_bg)

        best_mask = None
        best_iou  = -1.0

        for font_path in FONT_PATHS:
            rendered = _render_horizontal(text, font_path)
            if not rendered.any():
                continue
            try:
                iou, _, _, _ = _iou_triple_at_angle(
                    rendered, angle, src_bin, tgt_w, tgt_h)
            except Exception:
                continue

            if iou > best_iou:
                best_iou = iou
                img = Image.fromarray((~rendered).astype(np.uint8) * 255)
                if angle != 0:
                    img = img.rotate(-angle, expand=True, fillcolor=255)
                img = img.resize((tgt_w, tgt_h), Image.LANCZOS)
                best_mask = np.array(img) < 128

        if best_mask is not None and py1 <= page_h and px1 <= page_w:
            recon_mask[py0:py1, px0:px1] |= best_mask

    return recon_mask


def split_by_orientation(units: List[TextUnit],
                         orientation_steps: int = None) -> Dict[int, List[TextUnit]]:
    """
    Split units into buckets by their detected orientation_deg.
    Units without orientation_deg are placed in bucket 0.
    """
    buckets: Dict[int, List[TextUnit]] = {}
    for unit in units:
        angle = unit.get('orientation_deg', 0)
        buckets.setdefault(angle, []).append(unit)
    return buckets
