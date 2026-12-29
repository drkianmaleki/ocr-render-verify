"""
visualise.py
============
All image output panels for ReconResult.

Each panel is a pure function: ReconResult → PIL.Image.
Adding a new panel = adding one function + one entry in PANELS.

Available panels
----------------
source          original source image
recon           reconstruction on white canvas
overlay         source blended with recon (45% recon)
diff            red/blue/black pixel diff
diff_word_iou   diff annotated with per-word IoU scores
diff_page_iou   diff annotated with full-page IoU
diff_region_iou diff annotated with per-region IoU boxes
boxes_original  source with original extractor bboxes drawn
boxes_tight     source with tight bboxes drawn
"""

from __future__ import annotations
from typing import List, Optional, TYPE_CHECKING
import numpy as np
from PIL import Image, ImageDraw, ImageFont

if TYPE_CHECKING:
    from ocr_render_verify.types import ReconResult

from ocr_render_verify.config import CFG

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

LABEL_H   = CFG.visualise.label_height_px
PANEL_PAD = CFG.visualise.panel_gap_px

import os as _os
_PKG_DIR = _os.path.dirname(_os.path.abspath(__file__))

_FONT_PATHS = [
    # Bundled fonts (always present after font_downloader runs)
    _os.path.join(_PKG_DIR, 'fonts', 'DejaVuSans-Bold.ttf'),
    _os.path.join(_PKG_DIR, 'fonts', 'DejaVuSans.ttf'),
    # System fallbacks
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    '/System/Library/Fonts/Helvetica.ttc',
    'C:/Windows/Fonts/arialbd.ttf',
]

def _font(size: int = 16) -> ImageFont.FreeTypeFont:
    for p in _FONT_PATHS:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _banner(img: Image.Image, label: str, color: str) -> Image.Image:
    """Add a coloured banner at the top of an image."""
    W, H = img.size
    out  = Image.new('RGB', (W, H + LABEL_H), (240, 240, 240))
    draw = ImageDraw.Draw(out)
    draw.rectangle([0, 0, W, LABEL_H - 1], fill=color)
    draw.text((8, 6), label, fill='white', font=_font(14))
    out.paste(img.convert('RGB'), (0, LABEL_H))
    return out


def _source_pil(result) -> Image.Image:
    return Image.fromarray(result.source_arr).convert('RGB')


def _recon_pil(result) -> Image.Image:
    """White canvas with black text. Dark-bg regions inverted."""
    H, W = result.source_arr.shape[:2]
    arr  = np.ones((H, W, 3), dtype=np.uint8) * 255
    arr[result.page_recon] = [0, 0, 0]
    # Invert dark-bg regions
    dbg = _dark_bg_mask(result)
    arr[dbg] = 255 - arr[dbg]
    return Image.fromarray(arr)


def _diff_arr(result) -> np.ndarray:
    """Return (H,W,3) diff array: black=match, red=missed, blue=extra."""
    from ocr_render_verify._imaging import rgb_to_mask
    dbg      = _dark_bg_mask(result)
    src_mask = rgb_to_mask(result.source_arr, dbg)
    rec_mask = result.page_recon.astype(bool)
    arr = np.ones((*src_mask.shape, 3), dtype=np.uint8) * 255
    arr[src_mask &  rec_mask] = [0,   0,   0  ]
    arr[src_mask & ~rec_mask] = [255, 0,   0  ]
    arr[~src_mask & rec_mask] = [0,   0,   255]
    return arr


def _dark_bg_mask(result) -> np.ndarray:
    """
    Return the dark-background mask computed during reconstruction.
    This is stored on ReconResult and reflects the actual lines where
    the source had a dark background with light text (e.g. table headers).

    The previous implementation re-estimated this from 10x10 source patches,
    which incorrectly fired on bold character strokes (e.g. the stem of 'I')
    whose patch mean happened to fall below 128.
    """
    return result.dark_bg_mask


# ---------------------------------------------------------------------------
# Panel functions
# ---------------------------------------------------------------------------

def render_source(result) -> Image.Image:
    return _banner(_source_pil(result), 'Source', '#2c3e50')


def render_recon(result) -> Image.Image:
    return _banner(_recon_pil(result), 'Reconstruction', '#27ae60')


def render_overlay(result) -> Image.Image:
    src = _source_pil(result)
    rec = _recon_pil(result)
    ov  = Image.blend(src, rec, alpha=CFG.visualise.overlay_alpha)
    label = (f'Overlay  IoU={result.page_iou.iou:.4f}  '
             f'red={result.page_iou.red_fraction:.3f}  '
             f'blue={result.page_iou.blue_fraction:.3f}')
    return _banner(ov, label, '#8e44ad')


def render_diff(result) -> Image.Image:
    diff = Image.fromarray(_diff_arr(result))
    return _banner(diff, 'Diff  ■black=match  ■red=missed  ■blue=extra',
                   '#c0392b')


def render_diff_page_iou(result) -> Image.Image:
    diff  = Image.fromarray(_diff_arr(result))
    draw  = ImageDraw.Draw(diff)
    iou   = result.page_iou
    label = (f'IoU={iou.iou:.4f}  '
             f'red={iou.red_fraction:.3f}  '
             f'blue={iou.blue_fraction:.3f}')
    W, H  = diff.size
    bbox  = draw.textbbox((8, H - 30), label, font=_font(15))
    draw.rectangle([bbox[0]-4, bbox[1]-4, bbox[2]+4, bbox[3]+4],
                   fill=(30, 30, 30))
    draw.text((8, H - 30), label, fill='white', font=_font(15))
    return _banner(diff, 'Diff — Page IoU', '#c0392b')


def render_diff_region_iou(result) -> Image.Image:
    diff = Image.fromarray(_diff_arr(result))
    draw = ImageDraw.Draw(diff)
    W, H = diff.size
    font  = _font(12)

    colors = ['#e74c3c','#2980b9','#27ae60','#f39c12',
              '#8e44ad','#16a085','#d35400','#c0392b','#1a5276']

    for idx, (name, rr) in enumerate(result.regions.items()):
        b    = rr.bbox_norm
        px0  = round(b[0]*W); py0 = round(b[1]*H)
        px1  = round(b[2]*W); py1 = round(b[3]*H)
        color = colors[idx % len(colors)]
        # Draw box border
        draw.rectangle([px0, py0, px1, py1], outline=color, width=2)
        # Label just above the box
        label = f"{name}  {rr.iou.iou:.3f}"
        tb    = draw.textbbox((0, 0), label, font=font)
        lw    = tb[2] - tb[0]
        lh    = tb[3] - tb[1]
        lx    = px0
        ly    = py0 - lh - 3          # above the box
        if ly < 0:
            ly = py1 + 3              # below if no space above
        draw.rectangle([lx-2, ly-2, lx+lw+2, ly+lh+2], fill=color)
        draw.text((lx, ly), label, fill='white', font=font)

    return _banner(diff, 'Diff — Region IoU', '#c0392b')


def parse_thresholds(spec: str):
    """
    Parse a threshold specification string into (iou_thresh, surplus_thresh,
    deficit_thresh, red_only).

    Format examples
    ---------------
    '0.3,0.1,0.2'    → (0.3, 0.1, 0.2, False)  draw all boxes
    '0.3*,0.1*,0.2*' → (0.3, 0.1, 0.2, True)   draw only failing boxes
    '*' alone or any part starred triggers red_only mode.
    """
    if not spec:
        return (0.5, 0.25, 0.25, False)
    red_only = '*' in spec
    parts    = spec.replace('*', '').split(',')
    try:
        iou_t = float(parts[0]) if len(parts) > 0 else 0.5
        sur_t = float(parts[1]) if len(parts) > 1 else 0.25
        def_t = float(parts[2]) if len(parts) > 2 else 0.25
    except ValueError:
        iou_t, sur_t, def_t = 0.5, 0.25, 0.25
    return (iou_t, sur_t, def_t, red_only)


def render_diff_word_iou(result,
                         threshold_spec: str = '0.5,0.25,0.25') -> Image.Image:
    """
    Diff image with per-word bounding boxes coloured by (IoU, Surplus, Deficit).

    Each box label shows:  IoU / Surplus / Deficit  (e.g. 0.72/0.11/0.17)

    Threshold spec format
    ---------------------
    '0.3,0.1,0.2'     → green if IoU>0.3 AND surplus<0.1 AND deficit<0.2
                         red otherwise.  All boxes drawn.
    '0.3*,0.1*,0.2*'  → same thresholds, but only red (failing) boxes drawn.
    """
    if not result.words:
        return _banner(Image.fromarray(_diff_arr(result)),
                       'Diff — Word IoU (no word data)', '#c0392b')

    iou_t, sur_t, def_t, red_only = parse_thresholds(threshold_spec)

    diff = Image.fromarray(_diff_arr(result))
    draw = ImageDraw.Draw(diff)
    W, H = diff.size
    font = _font(8)

    GREEN = '#27ae60'
    RED   = '#e74c3c'

    for wr in result.words:
        b   = wr.tbox
        px0 = round(b[0]*W); py0 = round(b[1]*H)
        px1 = round(b[2]*W); py1 = round(b[3]*H)

        t   = wr.iou_tight
        iou = t.iou; sur = t.surplus; dfc = t.deficit

        passing = (iou >= iou_t and sur <= sur_t and dfc <= def_t)
        color   = GREEN if passing else RED

        if red_only and passing:
            continue   # skip green boxes in red-only mode

        draw.rectangle([px0, py0, px1, py1], outline=color, width=1)

        label = f'{iou:.2f}/{sur:.2f}/{dfc:.2f}'
        tb    = draw.textbbox((0, 0), label, font=font)
        lw    = tb[2] - tb[0]; lh = tb[3] - tb[1]
        lx    = px1 - lw       # right-align label at top-right of box
        ly    = py0 - lh - 2   # above box
        if ly < 0:
            ly = py1 + 2
        draw.rectangle([lx-1, ly-1, lx+lw+1, ly+lh+1], fill=color)
        draw.text((lx, ly), label, fill='white', font=font)

    thresh_info = (f'IoU>{iou_t}  Surplus<{sur_t}  Deficit<{def_t}'
                   + ('  [red only]' if red_only else ''))
    return _banner(diff,
                   f'Diff — (IoU / Surplus / Deficit)   {thresh_info}',
                   '#c0392b')


def render_boxes_original(result) -> Image.Image:
    src   = _source_pil(result)
    draw  = ImageDraw.Draw(src)
    W, H  = src.size
    font  = _font(10)
    colors = ['#e74c3c','#2980b9','#27ae60','#f39c12','#8e44ad',
              '#16a085','#d35400','#c0392b','#1a5276','#117a65']
    for i, u in enumerate(result.units):
        b    = u.get('bbox_norm', [0,0,0,0])
        px0  = round(b[0]*W); py0 = round(b[1]*H)
        px1  = round(b[2]*W); py1 = round(b[3]*H)
        color = colors[i % len(colors)]
        draw.rectangle([px0, py0, px1, py1], outline=color, width=1)
    return _banner(src, f'Original Extractor Boxes ({len(result.units)} words)',
                   '#2c3e50')


def render_boxes_tight(result) -> Image.Image:
    src   = _source_pil(result)
    draw  = ImageDraw.Draw(src)
    W, H  = src.size
    font  = _font(10)
    colors = ['#e74c3c','#2980b9','#27ae60','#f39c12','#8e44ad',
              '#16a085','#d35400','#c0392b','#1a5276','#117a65']
    for i, u in enumerate(result.units):
        b    = u.get('tbox', u.get('bbox_norm', [0,0,0,0]))
        px0  = round(b[0]*W); py0 = round(b[1]*H)
        px1  = round(b[2]*W); py1 = round(b[3]*H)
        color = colors[i % len(colors)]
        draw.rectangle([px0, py0, px1, py1], outline=color, width=1)
    return _banner(src, f'Tight Boxes ({len(result.units)} words)', '#2c3e50')


def render_diff_word_iou_method(result, threshold_spec=None) -> Image.Image:
    """
    Diff image with per-word boxes showing both the algorithm that produced
    the reconstruction (NM / GPA / GPA_BL / NMw) and the IoU triple.

    Box outline colour = method used (blue NM, green GPA, purple GPA_BL,
    orange NMw).  No pass/fail colouring — there is no established IoU
    threshold; the exact values are shown in the label.

    Label format (top-right of each tight bbox, two lines):
        GPA_BL
        0.72/0.11/0.17
    """
    if not result.words:
        return _banner(Image.fromarray(_diff_arr(result)),
                       'Diff — Word IoU + Method (no word data)', '#c0392b')

    diff  = Image.fromarray(_diff_arr(result))
    draw  = ImageDraw.Draw(diff)
    W, H  = diff.size
    font_iou    = _font(8)
    font_method = _font(9)

    # Colour per method for the box outline and label background
    METHOD_COLORS = {
        'NM':     '#2980b9',   # blue
        'GPA':    '#27ae60',   # green
        'GPA_BL': '#8e44ad',   # purple  (baseline-x positioning)
        'NMw':    '#e67e22',   # orange
        '':       '#7f8c8d',   # grey (unknown / vertical word)
    }

    for wr in result.words:
        b   = wr.tbox
        px0 = round(b[0]*W); py0 = round(b[1]*H)
        px1 = round(b[2]*W); py1 = round(b[3]*H)

        t   = wr.iou_tight
        iou = t.iou; sur = t.surplus; dfc = t.deficit
        method = getattr(wr, 'method_name', '') or ''

        mc = METHOD_COLORS.get(method, METHOD_COLORS[''])
        draw.rectangle([px0, py0, px1, py1], outline=mc, width=1)

        # Two-line label: method on line 1, IoU triple on line 2
        iou_str    = f'{iou:.2f}/{sur:.2f}/{dfc:.2f}'
        method_str = method if method else '?'

        tb_m = draw.textbbox((0,0), method_str, font=font_method)
        tb_i = draw.textbbox((0,0), iou_str,    font=font_iou)
        lw   = max(tb_m[2]-tb_m[0], tb_i[2]-tb_i[0])
        lh   = (tb_m[3]-tb_m[1]) + 1 + (tb_i[3]-tb_i[1])

        lx = px1 - lw
        ly = py0 - lh - 2
        if ly < 0:
            ly = py1 + 2

        draw.rectangle([lx-1, ly-1, lx+lw+1, ly+lh+1], fill=mc)
        draw.text((lx, ly), method_str, fill='white', font=font_method)
        draw.text((lx, ly + (tb_m[3]-tb_m[1]) + 1), iou_str,
                  fill='white', font=font_iou)

    return _banner(diff, 'Diff — Method + (IoU / Surplus / Deficit)', '#c0392b')


def render_diff_gcc(result) -> Image.Image:
    """
    Source image with boxes and labels around GCC-flagged (AMBIGUOUS) words.

    Box colour
    ----------
    Red    — strongest flag fraction >= gcc_config panel_high_threshold
    Orange — strongest flag fraction >= gcc_config ambiguity_threshold

    Label (above box; below if word is near the top of the page)
    -----
    Line 1 : extracted word in double-quotes
    Line 2+: one line per AMBIGUOUS flag: orig→sub  sub_wins/total  [pos N]
             (position index shown only when a word has multiple flags)
    """
    from ocr_render_verify.gcc_config import GCC_CFG

    t_high = float(GCC_CFG.gcc.panel_high_threshold)
    t_low  = float(GCC_CFG.gcc.ambiguity_threshold)

    src    = Image.fromarray(result.source_arr).convert('RGB')
    draw   = ImageDraw.Draw(src)
    W, H   = src.size

    font_lbl  = _font(11)    # word text + substitution
    font_tiny = _font(9)     # legend

    RED    = '#E74C3C'
    ORANGE = '#E67E22'
    DARK   = '#1A252F'

    for gwr in result.gcc_results:
        if not gwr.is_ambiguous:
            continue

        amb = gwr.ambiguous_flags
        max_frac = max(f.fraction for f in amb)
        box_col  = RED if max_frac >= t_high else ORANGE

        # Pixel coordinates from tbox
        tb = gwr.tbox
        if not tb or len(tb) < 4:
            tb = gwr.bbox_norm
        if not tb or len(tb) < 4:
            continue
        bx0 = max(0, round(tb[0]*W))
        by0 = max(0, round(tb[1]*H))
        bx1 = min(W-1, round(tb[2]*W))
        by1 = min(H-1, round(tb[3]*H))
        if bx1 <= bx0 or by1 <= by0:
            continue

        # Draw box (2px, no fill — source image shows through)
        draw.rectangle([bx0, by0, bx1, by1], outline=box_col, width=2)

        # Build label lines
        multi = len(amb) > 1
        lines = [f'"{gwr.text}"']
        for fl in amb:
            pos_part = f'  [pos {fl.char_idx}]' if multi else ''
            lines.append(
                f'{fl.original}\u2192{fl.substitute}  '
                f'{fl.sub_wins}/{fl.total_fonts}{pos_part}'
            )

        # Measure label box
        line_h   = 13
        pad      = 3
        lbl_h    = len(lines) * line_h + pad * 2
        lbl_w    = max(
            int(draw.textlength(ln, font=font_lbl)) for ln in lines
        ) + pad * 2

        # Position: above box by default; flip below if too close to top
        if by0 >= lbl_h + 4:
            ly0 = by0 - lbl_h - 2
        else:
            ly0 = by1 + 2
        lx0 = max(0, min(bx0, W - lbl_w))
        lx1 = lx0 + lbl_w
        ly1 = ly0 + lbl_h

        # Label background + text
        draw.rectangle([lx0, ly0, lx1, ly1], fill=DARK)
        for i, line in enumerate(lines):
            col = 'white' if i == 0 else box_col
            draw.text(
                (lx0 + pad, ly0 + pad + i * line_h),
                line, fill=col, font=font_lbl,
            )

    # ── Legend (bottom-right) ─────────────────────────────────────────────
    t_high_pct = round(t_high * 100)
    t_low_pct  = round(t_low  * 100)
    legend_lines = [
        'GCC flags',
        f'\u25a0 red    \u2265{t_high_pct}%  (panel_high_threshold)',
        f'\u25a0 orange \u2265{t_low_pct}%  (ambiguity_threshold)',
    ]
    leg_lw  = max(int(draw.textlength(l, font=font_tiny)) for l in legend_lines) + 8
    leg_lh  = len(legend_lines) * 13 + 8
    leg_x0  = W - leg_lw - 6
    leg_y0  = H - leg_lh - 6
    draw.rectangle([leg_x0, leg_y0, W-6, H-6], fill=DARK)
    for i, line in enumerate(legend_lines):
        col = 'white' if i == 0 else (RED if 'red' in line else ORANGE)
        draw.text((leg_x0 + 4, leg_y0 + 4 + i * 13), line,
                  fill=col, font=font_tiny)

    n_flagged = sum(1 for g in result.gcc_results if g.is_ambiguous)
    return _banner(src, f'diff_gcc — {n_flagged} ambiguous word(s)', '#8E44AD')


# ---------------------------------------------------------------------------
# Panel registry
# ---------------------------------------------------------------------------

PANELS = {
    'source':                render_source,
    'recon':                 render_recon,
    'overlay':               render_overlay,
    'diff':                  render_diff,
    'diff_page_iou':         render_diff_page_iou,
    'diff_region_iou':       render_diff_region_iou,
    'diff_word_iou':         render_diff_word_iou,
    'diff_word_iou_method':  render_diff_word_iou_method,
    'boxes_original':        render_boxes_original,
    'boxes_tight':           render_boxes_tight,
    'diff_gcc':              render_diff_gcc,
}


# ---------------------------------------------------------------------------
# Main output function
# ---------------------------------------------------------------------------

def image_output(result,
                 panels:         List[str],
                 format:         str = 'png',
                 path:           Optional[str] = None,
                 threshold_spec: str = None) -> Image.Image:
    """
    Render selected panels side by side.
    Saves to path if provided, always returns the PIL.Image.

    threshold_spec : passed to render_diff_word_iou for box colouring.
                     Defaults to CFG.visualise defaults when None.
    """
    if threshold_spec is None:
        threshold_spec = (
            f"{CFG.visualise.default_iou_threshold},"
            f"{CFG.visualise.default_surplus_threshold},"
            f"{CFG.visualise.default_deficit_threshold}"
        )
    unknown = [p for p in panels if p not in PANELS]
    if unknown:
        raise ValueError(f"Unknown panels: {unknown}. "
                         f"Available: {list(PANELS)}")

    images = []
    for p in panels:
        if p in ('diff_word_iou', 'diff_word_iou_method'):
            images.append(PANELS[p](result, threshold_spec))
        else:
            images.append(PANELS[p](result))

    # All panels same width (source page width); heights may differ → pad
    max_h = max(im.height for im in images)
    padded = []
    for im in images:
        if im.height < max_h:
            p = Image.new('RGB', (im.width, max_h), (240, 240, 240))
            p.paste(im, (0, 0))
            padded.append(p)
        else:
            padded.append(im)

    total_w = sum(im.width for im in padded) + PANEL_PAD * (len(padded) - 1)
    combined = Image.new('RGB', (total_w, max_h), (200, 200, 200))
    x_off = 0
    for im in padded:
        combined.paste(im, (x_off, 0))
        x_off += im.width + PANEL_PAD

    if path:
        combined.save(path, format=format.upper())

    return combined
