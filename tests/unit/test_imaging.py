"""
tests/unit/test_imaging.py
===========================
Stage 4 — Unit tests for ocr_render_verify/_imaging.py.

Tests every function with synthetic numpy arrays.
No font files, no documents, no OCR engines required.
Each test exercises one specific behaviour and has a clear expected outcome.
"""

import numpy as np
import pytest

# ============================================================================
# binarise
# ============================================================================

class TestBinarise:

    def test_light_bg_dark_ink_below_threshold(self):
        """Pixels strictly below threshold are ink on light background."""
        from ocr_render_verify._imaging import binarise
        gray   = np.array([[10, 100, 179, 180, 255]], dtype=np.uint8)
        result = binarise(gray, dark_background=False, threshold=180)
        assert result[0, 0] == True   # 10  < 180
        assert result[0, 1] == True   # 100 < 180
        assert result[0, 2] == True   # 179 < 180
        assert result[0, 3] == False  # 180 NOT < 180  (strict less-than)
        assert result[0, 4] == False  # 255 NOT < 180

    def test_dark_bg_light_ink_above_inverse_threshold(self):
        """Pixels strictly above (255-threshold) are ink on dark background."""
        from ocr_render_verify._imaging import binarise
        # threshold=180 → 255-180=75 → ink if > 75
        gray   = np.array([[0, 50, 75, 76, 200]], dtype=np.uint8)
        result = binarise(gray, dark_background=True, threshold=180)
        assert result[0, 0] == False  # 0   NOT > 75
        assert result[0, 1] == False  # 50  NOT > 75
        assert result[0, 2] == False  # 75  NOT > 75  (strict greater-than)
        assert result[0, 3] == True   # 76  > 75
        assert result[0, 4] == True   # 200 > 75

    def test_all_ink_light_background(self):
        from ocr_render_verify._imaging import binarise
        gray = np.zeros((5, 5), dtype=np.uint8)   # all zero (very dark)
        assert binarise(gray, dark_background=False).all()

    def test_all_background_light(self):
        from ocr_render_verify._imaging import binarise
        gray = np.full((5, 5), 255, dtype=np.uint8)
        assert not binarise(gray, dark_background=False).any()

    def test_all_ink_dark_background(self):
        from ocr_render_verify._imaging import binarise
        gray = np.full((5, 5), 255, dtype=np.uint8)  # very light = ink on dark bg
        assert binarise(gray, dark_background=True).all()

    def test_all_background_dark(self):
        from ocr_render_verify._imaging import binarise
        gray = np.zeros((5, 5), dtype=np.uint8)      # very dark = bg on dark bg
        assert not binarise(gray, dark_background=True).any()

    def test_returns_bool_dtype(self):
        from ocr_render_verify._imaging import binarise
        gray   = np.array([[100, 200]], dtype=np.uint8)
        result = binarise(gray, dark_background=False)
        assert result.dtype == bool

    def test_output_shape_matches_input(self):
        from ocr_render_verify._imaging import binarise
        gray   = np.zeros((7, 13), dtype=np.uint8)
        result = binarise(gray, dark_background=False)
        assert result.shape == (7, 13)

    def test_empty_array_returns_empty_bool(self):
        from ocr_render_verify._imaging import binarise
        gray   = np.zeros((0, 5), dtype=np.uint8)
        result = binarise(gray, dark_background=False)
        assert result.shape == (0, 5)
        assert result.dtype == bool

    def test_default_threshold_is_180(self):
        from ocr_render_verify._imaging import binarise
        gray   = np.array([[179, 180]], dtype=np.uint8)
        result = binarise(gray, dark_background=False)
        assert result[0, 0] == True   # 179 < 180
        assert result[0, 1] == False  # 180 not < 180

    def test_custom_threshold(self):
        from ocr_render_verify._imaging import binarise
        gray   = np.array([[100, 150, 200]], dtype=np.uint8)
        result = binarise(gray, dark_background=False, threshold=150)
        assert result[0, 0] == True   # 100 < 150
        assert result[0, 1] == False  # 150 not < 150
        assert result[0, 2] == False  # 200 not < 150


# ============================================================================
# detect_background
# ============================================================================

class TestDetectBackground:

    def _make_page(self, h, w, fill):
        return np.full((h, w), fill, dtype=np.uint8)

    def test_light_background_returns_false(self):
        """White border pixels → light background → False."""
        from ocr_render_verify._imaging import detect_background
        src = self._make_page(50, 50, 255)
        crop = src[10:20, 10:20]
        assert detect_background(crop, 10, 10, src, 50, 50) == False

    def test_dark_background_returns_true(self):
        """Dark border pixels (mean < 128) → dark background → True."""
        from ocr_render_verify._imaging import detect_background
        src  = self._make_page(50, 50, 10)
        crop = src[10:20, 10:20]
        assert detect_background(crop, 10, 10, src, 50, 50) == True

    def test_boundary_mean_exactly_128_is_light(self):
        """Mean exactly 128 is NOT < 128 → light background → False."""
        from ocr_render_verify._imaging import detect_background
        src  = self._make_page(20, 20, 128)
        crop = src[5:10, 5:10]
        assert detect_background(crop, 5, 5, src, 20, 20) == False

    def test_boundary_mean_127_is_dark(self):
        """Mean 127 < 128 → dark background → True."""
        from ocr_render_verify._imaging import detect_background
        src  = self._make_page(20, 20, 127)
        crop = src[5:10, 5:10]
        assert detect_background(crop, 5, 5, src, 20, 20) == True

    def test_at_top_left_corner(self):
        """Corner crop: top and left borders absent — still works."""
        from ocr_render_verify._imaging import detect_background
        src  = self._make_page(30, 30, 255)
        crop = src[0:5, 0:5]
        # Right and bottom borders are white → light background
        assert detect_background(crop, 0, 0, src, 30, 30) == False

    def test_at_bottom_right_corner(self):
        """Bottom-right corner: bottom and right borders absent."""
        from ocr_render_verify._imaging import detect_background
        src  = self._make_page(30, 30, 10)
        crop = src[25:30, 25:30]
        # Left and top borders are dark → dark background
        assert detect_background(crop, 25, 25, src, 30, 30) == True

    def test_crop_fills_entire_page_returns_false(self):
        """When crop occupies the full page, no border pixels exist → False."""
        from ocr_render_verify._imaging import detect_background
        src  = self._make_page(10, 10, 0)  # dark page
        crop = src[0:10, 0:10]
        # All four borders are absent → default light background
        assert detect_background(crop, 0, 0, src, 10, 10) == False

    def test_top_edge_only_three_borders(self):
        """Crop at top: no top border, but other three still sample correctly."""
        from ocr_render_verify._imaging import detect_background
        src      = self._make_page(30, 30, 200)
        src[0, :] = 200   # top row also 200 (irrelevant, no top border sample)
        crop     = src[0:5, 5:20]
        assert detect_background(crop, 5, 0, src, 30, 30) == False


# ============================================================================
# baseline_row
# ============================================================================

class TestBaselineRow:

    def test_single_ink_row_returned(self):
        """One row with all ink — returned as baseline."""
        from ocr_render_verify._imaging import baseline_row
        mask = np.zeros((5, 10), dtype=bool)
        mask[2, :] = True
        assert baseline_row(mask) == 2

    def test_returns_last_dense_row(self):
        """Returns the LAST row that exceeds density_threshold × max ink."""
        from ocr_render_verify._imaging import baseline_row
        mask = np.zeros((5, 10), dtype=bool)
        mask[1, :4]  = True   # 4 ink pixels
        mask[3, :]   = True   # 10 ink pixels (max)
        mask[4, :8]  = True   # 8 ink pixels — also > 3 (30% of 10)
        # dense rows: 1(4>3✓), 3(10>3✓), 4(8>3✓) → last = 4
        assert baseline_row(mask) == 4

    def test_no_ink_returns_last_row(self):
        """All-background mask → returns last row index."""
        from ocr_render_verify._imaging import baseline_row
        mask   = np.zeros((6, 8), dtype=bool)
        result = baseline_row(mask)
        assert result == 5   # shape[0] - 1

    def test_empty_mask_returns_zero(self):
        """Zero-height mask → returns 0 (no rows to inspect)."""
        from ocr_render_verify._imaging import baseline_row
        mask   = np.zeros((0, 8), dtype=bool)
        assert baseline_row(mask) == 0

    def test_single_row(self):
        """One-row mask with ink → returns 0."""
        from ocr_render_verify._imaging import baseline_row
        mask = np.array([[True, True, False, True]], dtype=bool)
        assert baseline_row(mask) == 0

    def test_returns_int(self):
        from ocr_render_verify._imaging import baseline_row
        mask   = np.ones((4, 4), dtype=bool)
        result = baseline_row(mask)
        assert isinstance(result, (int, np.integer))

    def test_custom_density_threshold(self):
        """Higher density_threshold means fewer rows qualify."""
        from ocr_render_verify._imaging import baseline_row
        mask = np.zeros((4, 10), dtype=bool)
        mask[0, :2] = True   # 2 ink pixels
        mask[3, :]  = True   # 10 ink pixels (max)
        # density_threshold=0.5: dense if row_ink > 10*0.5=5
        # row 0: 2 > 5 → NO; row 3: 10 > 5 → YES → returns 3
        assert baseline_row(mask, density_threshold=0.5) == 3
        # density_threshold=0.1: dense if row_ink > 10*0.1=1
        # row 0: 2 > 1 → YES; row 3: 10 > 1 → YES → returns 3
        assert baseline_row(mask, density_threshold=0.1) == 3


# ============================================================================
# cp (column profile)
# ============================================================================

class TestCp:

    def test_known_column_sums(self):
        from ocr_render_verify._imaging import cp
        mask = np.zeros((3, 4), dtype=bool)
        mask[:, 0] = True    # col 0: 3 ink pixels
        mask[0, 2] = True    # col 2: 1 ink pixel
        result = cp(mask)
        assert result.shape == (4,)
        assert result[0] == 3.0
        assert result[1] == 0.0
        assert result[2] == 1.0
        assert result[3] == 0.0

    def test_empty_mask_returns_zeros(self):
        from ocr_render_verify._imaging import cp
        mask   = np.zeros((0, 5), dtype=bool)
        result = cp(mask)
        assert result.shape == (5,)
        assert not result.any()

    def test_single_column(self):
        from ocr_render_verify._imaging import cp
        mask   = np.array([[True], [False], [True]], dtype=bool)
        result = cp(mask)
        assert result.shape == (1,)
        assert result[0] == 2.0

    def test_all_ink(self):
        from ocr_render_verify._imaging import cp
        mask   = np.ones((4, 3), dtype=bool)
        result = cp(mask)
        assert np.array_equal(result, [4.0, 4.0, 4.0])

    def test_returns_float(self):
        from ocr_render_verify._imaging import cp
        mask   = np.ones((2, 2), dtype=bool)
        result = cp(mask)
        assert result.dtype.kind == 'f'

    def test_output_length_equals_width(self):
        from ocr_render_verify._imaging import cp
        mask   = np.zeros((6, 9), dtype=bool)
        result = cp(mask)
        assert len(result) == 9


# ============================================================================
# cp_runs
# ============================================================================

class TestCpRuns:

    def test_no_runs(self):
        from ocr_render_verify._imaging import cp_runs
        assert cp_runs(np.array([False, False, False])) == []

    def test_single_run_middle(self):
        from ocr_render_verify._imaging import cp_runs
        is_ink = np.array([False, True, True, True, False])
        runs   = cp_runs(is_ink)
        assert runs == [(1, 3)]

    def test_single_run_entire_array(self):
        from ocr_render_verify._imaging import cp_runs
        is_ink = np.array([True, True, True])
        assert cp_runs(is_ink) == [(0, 2)]

    def test_single_pixel_run(self):
        from ocr_render_verify._imaging import cp_runs
        is_ink = np.array([False, True, False])
        assert cp_runs(is_ink) == [(1, 1)]

    def test_two_runs(self):
        from ocr_render_verify._imaging import cp_runs
        is_ink = np.array([True, True, False, True])
        runs   = cp_runs(is_ink)
        assert len(runs) == 2
        assert runs[0] == (0, 1)
        assert runs[1] == (3, 3)

    def test_three_runs(self):
        from ocr_render_verify._imaging import cp_runs
        is_ink = np.array([True, False, True, True, False, True])
        runs   = cp_runs(is_ink)
        assert len(runs) == 3
        assert runs[0] == (0, 0)
        assert runs[1] == (2, 3)
        assert runs[2] == (5, 5)

    def test_run_at_start(self):
        from ocr_render_verify._imaging import cp_runs
        is_ink = np.array([True, True, False, False])
        runs   = cp_runs(is_ink)
        assert runs == [(0, 1)]

    def test_run_at_end(self):
        from ocr_render_verify._imaging import cp_runs
        is_ink = np.array([False, False, True, True])
        runs   = cp_runs(is_ink)
        assert runs == [(2, 3)]

    def test_single_pixel_gap_produces_two_runs(self):
        """A gap of exactly one False column splits two runs."""
        from ocr_render_verify._imaging import cp_runs
        is_ink = np.array([True, False, True])
        runs   = cp_runs(is_ink)
        assert len(runs) == 2
        assert runs == [(0, 0), (2, 2)]

    def test_empty_input(self):
        from ocr_render_verify._imaging import cp_runs
        assert cp_runs(np.array([], dtype=bool)) == []

    def test_runs_are_inclusive(self):
        """End index is inclusive, not exclusive."""
        from ocr_render_verify._imaging import cp_runs
        is_ink = np.array([False, True, True, True, False])
        runs   = cp_runs(is_ink)
        start, end = runs[0]
        assert is_ink[start] == True
        assert is_ink[end]   == True
        assert (end + 1 >= len(is_ink)) or (is_ink[end + 1] == False)


# ============================================================================
# rp (row profile)
# ============================================================================

class TestRp:

    def test_known_row_sums(self):
        from ocr_render_verify._imaging import rp
        mask = np.zeros((3, 4), dtype=bool)
        mask[0, :] = True    # row 0: 4 ink pixels
        mask[2, 1] = True    # row 2: 1 ink pixel
        result = rp(mask)
        assert result.shape == (3,)
        assert result[0] == 4.0
        assert result[1] == 0.0
        assert result[2] == 1.0

    def test_single_row(self):
        from ocr_render_verify._imaging import rp
        mask   = np.array([[True, False, True, True]], dtype=bool)
        result = rp(mask)
        assert result.shape == (1,)
        assert result[0] == 3.0

    def test_all_zeros(self):
        from ocr_render_verify._imaging import rp
        mask   = np.zeros((4, 6), dtype=bool)
        result = rp(mask)
        assert result.shape == (4,)
        assert not result.any()

    def test_output_length_equals_height(self):
        from ocr_render_verify._imaging import rp
        mask   = np.zeros((7, 3), dtype=bool)
        result = rp(mask)
        assert len(result) == 7

    def test_returns_float(self):
        from ocr_render_verify._imaging import rp
        mask   = np.ones((3, 3), dtype=bool)
        result = rp(mask)
        assert result.dtype.kind == 'f'

    def test_symmetric_with_cp_on_transposed(self):
        """rp(mask) == cp(mask.T) for any mask."""
        from ocr_render_verify._imaging import rp, cp
        rng  = np.random.default_rng(42)
        mask = rng.integers(0, 2, size=(6, 8)).astype(bool)
        assert np.array_equal(rp(mask), cp(mask.T))


# ============================================================================
# rgb_to_mask
# ============================================================================

class TestRgbToMask:

    def test_light_background_dark_ink(self):
        """White page with dark pixel → that pixel is ink."""
        from ocr_render_verify._imaging import rgb_to_mask
        rgb          = np.full((5, 5, 3), 255, dtype=np.uint8)
        rgb[2, 2, :] = 10
        result       = rgb_to_mask(rgb)
        assert result[2, 2] == True
        assert result[0, 0] == False

    def test_result_matches_binarise(self):
        """Without dark_bg_mask, rgb_to_mask == binarise on grayscale mean."""
        from ocr_render_verify._imaging import rgb_to_mask, binarise
        rgb    = np.random.default_rng(7).integers(0, 256, (4, 6, 3), dtype=np.uint8)
        gray   = np.mean(rgb, axis=2).astype(np.uint8)
        assert np.array_equal(rgb_to_mask(rgb), binarise(gray, False))

    def test_mixed_polarity_regions(self):
        """Top half light bg, bottom half dark bg — both handled correctly."""
        from ocr_render_verify._imaging import rgb_to_mask
        rgb            = np.zeros((10, 10, 3), dtype=np.uint8)
        rgb[:5, :]     = 200   # light background (not ink on light bg)
        rgb[:5, 3:5]   = 10    # dark ink on light background
        rgb[5:, :]     = 20    # dark background (not ink on dark bg)
        rgb[5:, 6:8]   = 200   # light ink on dark background

        dark_bg        = np.zeros((10, 10), dtype=bool)
        dark_bg[5:, :] = True

        result = rgb_to_mask(rgb, dark_bg_mask=dark_bg)

        assert result[2, 3]  == True    # dark ink on light bg → ink
        assert result[2, 0]  == False   # light background     → not ink
        assert result[7, 6]  == True    # light ink on dark bg → ink
        assert result[7, 0]  == False   # dark background      → not ink

    def test_grayscale_2d_input(self):
        """Accepts a 2D (H×W) grayscale array as well as 3D RGB."""
        from ocr_render_verify._imaging import rgb_to_mask, binarise
        gray = np.random.default_rng(99).integers(0, 256, (5, 8), dtype=np.uint8)
        assert np.array_equal(rgb_to_mask(gray), binarise(gray, False))

    def test_all_dark_background_mask(self):
        """All pixels treated as dark background → light = ink."""
        from ocr_render_verify._imaging import rgb_to_mask
        rgb     = np.full((4, 4, 3), 200, dtype=np.uint8)  # all light
        dark_bg = np.ones((4, 4), dtype=bool)
        result  = rgb_to_mask(rgb, dark_bg_mask=dark_bg)
        # 200 > (255-180)=75 → ink
        assert result.all()

    def test_output_shape_and_dtype(self):
        from ocr_render_verify._imaging import rgb_to_mask
        rgb    = np.zeros((6, 8, 3), dtype=np.uint8)
        result = rgb_to_mask(rgb)
        assert result.shape == (6, 8)
        assert result.dtype == bool

    def test_empty_dark_bg_mask_equivalent_to_none(self):
        """An all-False dark_bg_mask gives the same result as mask=None."""
        from ocr_render_verify._imaging import rgb_to_mask
        rgb     = np.random.default_rng(5).integers(0, 256, (5, 5, 3), dtype=np.uint8)
        empty   = np.zeros((5, 5), dtype=bool)
        assert np.array_equal(rgb_to_mask(rgb, None), rgb_to_mask(rgb, empty))
