"""
tests/unit/test_rendering.py
==============================
Stage 4 — Unit tests for ocr_render_verify/_rendering.py.

Tests RENDER_SIZE, glyph_natural_dims, render_char, and render_word.
Requires the bundled fonts (uses bundled_font_path and all_font_paths
fixtures from conftest.py).
"""

import numpy as np
import pytest


# ============================================================================
# RENDER_SIZE
# ============================================================================

class TestRenderSize:

    def test_render_size_equals_69(self):
        from ocr_render_verify._rendering import RENDER_SIZE
        assert RENDER_SIZE == 69, (
            f"RENDER_SIZE changed to {RENDER_SIZE}. "
            "This invalidates all stored baselines — see decisions.md D-012."
        )

    def test_render_size_is_int(self):
        from ocr_render_verify._rendering import RENDER_SIZE
        assert isinstance(RENDER_SIZE, int)


# ============================================================================
# glyph_natural_dims
# ============================================================================

class TestGlyphNaturalDims:

    def test_positive_dims_for_letter(self, bundled_font_path):
        from ocr_render_verify._rendering import glyph_natural_dims
        w, h = glyph_natural_dims('A', bundled_font_path)
        assert w > 0 and h > 0

    def test_all_20_fonts_return_nonzero_for_A(self, all_font_paths):
        from ocr_render_verify._rendering import glyph_natural_dims
        import os
        failures = [os.path.basename(p) for p in all_font_paths
                    if glyph_natural_dims('A', p) == (0, 0)]
        assert not failures, f"Fonts returned (0,0) for 'A': {failures}"

    def test_all_20_fonts_return_nonzero_for_G(self, all_font_paths):
        from ocr_render_verify._rendering import glyph_natural_dims
        import os
        failures = [os.path.basename(p) for p in all_font_paths
                    if glyph_natural_dims('G', p) == (0, 0)]
        assert not failures, f"Fonts returned (0,0) for 'G': {failures}"

    def test_invalid_font_returns_zero(self):
        from ocr_render_verify._rendering import glyph_natural_dims
        assert glyph_natural_dims('A', '/nonexistent/font.ttf') == (0, 0)

    def test_m_wider_than_i(self, bundled_font_path):
        """M is wider than I in DejaVuSans (proportional font)."""
        from ocr_render_verify._rendering import glyph_natural_dims
        w_I, _ = glyph_natural_dims('I', bundled_font_path)
        w_M, _ = glyph_natural_dims('M', bundled_font_path)
        assert w_M > w_I

    def test_g_and_c_similar_width(self, bundled_font_path):
        """G and C are confusable — their widths should be within 50% of each other."""
        from ocr_render_verify._rendering import glyph_natural_dims
        w_G, _ = glyph_natural_dims('G', bundled_font_path)
        w_C, _ = glyph_natural_dims('C', bundled_font_path)
        ratio  = max(w_G, w_C) / min(w_G, w_C)
        assert ratio < 1.5

    def test_returns_two_ints(self, bundled_font_path):
        from ocr_render_verify._rendering import glyph_natural_dims
        result = glyph_natural_dims('X', bundled_font_path)
        assert len(result) == 2
        assert all(isinstance(v, int) for v in result)

    def test_digits_return_valid_dims(self, bundled_font_path):
        from ocr_render_verify._rendering import glyph_natural_dims
        for char in '0123456789':
            w, h = glyph_natural_dims(char, bundled_font_path)
            assert w > 0 and h > 0, f"Digit '{char}' returned ({w},{h})"

    def test_pharmaceutical_special_chars(self, bundled_font_path):
        from ocr_render_verify._rendering import glyph_natural_dims
        for char in ['.', ',', ':', ';', '-']:
            w, h = glyph_natural_dims(char, bundled_font_path)
            assert w > 0 and h > 0, f"Char '{char}' returned ({w},{h})"


# ============================================================================
# render_char
# ============================================================================

class TestRenderChar:

    TARGET_H = 30   # standard target height used across all render_char tests

    def _valid_tw(self, char, font_path, target_h=None):
        """
        Return target_w that passes render_char's width ratio check.

        render_char computes its internal nat_w as:
            round(tight_width_at_69pt * char_h / tight_height_at_69pt)
        where char_h == target_h in Mode 3.

        Using target_w == this value gives ratio == 1.0, always within bounds.
        """
        from ocr_render_verify._rendering import glyph_natural_dims
        if target_h is None:
            target_h = self.TARGET_H
        nat_w, nat_h = glyph_natural_dims(char, font_path)
        return max(1, round(nat_w * target_h / nat_h))

    def test_returns_bool_array(self, bundled_font_path):
        from ocr_render_verify._rendering import render_char
        tw = self._valid_tw('A', bundled_font_path)
        result = render_char('A', bundled_font_path, tw, 30)
        assert result is not None
        assert result.dtype == bool

    def test_output_shape(self, bundled_font_path):
        from ocr_render_verify._rendering import render_char
        tw = self._valid_tw('A', bundled_font_path)
        th = 28
        result = render_char('A', bundled_font_path, tw, th)
        assert result is not None
        assert result.shape == (th, tw)

    def test_has_ink(self, bundled_font_path):
        from ocr_render_verify._rendering import render_char
        tw = self._valid_tw('G', bundled_font_path)
        result = render_char('G', bundled_font_path, tw, 30)
        assert result is not None
        assert result.any()

    def test_invalid_font_returns_none(self):
        from ocr_render_verify._rendering import render_char
        assert render_char('A', '/bad/font.ttf', 20, 25) is None

    def test_mode3_no_positioning_args(self, bundled_font_path):
        """Mode 3: no src_col_bin, no word_char args — fills from row 0."""
        from ocr_render_verify._rendering import render_char
        tw = self._valid_tw('A', bundled_font_path)
        result = render_char('A', bundled_font_path, tw, 30)
        assert result is not None
        assert result.shape == (30, tw)
        assert result.any()

    def test_mode2_src_col_bin_positions_character(self, bundled_font_path):
        """Mode 2: character y-position derives from first ink row in src_col_bin."""
        from ocr_render_verify._rendering import render_char, glyph_natural_dims
        nat_w, nat_h = glyph_natural_dims('C', bundled_font_path)
        th = 35
        src_col_bin = np.zeros((th, nat_w), dtype=bool)
        src_col_bin[10:25, :] = True   # ink in rows 10..24

        result = render_char('C', bundled_font_path, nat_w, th,
                              src_col_bin=src_col_bin, char_h_font=nat_h)
        assert result is not None
        assert result.shape == (th, nat_w)
        ink_rows = np.where(result.any(axis=1))[0]
        assert len(ink_rows) > 0
        # Character should start at or near row 10, not row 0
        assert ink_rows[0] >= 8

    def test_mode1_explicit_y0_and_h(self, bundled_font_path):
        """Mode 1: explicit word_char_y0 and word_char_h control placement."""
        from ocr_render_verify._rendering import render_char
        char_y0, char_h, th = 15, 18, 40
        tw = self._valid_tw('A', bundled_font_path, target_h=char_h)

        result = render_char('A', bundled_font_path, tw, th,
                              word_char_y0=char_y0, word_char_h=char_h)
        assert result is not None
        assert result.shape == (th, tw)
        # No ink should appear before char_y0
        assert not result[:char_y0, :].any(), \
            f"Ink found before char_y0={char_y0}"

    def test_ratio_too_large_returns_none(self, bundled_font_path):
        """target_w >> natural_w (ratio > max_char_width_ratio=1.5) → None."""
        from ocr_render_verify._rendering import render_char
        # scaled_nat_w at target_h=30 ≈ a few pixels; multiply by 10 → ratio >> 1.5
        tw_valid = self._valid_tw('I', bundled_font_path)
        assert render_char('I', bundled_font_path, tw_valid * 10, 30) is None

    def test_ratio_too_small_returns_none(self, bundled_font_path):
        """target_w << natural_w (ratio < min_char_width_ratio=0.5) → None."""
        from ocr_render_verify._rendering import render_char
        # use target_w = 1 which will be far below any valid natural width
        assert render_char('M', bundled_font_path, 1, 30) is None

    def test_gcc_pair_g_and_c_both_render(self, bundled_font_path):
        """G and C must both render — GCC votes require both to succeed."""
        from ocr_render_verify._rendering import render_char
        for char in ('G', 'C'):
            tw = self._valid_tw(char, bundled_font_path, target_h=25)
            result = render_char(char, bundled_font_path, tw, 25)
            assert result is not None and result.any(), \
                f"render_char failed or produced no ink for '{char}'"


# ============================================================================
# render_word
# ============================================================================

class TestRenderWord:

    def test_returns_bool_array(self, bundled_font_path):
        from ocr_render_verify._rendering import render_word
        result = render_word('Hello', 100, 25, bundled_font_path, 128)
        assert isinstance(result, np.ndarray)
        assert result.dtype == bool

    def test_output_shape(self, bundled_font_path):
        from ocr_render_verify._rendering import render_word
        result = render_word('HELLO', 120, 22, bundled_font_path, 128)
        assert result.shape == (22, 120)

    def test_has_ink(self, bundled_font_path):
        from ocr_render_verify._rendering import render_word
        assert render_word('LLC', 80, 20, bundled_font_path, 128).any()

    def test_empty_string_returns_zero_canvas(self, bundled_font_path):
        from ocr_render_verify._rendering import render_word
        result = render_word('', 40, 15, bundled_font_path, 128)
        assert result.shape == (15, 40)
        assert not result.any()

    def test_single_character(self, bundled_font_path):
        from ocr_render_verify._rendering import render_word
        result = render_word('A', 20, 20, bundled_font_path, 128)
        assert result.shape == (20, 20)
        assert result.any()

    def test_llg_and_llc_canonical_test_case(self, bundled_font_path):
        """LLG and LLC (the GCC canonical case) must both render with ink."""
        from ocr_render_verify._rendering import render_word
        for word in ('LLG', 'LLC'):
            result = render_word(word, 40, 18, bundled_font_path, 128)
            assert result.any(), f"No ink for '{word}'"

    def test_pharmaceutical_strings(self, bundled_font_path):
        from ocr_render_verify._rendering import render_word
        for word in ['121\u00b0C', '25.0', 'kGy', 'USP', '<88>', 'EMA/410/01.']:
            result = render_word(word, 80, 18, bundled_font_path, 128)
            assert result.shape == (18, 80), f"Wrong shape for '{word}'"

    def test_long_word_fits_canvas(self, bundled_font_path):
        """A very long word is scaled down — canvas dimensions always match."""
        from ocr_render_verify._rendering import render_word
        result = render_word('Pharmacopoeia', 60, 15, bundled_font_path, 128)
        assert result.shape == (15, 60)

    def test_all_20_fonts_produce_ink(self, all_font_paths):
        from ocr_render_verify._rendering import render_word
        import os
        failures = [os.path.basename(p) for p in all_font_paths
                    if not render_word('TEST', 60, 18, p, 128).any()]
        assert not failures, f"Fonts produced no ink: {failures}"

    def test_higher_threshold_more_ink(self, bundled_font_path):
        """threshold 200 (looser) accepts more pixels as ink than threshold 50 (strict)."""
        from ocr_render_verify._rendering import render_word
        loose  = render_word('M', 30, 20, bundled_font_path, 200)
        strict = render_word('M', 30, 20, bundled_font_path, 50)
        assert loose.sum() >= strict.sum()
