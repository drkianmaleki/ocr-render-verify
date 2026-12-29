"""
_rendering.py
=============
Shared font rendering utilities for the ocr-render-verify library.

This module provides the rendering functions used by both the reconstruction
algorithms (GPA, GPA_BL, NMw) and the GCC certification module.  Before this
module existed, GPA contained private rendering functions that GCC imported
directly — creating a dependency between two modules that should have no
knowledge of each other.  Both now import from here instead.

Dependencies: NumPy, PIL, ocr_render_verify.config (for RENDER_SIZE).

Functions
---------
glyph_natural_dims  Natural pixel size of a character in a given font.
render_char         Render one character into a sized box.
render_word         Render an entire word or string into a sized box.

Constants
---------
RENDER_SIZE         Point size used for all font rendering (69 pt by default).
"""

from __future__ import annotations
from typing import Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ocr_render_verify.config import CFG


# ---------------------------------------------------------------------------
# Render size constant
# ---------------------------------------------------------------------------

RENDER_SIZE: int = CFG.reconstruction.render_size_pt
"""
Point size at which all text is rendered before being scaled to fit the
target bounding box.  Read from the configuration at import time.
"""


# ---------------------------------------------------------------------------
# Font cache
# ---------------------------------------------------------------------------

_font_cache: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}


def _get_font(font_path: str, size: int) -> ImageFont.FreeTypeFont:
    """Return a cached FreeTypeFont object for (path, size), loading on first use."""
    key = (font_path, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(font_path, size)
    return _font_cache[key]


# ---------------------------------------------------------------------------
# Natural glyph dimensions
# ---------------------------------------------------------------------------

def glyph_natural_dims(char: str, font_path: str) -> Tuple[int, int]:
    """
    Return the natural (tight_width, tight_height) of a character when
    rendered at RENDER_SIZE points in the given font.

    The dimensions are measured after tight-cropping to the ink boundary,
    so they reflect the glyph's actual ink extent rather than the font's
    advance width.  Returns (0, 0) on any failure.

    Used by GPA to compute scale factors (run_width / natural_width) and
    by GCC to scale substitute characters to a fair comparison size.
    """
    try:
        font = _get_font(font_path, RENDER_SIZE)
        bb   = font.getbbox(char)
        cw   = max(40, bb[2] - bb[0] + 20)
        ch   = max(200, bb[3] + 20)
        c    = Image.new('L', (cw, ch), 255)
        ImageDraw.Draw(c).text((0, 0), char, fill=0, font=font)
        arr  = np.array(c)
        rr   = np.where((arr < 128).any(axis=1))[0]
        rc   = np.where((arr < 128).any(axis=0))[0]
        if not len(rr) or not len(rc):
            return 0, 0
        return int(rc[-1]) - int(rc[0]) + 1, int(rr[-1]) - int(rr[0]) + 1
    except Exception:
        return 0, 0


# ---------------------------------------------------------------------------
# Single-character renderer
# ---------------------------------------------------------------------------

def render_char(char:         str,
                font_path:    str,
                target_w:     int,
                target_h:     int,
                src_col_bin:  Optional[np.ndarray] = None,
                word_char_y0: Optional[int] = None,
                word_char_h:  Optional[int] = None,
                char_h_font:  Optional[int] = None,
                ) -> Optional[np.ndarray]:
    """
    Render one character, tight-crop, LANCZOS-scale to (target_w, char_h),
    and place it inside a boolean canvas of shape (target_h, target_w).

    Vertical positioning modes (applied in priority order)
    -------------------------------------------------------
    1. word_char_y0 + word_char_h   : fully shared position and height
       supplied by the caller (used when all characters in a word share
       the same vertical placement).

    2. src_col_bin provided:
       char_y0 is determined from the first ink row in the source column.
       char_h  is char_h_font if provided (preferred for GPA, where the
       height is derived from the global font scale factor); otherwise it
       is taken from the ink row extent of the source column.

    3. Neither: character fills the full target_h starting at row 0.

    The character width check (min_char_width_ratio, max_char_width_ratio
    from CFG) rejects renders where the natural glyph width is far outside
    the target width — this signals a wrong run assignment and the caller
    falls back to the NM method.

    Returns a boolean (target_h, target_w) array, or None if the character
    produces no ink, or the width ratio is outside the acceptable range.
    """
    from ocr_render_verify.config import CFG as _CFG
    try:
        font  = _get_font(font_path, RENDER_SIZE)
        bb    = font.getbbox(char)
        cw    = max(40, bb[2] - bb[0] + 20)
        ch    = max(200, bb[3] + 20)
        c     = Image.new('L', (cw, ch), 255)
        ImageDraw.Draw(c).text((0, 0), char, fill=0, font=font)
        arr   = np.array(c)
        rr    = np.where((arr < 128).any(axis=1))[0]
        rc    = np.where((arr < 128).any(axis=0))[0]
        if not len(rr) or not len(rc):
            return None
        tight = c.crop((rc[0], rr[0], rc[-1] + 1, rr[-1] + 1))

        # ── Mode 1 ───────────────────────────────────────────────────────
        if word_char_y0 is not None and word_char_h is not None:
            char_y0 = word_char_y0
            char_h  = word_char_h

        # ── Mode 2 ───────────────────────────────────────────────────────
        elif src_col_bin is not None and src_col_bin.size > 0:
            ink_rows = np.where(src_col_bin.any(axis=1))[0]
            char_y0  = int(ink_rows[0]) if len(ink_rows) else 0
            if char_h_font is not None:
                char_h = char_h_font
            else:
                char_h = max(1, (int(ink_rows[-1]) if len(ink_rows)
                                 else target_h - 1) - char_y0 + 1)

        # ── Mode 3 ───────────────────────────────────────────────────────
        else:
            char_y0 = 0
            char_h  = char_h_font if char_h_font is not None else target_h

        if target_w < 1 or char_h < 1:
            return None

        nat_w = max(1, round(tight.width * char_h / tight.height))
        ratio = target_w / nat_w
        if (ratio < _CFG.gpa.min_char_width_ratio
                or ratio > _CFG.gpa.max_char_width_ratio):
            return None

        scaled = tight.resize((target_w, char_h), Image.LANCZOS)
        glyph  = np.array(scaled) < 128

        canvas = np.zeros((target_h, target_w), dtype=bool)
        y_end  = min(char_y0 + char_h, target_h)
        canvas[char_y0:y_end, :] = glyph[:y_end - char_y0, :]
        return canvas

    except Exception:
        return None


# ---------------------------------------------------------------------------
# Word renderer
# ---------------------------------------------------------------------------

def render_word(word:             str,
                tgt_w:            int,
                tgt_h:            int,
                font_path:        str,
                render_threshold: int = 128) -> np.ndarray:
    """
    Render an entire word or text string into a boolean array of size
    (tgt_h, tgt_w).

    Algorithm
    ---------
    1. Render the string at RENDER_SIZE points in the given font.
    2. Tight-crop to the ink boundary.
    3. Scale to fit within (tgt_w, tgt_h) preserving aspect ratio.
       When the natural width at tgt_h is ≤ tgt_w, the scaled width is
       less than tgt_w and NM searches for the best x placement.
       When the natural width would exceed tgt_w, scale down to fit.
    4. Place the scaled render bottom-aligned (baseline at the foot of
       the canvas; any slack above is empty).

    Parameters
    ----------
    word             : text string to render.
    tgt_w, tgt_h     : target canvas dimensions in pixels.
    font_path        : path to a TTF font file.
    render_threshold : gray cutoff for binarising the LANCZOS-scaled result.

    Returns a boolean (tgt_h, tgt_w) array.
    """
    font      = _get_font(font_path, RENDER_SIZE)
    text_bbox = font.getbbox(word)
    canvas_w  = max(1200, text_bbox[2] - text_bbox[0] + 40)
    canvas    = Image.new('L', (canvas_w, 200), 255)
    ImageDraw.Draw(canvas).text((0, 0), word, fill=0, font=font)
    ren = np.array(canvas) < 128
    if not ren.any():
        return np.zeros((tgt_h, tgt_w), dtype=bool)
    rr = np.where(ren.any(axis=1))[0]
    rc = np.where(ren.any(axis=0))[0]
    tight = canvas.crop((rc[0], rr[0], rc[-1] + 1, rr[-1] + 1))

    nat_w, nat_h = tight.size
    scale  = min(tgt_w / nat_w, tgt_h / nat_h)
    rend_w = max(1, round(nat_w * scale))
    rend_h = max(1, round(nat_h * scale))

    scaled = tight.resize((rend_w, rend_h), Image.LANCZOS)
    glyph  = np.array(scaled) < render_threshold

    out   = np.zeros((tgt_h, tgt_w), dtype=bool)
    y_off = tgt_h - rend_h
    out[y_off:y_off + rend_h, :rend_w] = glyph
    return out
