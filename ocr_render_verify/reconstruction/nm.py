"""
reconstruction.py
=================
Style-aware text reconstruction from extracted TextUnits.

Models
------
Model 1
    Line-level reconstruction with:
    - Per-word source ink span measurement
    - Render at RENDER_SIZE pt, tight-crop, scale to ink span (LANCZOS)
    - Baseline alignment (bottom of dense ink rows)
    - Nelder-Mead optimisation of x_start + inter-word gaps
    - Weight search over 4 Nimbus Sans variants
    - Background detection (auto-invert for dark-bg/white-text)
    - Border line stripping (color-based: all-light ink = border)

Model 2 (current)
    All of Model 1, plus:
    - Tight bbox re-measurement from source pixels (tbox)
    - Adaptive line grouping: threshold = 0.5 × median word height
      automatically separates compact table rows without manual tuning

    Calibrated results:
        Title            bold      IoU=0.804
        Paragraph        regular   IoU=0.57–0.72
        Two-column       mixed     IoU=0.56–0.79
        Table 0          bold      IoU=0.60–0.73
        Table 1          mixed     IoU=0.50–0.81

Mask utilities
--------------
    text_mask(img)           → binary numpy array  (text=1, bg=0)
    coverage(mask)           → fraction of text pixels
    mask_iou(mask_a, mask_b) → intersection-over-union
"""

from __future__ import annotations
import os
from typing import List, Dict, Optional, Tuple
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from ocr_render_verify.reconstruction.optimizer import minimize
from ocr_render_verify.types import TextUnit
from ocr_render_verify.config import CFG
from ocr_render_verify._imaging import binarise, baseline_row as _baseline_row
from ocr_render_verify._rendering import RENDER_SIZE, _get_font, render_word as _render_word

# Font management: ocr_render_verify.fonts.FONT_PATHS is the sole font source
from ocr_render_verify.fonts import FONT_PATHS

# ---------------------------------------------------------------------------
# Mask utilities
# ---------------------------------------------------------------------------

def text_mask(img: Image.Image, threshold: int = 128) -> np.ndarray:
    arr = np.array(img.convert("L"))
    return (arr < threshold).astype(np.uint8)

def coverage(mask: np.ndarray) -> float:
    return float(mask.sum()) / float(mask.size)

def mask_iou(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    inter = np.logical_and(mask_a, mask_b).sum()
    union = np.logical_or(mask_a,  mask_b).sum()
    return float(inter) / float(union) if union > 0 else 0.0

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def binarise(gray: np.ndarray,
              threshold: int = None,
              dark_background: bool = False) -> np.ndarray:
    """
    True = ink pixel.

    dark_background : polarity of the source image.
                      False (default) → light background, dark ink: gray < threshold.
                      True            → dark background, light ink: gray > (255 - threshold).
                      Always pass this explicitly via detect_background(); never infer
                      from pixel statistics (mean > median is unreliable for small crops).
    threshold       : defaults to CFG.reconstruction.source_binarise_threshold (180).
    """
    if threshold is None:
        threshold = CFG.reconstruction.source_binarise_threshold
    if gray.size == 0:
        return np.zeros_like(gray, dtype=bool)
    if dark_background:
        return (gray > (255 - threshold)).astype(bool)
    return (gray < threshold).astype(bool)









def _render_word(word: str, tgt_w: int, tgt_h: int,
                 font_path: str,
                 render_threshold: int = 128) -> np.ndarray:
    font = _get_font(font_path, RENDER_SIZE)
    text_bbox = font.getbbox(word)
    canvas_w  = max(1200, text_bbox[2] - text_bbox[0] + 40)
    canvas    = Image.new("L", (canvas_w, 200), 255)
    ImageDraw.Draw(canvas).text((0, 0), word, fill=0, font=font)
    ren = np.array(canvas) < 128
    if not ren.any():
        return np.zeros((tgt_h, tgt_w), dtype=bool)
    rr = np.where(ren.any(axis=1))[0]
    rc = np.where(ren.any(axis=0))[0]
    tight = canvas.crop((rc[0], rr[0], rc[-1]+1, rr[-1]+1))

    # Scale to fit within (tgt_w, tgt_h) preserving aspect ratio.
    # When the natural render fits the box at the target height (most words),
    # scale is height-limited: rend_h == tgt_h and behaviour is identical to
    # the old LANCZOS-squish.
    # When the natural render is proportionally wider than the box (e.g. ™, ©,
    # diacritics that make the source bbox tall and narrow), scale is
    # width-limited: rend_h < tgt_h and slack rows appear at the top of the
    # canvas.  NM then positions the shorter render on the correct baseline
    # via the existing baseline-alignment logic in reconstruct_line.
    nat_w, nat_h = tight.size
    scale  = min(tgt_w / nat_w, tgt_h / nat_h)
    rend_w = max(1, round(nat_w * scale))
    rend_h = max(1, round(nat_h * scale))

    scaled = tight.resize((rend_w, rend_h), Image.LANCZOS)
    glyph  = (np.array(scaled) < render_threshold)

    # Place bottom-aligned: slack (if any) sits above the render.
    # For height-limited scale (rend_h == tgt_h) this is a no-op.
    out = np.zeros((tgt_h, tgt_w), dtype=bool)
    y_off = tgt_h - rend_h
    out[y_off:y_off + rend_h, :rend_w] = glyph
    return out

# ---------------------------------------------------------------------------
# Model 2 — line reconstruction
# ---------------------------------------------------------------------------

def reconstruct_line(
        line_units:       List[TextUnit],
        source_arr:       np.ndarray,
        page_w:           int,
        page_h:           int,
        font_path:        Optional[str]       = None,
        font_paths:       Optional[List[str]] = None,
        render_threshold: int = 128,
) -> Dict:
    """
    Reconstruct one line of text (NM step).

    Font selection
    --------------
    font_paths (preferred) : try every font in this list; keep the one with
        the highest line-level IoU.  Pass FONT_PATHS from font_config so NM
        and NMw search the same font space.
    font_path (single)     : try only this one font (legacy / inspect use).
    Neither                : fall back to FONT_PATHS (all 20 bundled fonts).

    Uses tbox if available, falls back to bbox_norm.

    Parameters
    ----------
    render_threshold : int
        Gray-level cutoff applied to the LANCZOS-scaled rendered glyph.
        Pixels below this value are counted as ink.
        Default 128 (strict — only dark pixels).
        Set to 180 to include anti-aliased stroke edges, which fills
        visual holes in bold text at small target sizes.
    """
    units = sorted(line_units, key=lambda u: u.get(
        'tbox', u['bbox_norm'])[0])

    def _bbox(u):
        return u.get('tbox', u['bbox_norm'])

    # Line bounding box from tight bboxes
    py0 = int(min(_bbox(u)[1] for u in units) * page_h)
    py1 = int(max(_bbox(u)[3] for u in units) * page_h)
    px0 = int(min(_bbox(u)[0] for u in units) * page_w)
    px1 = int(max(_bbox(u)[2] for u in units) * page_w)
    line_h = max(1, py1 - py0)
    line_w = max(1, px1 - px0)

    from ocr_render_verify._imaging import detect_background as _detect_bg
    src_crop    = source_arr[py0:py1, px0:px1]
    _page_gray  = np.mean(source_arr, axis=2).astype(np.uint8)
    _line_gray  = _page_gray[py0:py1, px0:px1]
    _dark_line  = _detect_bg(_line_gray, px0, py0, _page_gray, page_w, page_h)
    src_bin     = binarise(_line_gray, dark_background=_dark_line)
    base_row    = _baseline_row(src_bin)

    # Per-word measurements using tight bbox
    word_meas = []
    for u in units:
        b    = _bbox(u)
        wx0  = round(b[0] * page_w); wy0 = round(b[1] * page_h)
        wx1  = round(b[2] * page_w); wy1 = round(b[3] * page_h)
        wgray      = _page_gray[wy0:wy1, wx0:wx1]
        _dark_word  = _detect_bg(wgray, wx0, wy0, _page_gray, page_w, page_h)
        wbin        = binarise(wgray, dark_background=_dark_word)
        if not wbin.any():
            continue
        dr = np.where(wbin.any(axis=1))[0]
        dc = np.where(wbin.any(axis=0))[0]
        word_meas.append({
            'text':          u['text'],
            'src_w':         int(dc[-1] - dc[0] + 1),
            'src_h':         int(dr[-1] - dr[0] + 1),
            'rel_left_init': int(wx0 + dc[0] - px0),
        })

    if not word_meas:
        empty = np.zeros((line_h, line_w), dtype=bool)
        return dict(canvas=empty, iou=0.0, red=0, blue=0,
                    weight='none', font_path='',
                    src_bin=src_bin, src_crop=src_crop,
                    line_box=(py0, py1, px0, px1))

    def _try_font(fp: str) -> Tuple[np.ndarray, float]:
        renders = []
        for m in word_meas:
            wb = _render_word(m['text'], m['src_w'], m['src_h'], fp,
                              render_threshold)
            ri = wb.sum(axis=1).astype(float)
            rd = np.where(ri > ri.max() * CFG.reconstruction.render_baseline_density)[0] if ri.max() > 0 else []
            ren_base = int(rd[-1]) if len(rd) else m['src_h'] - 1
            renders.append({**m, 'bin': wb,
                             'rel_top': base_row - ren_base})

        init_gaps = [
            float(max(0, renders[i+1]['rel_left_init'] -
                         renders[i]['rel_left_init'] -
                         renders[i]['src_w']))
            for i in range(len(renders) - 1)
        ]

        def _build(x_start: float, gaps: List[float]) -> np.ndarray:
            canvas = np.zeros((line_h, line_w), dtype=bool)
            xc = int(round(x_start))
            for i, wr in enumerate(renders):
                rt = max(0, wr['rel_top'])
                dx = max(0, xc); sx = max(0, -xc)
                wf = min(wr['src_w'] - sx, line_w - dx)
                hf = min(wr['src_h'], line_h - rt)
                if wf > 0 and hf > 0:
                    canvas[rt:rt+hf, dx:dx+wf] |= wr['bin'][:hf, sx:sx+wf]
                xc += wr['src_w'] + (int(round(gaps[i]))
                                     if i < len(gaps) else 0)
            return canvas

        def _score(params: np.ndarray) -> float:
            c = _build(params[0], params[1:].tolist())
            return float((src_bin & ~c).sum() + (~src_bin & c).sum())

        x0 = float(renders[0]['rel_left_init'])
        res = minimize(_score, x0=np.array([x0] + init_gaps),
                       xatol=CFG.nelder_mead.xatol,
                       fatol=CFG.nelder_mead.fatol,
                       maxiter=CFG.nelder_mead.maxiter,
                       adaptive=True)
        opt_c = _build(res.x[0], res.x[1:].tolist())
        inter = (src_bin & opt_c).sum()
        union = (src_bin | opt_c).sum()
        return opt_c, float(inter) / float(union) if union > 0 else 0.0

    best_iou = -1.0; best_canvas = None
    best_weight = ''; best_fp = ''

    # Build font list: font_paths (plural) → font_path (single) → FONT_PATHS
    if font_paths:
        fonts_iter = [(os.path.basename(fp), fp) for fp in font_paths]
    elif font_path:
        fonts_iter = [('custom', font_path)]
    else:
        fonts_iter = [(os.path.basename(fp), fp) for fp in FONT_PATHS]

    for wname, wpath in fonts_iter:
        try:
            canvas, iou = _try_font(wpath)
        except Exception:
            continue
        if iou > best_iou:
            best_iou = iou; best_canvas = canvas
            best_weight = wname; best_fp = wpath

    if best_canvas is None:
        # All fonts failed (e.g. corrupt font files or empty font list).
        # Return a zero canvas so the caller always gets a valid array.
        best_canvas = np.zeros((line_h, line_w), dtype=bool)

    red  = int((src_bin & ~best_canvas).sum())
    blue = int((~src_bin & best_canvas).sum())

    return dict(canvas=best_canvas, iou=best_iou, red=red, blue=blue,
                weight=best_weight, font_path=best_fp,
                src_bin=src_bin, src_crop=src_crop,
                line_box=(py0, py1, px0, px1))


# ---------------------------------------------------------------------------
# Per-word reconstruction with a specific font
# ---------------------------------------------------------------------------

def reconstruct_word(text:             str,
                     src_bin:          np.ndarray,
                     tgt_w:            int,
                     tgt_h:            int,
                     font_path:        str,
                     render_threshold: int = 128,
                     ) -> Tuple[Optional[np.ndarray], float, float, float]:
    """
    Reconstruct a single word using one specific font.

    Unlike reconstruct_line, this operates at word level so each word
    in a line can independently choose its best font. This handles lines
    where individual words are in a different weight or style from the
    rest (e.g. a single italic word, a bold emphasis, a trademark).

    Algorithm
    ---------
    1. Render text at RENDER_SIZE pt with the given font.
    2. Tight-crop to ink bounds.
    3. Scale to fit within (tgt_w, tgt_h) preserving aspect ratio.
       When natural width at tgt_h is ≤ tgt_w (normal case), scaled_w <
       tgt_w and NM searches for the best x placement — NMw's advantage
       over the squish in reconstruct_line.
       When natural width would exceed tgt_w (font slightly wider than
       source), scale down to fit so no edge pixels are clipped.
    4. Run Nelder-Mead on x_start (single parameter) to find the best
       horizontal placement within the source tight bbox.

    Returns
    -------
    (canvas, iou, surplus, deficit)  or  (None, 0, 0, 0) on failure.
    canvas is bool array (tgt_h, tgt_w).
    """
    try:
        font = _get_font(font_path, RENDER_SIZE)
        bb   = font.getbbox(text)
        cw   = max(400, bb[2] - bb[0] + 40)
        c    = Image.new('L', (cw, 200), 255)
        ImageDraw.Draw(c).text((0, 0), text, fill=0, font=font)
        arr  = np.array(c) < 128
        if not arr.any():
            return None, 0.0, 0.0, 0.0
        rr = np.where(arr.any(axis=1))[0]
        rc = np.where(arr.any(axis=0))[0]
        tight    = c.crop((rc[0], rr[0], rc[-1] + 1, rr[-1] + 1))
        nat_w    = tight.width
        nat_h    = tight.height
        if nat_h == 0:
            return None, 0.0, 0.0, 0.0

        # Scale to fit within (tgt_w, tgt_h) preserving aspect ratio.
        # When the word fits at natural width (scaled_w <= tgt_w) NM searches
        # for the best x placement — NMw's core advantage over NM.
        # When scaled_w would exceed tgt_w (font wider than source), scale
        # down to fit rather than overflowing and clipping the edges.
        scale    = min(tgt_w / nat_w, tgt_h / nat_h)
        scaled_w = max(1, round(nat_w * scale))
        scaled_h = max(1, round(nat_h * scale))
        scaled   = tight.resize((scaled_w, scaled_h), Image.LANCZOS)
        ren      = np.array(scaled) < render_threshold

        # Vertical placement: bottom-aligned so baseline text sits at the
        # foot of the canvas and any slack above is empty (same as _render_word).
        y_off = tgt_h - scaled_h

        def _build(x_start: float) -> np.ndarray:
            canvas = np.zeros((tgt_h, tgt_w), dtype=bool)
            xi = int(round(x_start))
            dx = max(0, xi);  sx = max(0, -xi)
            wf = min(scaled_w - sx, tgt_w - dx)
            if wf > 0:
                canvas[y_off:y_off + scaled_h, dx:dx + wf] |= ren[:, sx:sx + wf]
            return canvas

        def _score(params: np.ndarray) -> float:
            cv = _build(params[0])
            return float((src_bin & ~cv).sum() + (~src_bin & cv).sum())

        x0  = float((tgt_w - scaled_w) / 2)   # start centred
        res = minimize(_score, [x0],
                       xatol=CFG.nelder_mead.xatol,
                       fatol=CFG.nelder_mead.fatol,
                       maxiter=200,             # 1 parameter — converges fast
                       adaptive=False)
        canvas = _build(res.x[0])

        inter   = int((src_bin & canvas).sum())
        union   = int((src_bin | canvas).sum())
        if union == 0:
            return None, 0.0, 0.0, 0.0
        iou     = inter / union
        surplus = int((~src_bin & canvas).sum()) / union
        deficit = int((src_bin & ~canvas).sum()) / union
        return canvas, iou, surplus, deficit

    except Exception:
        return None, 0.0, 0.0, 0.0


# ---------------------------------------------------------------------------
# Calibration sweep (geometry baseline — for paper comparison)
# ---------------------------------------------------------------------------

def calibrate(units, page_w, page_h, source_mask, scales=None):
    if scales is None:
        scales = [0.40, 0.50, 0.55, 0.60, 0.62,
                  0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 1.00]
    FONT_PATH = next((p for p in FONT_PATHS if 'Bold' in os.path.basename(p)), FONT_PATHS[0] if FONT_PATHS else None)
    results   = {}
    for scale in scales:
        canvas_img = Image.new("RGB", (page_w, page_h), (255, 255, 255))
        draw = ImageDraw.Draw(canvas_img)
        for u in units:
            x0n, y0n, x1n, y1n = u['bbox_norm']
            px0 = round(x0n * page_w); py0 = round(y0n * page_h)
            bh  = int((y1n - y0n) * page_h)
            if bh < 6: continue
            sz   = max(1, int(bh * scale))
            font = ImageFont.truetype(FONT_PATH, sz)
            draw.text((px0, py0), u['text'], fill=(0, 0, 0), font=font)
        rmask = text_mask(canvas_img)
        results[scale] = {
            'iou':            round(mask_iou(source_mask, rmask), 4),
            'coverage_recon': round(coverage(rmask), 4),
        }
    return results
