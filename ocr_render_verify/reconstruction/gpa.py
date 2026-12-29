"""
gpa.py — Gap-Profile Anchoring (GPA) reconstruction
=====================================================

GPA reconstructs a word using the source cp ink runs to
derive a global scale factor for the font glyphs, then places
each glyph directly at its cp run position.

Algorithm
---------
1. Compute the cp (column profile) of the source word crop.
2. Threshold-sweep to find a threshold at which the number of ink runs
   equals the number of characters exactly.
3. For each ink run i, measure the run width (run_w[i]) and record the
   source column binary (src_col_bin[i]) for vertical positioning.
4. For each candidate font, obtain the natural tight glyph dimensions
   (nat_w_i, nat_h_i) for every character at RENDER_SIZE pt.
5. For each run i, compute a candidate global scale factor:
       f_i = run_w[i] / nat_w_i
   This is the factor that makes character i fill its run width exactly
   while preserving the glyph's natural aspect ratio.
6. Try each f_i as the GLOBAL scale for ALL characters in the word.
   Every character is rendered at (round(nat_w_j * f_i), round(nat_h_j * f_i)).
   Vertical position (char_y0) comes from src_col_bin[j].
   Characters are placed directly at run_starts[j] — no Nelder-Mead.
7. Keep the (font, factor) combination with the highest IoU.

Key properties
--------------
- Two identical characters (e.g. "00" in "9001", "AA" in "DATA") are
  always rendered at the same dimensions because they share the same
  (nat_w, nat_h) and the same global factor f.
- The cp run widths serve only to COUNT characters and to GENERATE
  candidate scale factors — they do not directly control any render dimension.
- No Nelder-Mead: placement is direct and deterministic given the factor.

Viability
---------
If no threshold produces exactly N runs, gpa_word returns (None, {}) and
the caller falls back to NM line reconstruction.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import numpy as np
from PIL import Image, ImageFont, ImageDraw

from ocr_render_verify.types import TextUnit, CharPositions
from ocr_render_verify.config import CFG
from ocr_render_verify._imaging import cp as _cp, cp_runs as _find_ink_runs, baseline_row as _baseline_row
from ocr_render_verify._rendering import RENDER_SIZE, render_char as _render_single_char, glyph_natural_dims as _glyph_nat_dims
from ocr_render_verify.fonts import FONT_PATHS


# Font cache lives in ocr_render_verify._rendering
from ocr_render_verify._rendering import _get_font


# ---------------------------------------------------------------------------
# cp and gap helpers
# ---------------------------------------------------------------------------



def _gap_cols(profile: np.ndarray, threshold_frac: float = None) -> np.ndarray:
    if threshold_frac is None:
        threshold_frac = CFG.gpa.gap_threshold_frac
    if profile.size == 0 or profile.max() == 0:
        return np.ones(len(profile), dtype=bool)
    return profile <= profile.max() * threshold_frac




# render_char imported from ocr_render_verify._rendering as _render_single_char


# glyph_natural_dims imported from ocr_render_verify._rendering as _glyph_nat_dims


# ---------------------------------------------------------------------------
# Baseline-X positioning — helper and main function
# ---------------------------------------------------------------------------

# Character classification rule set (derived empirically from source-2.png,
# cross-checked pixel-by-pixel; font-dependent — may need updating for new
# document fonts).
_FLOATING      = frozenset('-°>™')
_APEX3         = frozenset('mM')        # 3 baseline contacts
_APEX2         = frozenset('ANWnwh')    # 2 baseline contacts
_KTYPE         = frozenset('KkR')       # 2 contacts: stem + diagonal arm
_ROUNDSTRAIGHT = frozenset('adugbpq')   # 1 or 2: round bowl + straight stroke
_SMALL_GAP     = 3                      # px: intra-character connector gaps


def _baseline_spans(
        text:     str,
        row_ink:  np.ndarray,
        col_runs: Optional[List[Tuple[int, int]]] = None,
) -> Optional[List[Optional[Tuple[int, int]]]]:
    """
    Map baseline-row ink contacts to per-character x-spans.

    Returns a list of Optional[(x_start, x_end)] per character in `text`,
    or None if the blob count is incompatible with the character rule set.

    Floating characters (-, °, >, ™) contribute 0 baseline contacts and
    get None as their span (or a col_runs fallback if provided).

    Parameters
    ----------
    text     : word text string.
    row_ink  : boolean 1-D array — ink/no-ink at the baseline pixel row.
    col_runs : column-profile runs (1 per char) used as fallback span for
               floating characters; pass None to leave floats as None.
    """
    blobs   = _find_ink_runs(row_ink)
    n_blobs = len(blobs)

    # ── Per-character minimum blob count ──────────────────────────────────
    min_blobs_per = []
    for c in text:
        if c in _FLOATING:              min_blobs_per.append(0)
        elif c in _APEX3:               min_blobs_per.append(3)
        elif c in _APEX2 | _KTYPE:      min_blobs_per.append(2)
        else:                           min_blobs_per.append(1)  # normal + RS

    n_rs     = sum(1 for c in text if c in _ROUNDSTRAIGHT)
    fixed    = sum(min_blobs_per)
    n_splits = n_blobs - fixed          # how many RS chars show 2 blobs

    if n_splits < 0 or n_splits > n_rs:
        return None                     # impossible assignment

    # Suffix sums: suffix_min[i] = min blobs needed from char i onward
    suffix_min = [0] * (len(text) + 1)
    for i in range(len(text) - 1, -1, -1):
        suffix_min[i] = suffix_min[i + 1] + min_blobs_per[i]

    # Gap between each consecutive blob pair
    inter_gaps = [blobs[j + 1][0] - blobs[j][1] - 1
                  for j in range(n_blobs - 1)]

    # ── Greedy left-to-right assignment ──────────────────────────────────
    spans:  List[Optional[Tuple[int, int]]] = []
    bi      = 0
    rs_left = n_splits

    for ci, c in enumerate(text):

        if c in _FLOATING:
            fb = col_runs[ci] if (col_runs and ci < len(col_runs)) else None
            spans.append(fb)
            continue

        if bi >= n_blobs:
            return None

        if c in _APEX3:
            if bi + 2 >= n_blobs:
                return None
            spans.append((blobs[bi][0], blobs[bi + 2][1]))
            bi += 3

        elif c in _APEX2 | _KTYPE:
            if bi + 1 >= n_blobs:
                return None
            spans.append((blobs[bi][0], blobs[bi + 1][1]))
            bi += 2

        elif c in _ROUNDSTRAIGHT:
            # Split this char into 2 blobs when:
            #   (a) gap to next blob is small (intra-char connector)  OR
            #   (b) single-blob assignment would leave too few blobs for
            #       remaining characters (must split to make totals work)
            blobs_after_1 = n_blobs - bi - 1
            min_after     = suffix_min[ci + 1]
            must_split = (rs_left > 0
                          and bi + 1 < n_blobs
                          and blobs_after_1 < min_after)
            want_split = (rs_left > 0
                          and bi + 1 < n_blobs
                          and bi < len(inter_gaps)
                          and inter_gaps[bi] <= _SMALL_GAP)
            if must_split or want_split:
                spans.append((blobs[bi][0], blobs[bi + 1][1]))
                bi += 2
                rs_left -= 1
            else:
                spans.append((blobs[bi][0], blobs[bi][1]))
                bi += 1

        else:
            spans.append((blobs[bi][0], blobs[bi][1]))
            bi += 1

    return spans if bi == n_blobs else None


def baseline_x_word(
        text:       str,
        src_bin:    np.ndarray,
        tgt_w:      int,
        tgt_h:      int,
        font_paths: Optional[List[str]] = None,
) -> Tuple[Optional[np.ndarray], Dict]:
    """
    Reconstruct one word using Baseline-X positioning.

    Derives per-character x-spans from the single pixel row at the baseline
    (row-sum 30%-of-peak threshold) rather than from a column-profile
    threshold sweep.  Floating characters (-, °, >, ™) fall back to
    column-profile for their x-span.

    Font iteration and IoU scoring are identical to gpa_word so the two
    methods are directly comparable in the hybrid pass.

    Returns
    -------
    (canvas, info)  matching gpa_word's interface; info includes
    'char_positions' (CharPositions) and 'baseline_row' (int).
    Returns (None, {}) when the baseline blob count is incompatible with
    the character rule set or no font renders a valid result.
    """
    # _baseline_row imported at module level from ocr_render_verify._imaging

    n_chars = len(text)
    if n_chars == 0 or not src_bin.any():
        return None, {}

    if font_paths is None:
        font_paths = list(FONT_PATHS)
    if not font_paths:
        return None, {}

    # ── Baseline row ──────────────────────────────────────────────────────
    baseline_row = _baseline_row(src_bin)
    row_ink      = src_bin[baseline_row, :]

    # ── Column-profile fallback (for floating char positions) ─────────────
    v_prof = _cp(src_bin)
    col_runs: Optional[List[Tuple[int, int]]] = None
    if v_prof.max() > 0:
        t_lo, t_hi = CFG.gpa.threshold_range
        for t_frac in np.linspace(t_lo, t_hi, CFG.gpa.threshold_steps):
            runs = _find_ink_runs(v_prof > t_frac * v_prof.max())
            if len(runs) == n_chars:
                col_runs = runs
                break

    # ── Assign baseline blobs to characters ───────────────────────────────
    spans = _baseline_spans(text, row_ink, col_runs)
    if spans is None:
        return None, {}

    # Build run_starts / run_widths / src_col_bins from spans
    run_starts:   List[Optional[int]]             = []
    run_widths:   List[int]                       = []
    src_col_bins: List[Optional[np.ndarray]]      = []

    for sp in spans:
        if sp is None:
            run_starts.append(None)
            run_widths.append(0)
            src_col_bins.append(None)
        else:
            x0, x1 = sp
            run_starts.append(x0)
            run_widths.append(max(1, x1 - x0 + 1))
            src_col_bins.append(src_bin[:, x0:x1 + 1])

    # ── Font / scale-factor search (mirrors gpa_word) ─────────────────────
    best_canvas: Optional[np.ndarray] = None
    best_iou    = -1.0
    best_info:  Dict = {}

    for font_path in font_paths:
        nat_dims = [_glyph_nat_dims(c, font_path) for c in text]
        if any(nw == 0 or nh == 0 for nw, nh in nat_dims):
            continue

        # Scale factors from non-floating chars only
        valid_factors = [
            rw / nw
            for rw, (nw, _) in zip(run_widths, nat_dims)
            if rw > 0 and nw > 0
        ]
        if not valid_factors:
            continue

        for f_k in valid_factors:
            renders = []
            ok = True
            for i, (char, (nat_w, nat_h), src_col) in enumerate(
                    zip(text, nat_dims, src_col_bins)):
                if run_starts[i] is None:
                    renders.append(None)   # floating — skip
                    continue
                rw  = max(1, round(nat_w * f_k))
                rh  = max(1, round(nat_h * f_k))
                ren = _render_single_char(char, font_path, rw, tgt_h,
                                          src_col_bin=src_col,
                                          char_h_font=rh)
                if ren is None:
                    ok = False
                    break
                renders.append(ren)
            if not ok:
                continue

            canvas = np.zeros((tgt_h, tgt_w), dtype=bool)
            for i, ren in enumerate(renders):
                if ren is None or run_starts[i] is None:
                    continue
                rw    = ren.shape[1]
                x     = run_starts[i]
                c_end = min(x + rw, tgt_w)
                g_w   = c_end - x
                if g_w > 0:
                    canvas[:, x:c_end] |= ren[:, :g_w]

            inter = int((src_bin & canvas).sum())
            union = int((src_bin | canvas).sum())
            iou   = inter / union if union else 0.0

            if iou > best_iou:
                best_iou    = iou
                best_canvas = canvas.copy()
                best_info   = {
                    'iou':             round(iou, 4),
                    'font_path':       font_path,
                    'scale_factor':    round(f_k, 4),
                    'baseline_row':    baseline_row,
                    'n_blobs':         len(_find_ink_runs(row_ink)),
                    'char_positions':  CharPositions(
                        word_text    = text,
                        spans        = spans,
                        method       = 'baseline_x',
                        baseline_row = baseline_row,
                    ),
                }

    if best_canvas is None:
        return None, {}
    return best_canvas, best_info


# ---------------------------------------------------------------------------
# GPA — main entry point
# ---------------------------------------------------------------------------

def gpa_word(text:       str,
             src_bin:    np.ndarray,
             tgt_w:      int,
             tgt_h:      int,
             font_paths: Optional[List[str]] = None
             ) -> Tuple[Optional[np.ndarray], Dict]:
    """
    Reconstruct one word using Gap-Profile Anchoring.

    Parameters
    ----------
    text       : extracted word text (N characters)
    src_bin    : binarised source crop, shape (tgt_h, tgt_w)
    tgt_w      : word bbox width  in pixels
    tgt_h      : word bbox height in pixels
    font_paths : font file paths to try (defaults to all 20 bundled FONT_PATHS)

    Returns
    -------
    (canvas, info)  where canvas is bool (tgt_h, tgt_w) and info is a dict.
    Returns (None, {}) when no viable threshold segmentation exists.
    """
    n_chars = len(text)
    if n_chars == 0 or not src_bin.any():
        return None, {}

    if font_paths is None:
        font_paths = list(FONT_PATHS)
    if not font_paths:
        return None, {}

    # ── Step 1: cp ─────────────────────────────────────────────────
    v_prof = _cp(src_bin)
    if v_prof.max() == 0:
        return None, {}

    # ── Step 2: threshold sweep ───────────────────────────────────────────
    t_lo, t_hi = CFG.gpa.threshold_range
    found_runs: Optional[List[Tuple[int, int]]] = None
    for t_frac in np.linspace(t_lo, t_hi, CFG.gpa.threshold_steps):
        runs = _find_ink_runs(v_prof > t_frac * v_prof.max())
        if len(runs) == n_chars:
            found_runs = runs
            break

    if found_runs is None:
        return None, {}

    # ── Step 3: run measurements ──────────────────────────────────────────
    run_starts   = [r[0]               for r in found_runs]
    run_ends     = [r[1]               for r in found_runs]
    run_widths   = [max(1, r[1]-r[0]+1) for r in found_runs]
    src_col_bins = [src_bin[:, r[0]:r[1]+1] for r in found_runs]

    best_canvas: Optional[np.ndarray] = None
    best_iou    = -1.0
    best_info:  Dict = {}

    for font_path in font_paths:

        # ── Step 4: natural glyph dims ────────────────────────────────────
        nat_dims = [_glyph_nat_dims(c, font_path) for c in text]
        if any(nw == 0 or nh == 0 for nw, nh in nat_dims):
            continue

        # ── Step 5: candidate scale factors ──────────────────────────────
        # f_i = run_w[i] / nat_w_i
        # At factor f_i, character i fills its cp run width exactly
        # while all characters share the same scale → same aspect ratios.
        factors = [rw / nw for rw, (nw, _) in zip(run_widths, nat_dims)]

        for f_k in factors:

            # Render all N characters at the global factor f_k.
            # Each character i gets:
            #   render_w = round(nat_w_i * f_k)   ← font geometry × factor
            #   render_h = round(nat_h_i * f_k)   ← same factor, preserves AR
            #   char_y0  from src_col_bin[i]       ← source vertical position
            renders = []
            ok = True
            for char, (nat_w, nat_h), src_col in zip(text, nat_dims, src_col_bins):
                rw = max(1, round(nat_w * f_k))
                rh = max(1, round(nat_h * f_k))
                ren = _render_single_char(char, font_path, rw, tgt_h,
                                          src_col_bin=src_col,
                                          char_h_font=rh)
                if ren is None:
                    ok = False
                    break
                renders.append(ren)
            if not ok:
                continue

            # ── Step 6: direct placement at run_starts ────────────────────
            canvas = np.zeros((tgt_h, tgt_w), dtype=bool)
            for i, ren in enumerate(renders):
                rw    = ren.shape[1]
                x     = run_starts[i]
                c_end = min(x + rw, tgt_w)
                g_w   = c_end - x
                if g_w > 0:
                    canvas[:, x:c_end] |= ren[:, :g_w]

            inter = int((src_bin & canvas).sum())
            union = int((src_bin | canvas).sum())
            iou   = inter / union if union else 0.0

            if iou > best_iou:
                best_iou    = iou
                best_canvas = canvas.copy()
                best_info   = {
                    'iou':          round(iou, 4),
                    'font_path':    font_path,
                    'scale_factor': round(f_k, 4),
                    'n_runs':       n_chars,
                    'char_positions': CharPositions(
                        word_text    = text,
                        spans        = list(found_runs),
                        method       = 'column_profile',
                        baseline_row = None,
                    ),
                }

    if best_canvas is None:
        return None, {}
    return best_canvas, best_info
