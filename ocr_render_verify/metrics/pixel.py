"""
metrics.py
==========
IoU triple computation at page, region, and word level.

All functions return IouTriple(iou, red_fraction, blue_fraction).
red_fraction  = missed pixels / source ink pixels
blue_fraction = extra pixels  / recon ink pixels

Polarity-aware: dark-background regions are detected automatically
and the source mask is inverted so white text = ink in those regions.

Also provides cp and rp (InkProfiles): 1-D projections
of the binary ink mask along each axis, available at word, line, region,
or page granularity.
"""

from __future__ import annotations
from typing import Dict, List, NamedTuple, Optional
import numpy as np
from ocr_render_verify._imaging import rgb_to_mask

from ocr_render_verify.types import IouTriple, ZERO_IOU, WordResult, RegionResult, TextUnit
from ocr_render_verify.config import CFG


# ---------------------------------------------------------------------------
# Binary mask helpers
# ---------------------------------------------------------------------------



def _iou_triple(src_mask: np.ndarray,
                rec_mask: np.ndarray) -> IouTriple:
    """Compute IouTriple from two binary masks."""
    src = src_mask.astype(bool)
    rec = rec_mask.astype(bool)

    inter = int((src & rec).sum())
    union = int((src | rec).sum())
    red   = int((src & ~rec).sum())   # source only  (deficit pixels)
    blue  = int((~src & rec).sum())   # recon only   (surplus pixels)

    iou           = inter / union         if union      > 0 else 0.0
    surplus       = blue  / union         if union      > 0 else 0.0
    deficit       = red   / union         if union      > 0 else 0.0
    red_fraction  = red   / int(src.sum()) if src.sum() > 0 else 0.0
    blue_fraction = blue  / int(rec.sum()) if rec.sum() > 0 else 0.0

    return IouTriple(
        iou=round(iou, 6),
        surplus=round(surplus, 6),
        deficit=round(deficit, 6),
        red_fraction=round(red_fraction, 6),
        blue_fraction=round(blue_fraction, 6),
    )


# ---------------------------------------------------------------------------
# Page-level
# ---------------------------------------------------------------------------

def page_iou(source_arr: np.ndarray,
             recon_mask: np.ndarray,
             dark_bg_mask: Optional[np.ndarray] = None) -> IouTriple:
    """
    Compute full-page IoU triple.
    """
    src_mask = rgb_to_mask(source_arr, dark_bg_mask)
    return _iou_triple(src_mask, recon_mask)


# ---------------------------------------------------------------------------
# Region-level
# ---------------------------------------------------------------------------

def region_iou(source_arr:  np.ndarray,
               recon_mask:  np.ndarray,
               bbox_norm:   List[float],
               dark_bg_mask: Optional[np.ndarray] = None) -> IouTriple:
    """
    Compute IoU triple for a single region bbox.
    """
    H, W = source_arr.shape[:2]
    x0 = round(bbox_norm[0] * W); y0 = round(bbox_norm[1] * H)
    x1 = round(bbox_norm[2] * W); y1 = round(bbox_norm[3] * H)
    x0=max(0,x0); y0=max(0,y0); x1=min(W,x1); y1=min(H,y1)
    if x1<=x0 or y1<=y0:
        return ZERO_IOU

    src_crop  = source_arr[y0:y1, x0:x1]
    rec_crop  = recon_mask[y0:y1, x0:x1]
    dbg_crop  = dark_bg_mask[y0:y1, x0:x1] if dark_bg_mask is not None else None
    src_mask  = rgb_to_mask(src_crop, dbg_crop)
    return _iou_triple(src_mask, rec_crop)


def compute_region_metrics(source_arr:   np.ndarray,
                           recon_mask:   np.ndarray,
                           regions_dict: Dict[str, List[float]],
                           dark_bg_mask: Optional[np.ndarray] = None
                           ) -> Dict[str, RegionResult]:
    """
    Compute IoU triple for every named region.
    Returns dict: region_name → RegionResult (words filled later).
    """
    results = {}
    for name, bbox_norm in regions_dict.items():
        iou = region_iou(source_arr, recon_mask, bbox_norm, dark_bg_mask)
        results[name] = RegionResult(name=name, bbox_norm=bbox_norm, iou=iou)
    return results


# ---------------------------------------------------------------------------
# Word-level
# ---------------------------------------------------------------------------

def word_iou(source_arr: np.ndarray,
             recon_mask: np.ndarray,
             bbox_norm:  List[float],
             dark_bg_mask: Optional[np.ndarray] = None) -> IouTriple:
    """IoU triple for a single word bbox."""
    return region_iou(source_arr, recon_mask, bbox_norm, dark_bg_mask)


def compute_word_metrics(source_arr:   np.ndarray,
                         recon_mask:   np.ndarray,
                         units:        List[TextUnit],
                         weight_map:   Dict[int, str],
                         dark_bg_mask: Optional[np.ndarray] = None
                         ) -> List[WordResult]:
    """
    Compute per-word IoU triples (both bbox and tight_bbox).

    Parameters
    ----------
    weight_map : dict line_idx → weight string
                 (from line reconstruction results)
    """
    results = []
    for unit in units:
        bbox       = unit.get('bbox_norm', [0,0,0,0])
        tight_bbox = unit.get('tbox', bbox)
        line_idx   = unit.get('_line_idx', 0)
        weight     = weight_map.get(line_idx, 'regular')

        iou_b = word_iou(source_arr, recon_mask, bbox,       dark_bg_mask)
        iou_t = word_iou(source_arr, recon_mask, tight_bbox, dark_bg_mask)

        results.append(WordResult(
            text=unit.get('text', ''),
            bbox_norm=bbox,
            tbox=tight_bbox,
            iou_bbox=iou_b,
            iou_tight=iou_t,
            weight=weight,
            line_idx=line_idx,
            orientation_deg=unit.get('orientation_deg', 0),
            method_name=unit.get('_method', ''),
        ))
    return results


# ---------------------------------------------------------------------------
# cp (column profile) and rp (row profile)
# ---------------------------------------------------------------------------

class InkProfiles(NamedTuple):
    """
    Column profile (cp) and row profile (rp) of a binary ink mask,
    computed for both source and reconstruction.

    cp — ink sum per column (axis=0 reduction → shape: width).
        One value per column; peaks at character strokes, valleys at gaps.
        Applications: character spacing, GCC column isolation,
        orientation detection, contamination detection.

    rp — ink sum per row (axis=1 reduction → shape: height).
        One value per row; captures top-to-bottom ink distribution.
        Applications: baseline position, ascender/descender presence,
        rp Pearson r is a promising winner-selection metric (L-003).

    Both profiles are computed independently for source and reconstruction,
    enabling direct column-by-column and row-by-row comparison.

    Fields
    ------
    cp_src : np.ndarray shape (width,)   source  ink per column
    rp_src : np.ndarray shape (height,)  source  ink per row
    cp_rec : np.ndarray shape (width,)   recon   ink per column
    rp_rec : np.ndarray shape (height,)  recon   ink per row
    width         : int    bbox width  in pixels
    height        : int    bbox height in pixels
    level         : str    granularity — 'word' (only current value; 'character' planned)
    """
    cp_src: np.ndarray
    rp_src: np.ndarray
    cp_rec: np.ndarray
    rp_rec: np.ndarray
    width:         int
    height:        int
    level:         str


def _mask_profiles(mask: np.ndarray,
                   normalize: bool = False):
    """Return (cp, rp) for a binary mask."""
    cp = mask.sum(axis=0).astype(float)
    rp = mask.sum(axis=1).astype(float)
    if normalize:
        if cp.max() > 0: cp = cp / cp.max()
        if rp.max() > 0: rp = rp / rp.max()
    return cp, rp


def compute_profiles(source_arr:   np.ndarray,
                     recon_mask:   np.ndarray,
                     bbox_norm:    Optional[List[float]] = None,
                     level:        str  = 'word',
                     normalize:    bool = False,
                     dark_bg_mask: Optional[np.ndarray] = None) -> InkProfiles:
    """
    Compute cp (column profile) and rp (row profile) for source and
    reconstruction at any granularity.

    Parameters
    ----------
    source_arr  : full-page source image  (H × W × 3, uint8)
    recon_mask  : full-page reconstruction binary mask  (H × W, bool)
    bbox_norm   : normalised [x0, y0, x1, y1].
                  Required for 'word'.
                  Ignored at 'page' level (entire image is used).
    level       : granularity of the profile region.
                  'word'   — single extracted word tight bbox  (default)
                  'line'   — one reconstructed text line
                  'region' — a named document region
                  'page'   — full page; bbox_norm is ignored
    normalize   : if True, scale each profile to [0, 1] by dividing by
                  its maximum value.
    dark_bg_mask: polarity mask for dark-background regions (optional).

    Returns
    -------
    InkProfiles namedtuple with cp_src, rp_src, cp_rec, rp_rec,
    width, height, level.
    """
    H_pg, W_pg = source_arr.shape[:2]
    empty = np.zeros(0, dtype=float)

    if level == 'page' or bbox_norm is None:
        src_crop = source_arr
        rec_crop = recon_mask
        dbg_crop = dark_bg_mask
    else:
        x0 = max(0,     round(bbox_norm[0] * W_pg))
        y0 = max(0,     round(bbox_norm[1] * H_pg))
        x1 = min(W_pg,  round(bbox_norm[2] * W_pg))
        y1 = min(H_pg,  round(bbox_norm[3] * H_pg))
        if x1 <= x0 or y1 <= y0:
            return InkProfiles(empty, empty, empty, empty, 0, 0, level)
        src_crop = source_arr[y0:y1, x0:x1]
        rec_crop = recon_mask[y0:y1,  x0:x1]
        dbg_crop = (dark_bg_mask[y0:y1, x0:x1]
                    if dark_bg_mask is not None else None)

    if src_crop.size == 0:
        return InkProfiles(empty, empty, empty, empty, 0, 0, level)

    src_mask = rgb_to_mask(src_crop, dbg_crop)
    rec_mask = rec_crop.astype(bool)

    cp_src, rp_src = _mask_profiles(src_mask, normalize)
    cp_rec, rp_rec = _mask_profiles(rec_mask, normalize)

    return InkProfiles(
        cp_src=cp_src,
        rp_src=rp_src,
        cp_rec=cp_rec,
        rp_rec=rp_rec,
        width=int(src_mask.shape[1]),
        height=int(src_mask.shape[0]),
        level=level,
    )
