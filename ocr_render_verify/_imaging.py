"""
_imaging.py
===========
Shared low-level imaging primitives for the ocr-render-verify library.

This module has no dependencies on any other ocr-render-verify module.
It contains only functions that work on NumPy arrays and PIL images.

Functions
---------
binarise            Convert grayscale array to boolean ink mask.
detect_background   Decide if a word crop has a dark background.
baseline_row        Find the text baseline row in a binary word crop.
cp                  Column profile — column-wise ink sum of a binary mask.
cp_runs             Find contiguous ink-positive column groups from a boolean 1D array.
rp                  Row profile — row-wise ink sum of a binary mask.
rgb_to_mask         Convert an RGB source image to a binary ink mask.

All callers import from here.  No module except this one should define
or copy any of these functions.
"""

from __future__ import annotations
from typing import List, Tuple

import numpy as np


# ---------------------------------------------------------------------------
# Binarisation
# ---------------------------------------------------------------------------

def binarise(gray: np.ndarray,
             dark_background: bool,
             threshold: int = 180) -> np.ndarray:
    """
    Convert a 2D grayscale array to a boolean ink mask.

    True  = ink pixel.
    False = background pixel.

    Parameters
    ----------
    gray            : 2D uint8 array, one value per pixel (0–255).
    dark_background : True when the document has dark paper and light ink
                      (inverted from normal).  Must always be passed
                      explicitly — never inferred from pixel statistics.
    threshold       : Gray-level cutoff.  Defaults to 180, matching the
                      library default in recon_config.yaml
                      (reconstruction.source_binarise_threshold).

    Rules
    -----
    dark_background = False  →  ink is dark: pixel < threshold  →  True
    dark_background = True   →  ink is light: pixel > (255 - threshold)  →  True
    """
    if gray.size == 0:
        return np.zeros_like(gray, dtype=bool)
    if dark_background:
        return (gray > (255 - threshold)).astype(bool)
    return (gray < threshold).astype(bool)


# ---------------------------------------------------------------------------
# Background detection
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

        mean < 128  →  dark background (light ink on dark paper)  →  True
        mean ≥ 128  →  light background (dark ink on light paper) →  False

    This is reliable because the pixels just outside the crop are, by
    construction, background pixels.  No binarisation is needed — the
    background colour is read directly from source pixels around the crop.

    Parameters
    ----------
    crop_gray   : grayscale array of the word crop itself (used for shape).
    sx0, sy0    : pixel coordinates of the top-left corner of the crop in
                  source_gray.
    source_gray : full-page grayscale array.
    page_w, page_h : page dimensions in pixels.

    Returns True if dark background.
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
        return False   # edge of page — default to light background

    mean_gray = float(np.concatenate([s.ravel() for s in samples]).mean())
    return mean_gray < 128


# ---------------------------------------------------------------------------
# Baseline detection
# ---------------------------------------------------------------------------

def baseline_row(bin_mask: np.ndarray,
                 density_threshold: float = 0.3) -> int:
    """
    Find the pixel row that is most likely the text baseline.

    Scans each row of a binary word crop and finds the lowest row whose
    ink sum exceeds density_threshold × max_row_ink.  This identifies the
    densest continuous horizontal band of ink — the text baseline.

    Parameters
    ----------
    bin_mask          : boolean 2D array, True = ink.
    density_threshold : fraction of the peak row ink above which a row is
                        considered dense.  Defaults to 0.3, matching the
                        library default (reconstruction.baseline_density_threshold).

    Returns the row index of the detected baseline, or last row on failure.
    """
    if bin_mask.size == 0 or bin_mask.shape[0] == 0:
        return 0
    row_ink = bin_mask.sum(axis=1).astype(float)
    if len(row_ink) == 0 or row_ink.max() == 0:
        return bin_mask.shape[0] - 1
    max_ink = row_ink.max()
    dense = np.where(row_ink > max_ink * density_threshold)[0]
    return int(dense[-1]) if len(dense) else bin_mask.shape[0] - 1


# ---------------------------------------------------------------------------
# cp — column profile (column-wise ink density)
# ---------------------------------------------------------------------------

def cp(mask: np.ndarray) -> np.ndarray:
    """
    Column profile: one float per column — the number of ink pixels in
    that column.  Peaks correspond to character strokes; valleys
    correspond to inter-character gaps.
    """
    return mask.sum(axis=0).astype(float)


def cp_runs(is_ink: np.ndarray) -> List[Tuple[int, int]]:
    """
    Find contiguous ink-positive column groups from a 1D boolean array.

    Parameters
    ----------
    is_ink : 1D boolean array — True where a column passes the ink threshold
             (produced by comparing cp() output against a threshold).

    Returns a list of (start_col, end_col) tuples, inclusive, one per
    contiguous group of True values.  Order is left-to-right.

    Example
    -------
    is_ink = [F, T, T, F, T, F]  →  [(1, 2), (4, 4)]
    """
    runs: List[Tuple[int, int]] = []
    in_run = False
    start = 0
    for i, ink in enumerate(is_ink):
        if ink and not in_run:
            start = i
            in_run = True
        elif not ink and in_run:
            runs.append((start, i - 1))
            in_run = False
    if in_run:
        runs.append((start, len(is_ink) - 1))
    return runs


# ---------------------------------------------------------------------------
# rp — row profile (row-wise ink density)
# ---------------------------------------------------------------------------

def rp(mask: np.ndarray) -> np.ndarray:
    """
    Row profile: one float per row — the number of ink pixels in that row.
    Captures the top-to-bottom ink distribution across the word.
    The Pearson r between source rp and reconstruction rp is a promising
    winner-selection metric: GPA's per-column ink anchoring gives it
    excellent rp agreement with the source, while NMw's fixed
    bottom-alignment loses per-row structure.
    """
    return mask.sum(axis=1).astype(float)


# ---------------------------------------------------------------------------
# Full-image binarisation
# ---------------------------------------------------------------------------

def rgb_to_mask(rgb_arr: np.ndarray,
                dark_bg_mask: Optional[np.ndarray] = None,
                threshold: int = 180) -> np.ndarray:
    """
    Convert an RGB (H×W×3) or grayscale (H×W) image array to a binary ink mask.

    This is the page-level binarisation function — the counterpart to
    binarise() which operates on a single crop with a single known polarity.
    rgb_to_mask handles pages or crops where different regions may have
    different background polarities (light-on-dark vs dark-on-light).

    Parameters
    ----------
    rgb_arr      : (H, W, 3) uint8 RGB array, or (H, W) uint8 grayscale array.
    dark_bg_mask : (H, W) bool array, True where the background is dark
                   (light ink on dark paper).  If None, all regions are
                   assumed to have a light background (dark ink on light paper).
    threshold    : binarisation threshold applied to the grayscale value.
                   Default 180 matches the library configuration default
                   (recon_config.yaml: metrics.source_mask_threshold).

    Returns
    -------
    Boolean (H, W) array where True = ink pixel, False = background pixel.
    """
    if rgb_arr.ndim == 3:
        gray = np.mean(rgb_arr, axis=2).astype(np.uint8)
    else:
        gray = rgb_arr.astype(np.uint8)

    # Start with light-background polarity for all pixels
    mask = binarise(gray, dark_background=False, threshold=threshold)

    # Overwrite dark-background regions with inverted polarity
    if dark_bg_mask is not None and dark_bg_mask.any():
        mask[dark_bg_mask] = gray[dark_bg_mask] > (255 - threshold)

    return mask
