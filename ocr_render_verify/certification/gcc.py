"""
gcc.py
======
Glyph Confusability Check (GCC).

For each character in a word that belongs to a confusable group, GCC:
  1. Isolates the character's column range using cp (column profile) segmentation.
  2. Renders each confusable substitute into that same column range using
     every font in the GCC font pool.
  3. Counts how many fonts produce higher IoU for the substitute than for
     the original.
  4. Flags the character as AMBIGUOUS if the substitute wins in a majority
     of fonts (>= ambiguity_threshold fraction).

This is a post-reconstruction verification pass.  It does not change the
reconstruction; it annotates the result with potential OCR errors.

Multi-character confusable sequences (rn/m, li/h, etc.) are defined in
gcc_config.yaml but are NOT YET IMPLEMENTED in this module.  The function
silently skips them.

Dependency on cp (column profile) segmentation
------------------------------------------------
GCC reuses the same threshold sweep logic as GPA to find ink run boundaries.
If the cp cannot be segmented into exactly n_chars runs at any
threshold in [0.05, 0.40], the word is skipped (ran=True, flags=[]).
"""

from __future__ import annotations

import os
from typing import List, Dict, Tuple, Optional, Set

import numpy as np

from ocr_render_verify.config import GCC_CFG
from ocr_render_verify._imaging import cp_runs as _find_ink_runs
from ocr_render_verify._rendering import glyph_natural_dims as _glyph_nat_dims, render_char as _render_single_char
from ocr_render_verify.types import GccFlag, GccWordResult


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_gcc_font_paths() -> List[str]:
    """
    Resolve font filenames from GCC_CFG to absolute paths in recon/fonts/.
    Missing files are silently skipped.
    """
    from ocr_render_verify.fonts.downloader import FONTS_DIR
    return [
        os.path.join(FONTS_DIR, fname)
        for fname in GCC_CFG.gcc.fonts
        if os.path.exists(os.path.join(FONTS_DIR, fname))
    ]


def _build_confusable_map(groups: List[dict]) -> Dict[str, Set[str]]:
    """
    Build  char → set_of_confusables  from the group list.
    One character can belong to multiple groups.
    """
    mapping: Dict[str, Set[str]] = {}
    for group in groups:
        chars = group.get('chars', [])
        char_set = set(chars)
        for ch in chars:
            mapping.setdefault(ch, set()).update(char_set - {ch})
    return mapping


def _tri(src: np.ndarray, rec: np.ndarray) -> Tuple[float, float, float]:
    inter = int((src & rec).sum())
    union = int((src | rec).sum())
    if union == 0:
        return 0.0, 0.0, 0.0
    iou = inter / union
    sur = int((~src & rec).sum()) / union
    dfc = int((src & ~rec).sum()) / union
    return iou, sur, dfc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_gcc(
        word_idx:   int,
        text:       str,
        tight_bin:  np.ndarray,
        tgt_h:      int,
) -> GccWordResult:
    """
    Run GCC on one word.

    Parameters
    ----------
    word_idx  : index of this word in result.units (for reporting)
    text      : OCR-extracted text for the word
    tight_bin : binarised source crop, shape (tgt_h, tgt_w)
    tgt_h     : word tight-bbox height in pixels

    Returns
    -------
    GccWordResult  (ran=False and flags=[] when word has no confusable chars
                    or cp cannot be segmented)
    """
    tb_norm = None   # filled in by caller via GccWordResult

    groups      = GCC_CFG.gcc.confusable_groups
    conf_map    = _build_confusable_map(groups)
    t_flag      = float(GCC_CFG.gcc.ambiguity_threshold)
    min_w_px    = int(GCC_CFG.gcc.min_char_width_px)
    min_h_px    = int(GCC_CFG.gcc.min_char_height_px)
    fps         = _get_gcc_font_paths()

    # ── Quick check: does this word contain any confusable character? ──────
    has_confusable = any(ch in conf_map for ch in text)
    if not has_confusable or tgt_h < min_h_px or not fps:
        return GccWordResult(
            word_idx=word_idx, text=text,
            bbox_norm=[], tbox=[],
            flags=[], ran=False,
        )

    # ── cp (column profile) segmentation ─────────────────────────────────────────────
    vp   = tight_bin.sum(axis=0).astype(float)
    vmax = vp.max()
    if vmax == 0:
        return GccWordResult(
            word_idx=word_idx, text=text,
            bbox_norm=[], tbox=[],
            flags=[], ran=True,
        )

    n_chars = len(text)
    found_runs = None
    for t_frac in np.linspace(0.05, 0.40, 8):
        runs = _find_ink_runs(vp > t_frac * vmax)
        if len(runs) == n_chars:
            found_runs = runs
            break

    if found_runs is None:
        # Cannot segment — ran=True but no flags
        return GccWordResult(
            word_idx=word_idx, text=text,
            bbox_norm=[], tbox=[],
            flags=[], ran=True,
        )

    # ── Per-character confusability check ──────────────────────────────────
    flags: List[GccFlag] = []

    for i, (ch, (col_s, col_e)) in enumerate(zip(text, found_runs)):
        subs = conf_map.get(ch)
        if not subs:
            continue

        char_w_px = col_e - col_s + 1
        if char_w_px < min_w_px:
            continue

        src_char = tight_bin[:, col_s:col_e + 1]   # (tgt_h, char_w_px)

        for sub in sorted(subs):   # sorted for deterministic output
            sub_wins = 0; orig_wins = 0; tied = 0

            for fp in fps:
                nw_o, nh_o = _glyph_nat_dims(ch,  fp)
                nw_s, nh_s = _glyph_nat_dims(sub, fp)
                if nw_o == 0 or nw_s == 0:
                    continue

                rh_o = max(1, round(nh_o * char_w_px / nw_o))
                rh_s = max(1, round(nh_s * char_w_px / nw_s))

                ro = _render_single_char(ch,  fp, char_w_px, tgt_h,
                                          src_col_bin=src_char,
                                          char_h_font=rh_o)
                rs = _render_single_char(sub, fp, char_w_px, tgt_h,
                                          src_col_bin=src_char,
                                          char_h_font=rh_s)
                if ro is None or rs is None:
                    continue

                iou_o = _tri(src_char, ro)[0]
                iou_s = _tri(src_char, rs)[0]

                if   iou_s > iou_o + 0.005: sub_wins  += 1
                elif iou_o > iou_s + 0.005: orig_wins += 1
                else:                        tied      += 1

            total    = sub_wins + orig_wins + tied
            fraction = sub_wins / total if total else 0.0
            verdict  = 'AMBIGUOUS' if fraction >= t_flag else 'CLEAN'

            flags.append(GccFlag(
                char_idx=i,
                original=ch,
                substitute=sub,
                sub_wins=sub_wins,
                orig_wins=orig_wins,
                tied=tied,
                total_fonts=total,
                fraction=round(fraction, 4),
                verdict=verdict,
            ))

    return GccWordResult(
        word_idx=word_idx, text=text,
        bbox_norm=[], tbox=[],
        flags=flags, ran=True,
    )
