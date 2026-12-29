"""
dev/word_inspector.py
======================
Stage 5 — Word inspector.

Generates a comprehensive visual report for one word showing:
  Panel 1 — Source crop at native size and upscaled, for visibility
  Panel 2 — Binarised crop at native size and upscaled, with background
             polarity label
  Panel 3 — Source crop with bbox (orange) and tbox (cyan) overlaid
  Panel 4 — Reconstruction canvas from each method (GPA / GPA_BL / NMw),
             with IoU, Surplus, Deficit labelled; winning method highlighted
  Panel 5 — cp bar chart: source vs winner, run boundaries marked
  Panel 6 — rp bar chart: source vs winner, baseline row marked,
             Pearson r between source and winner rp displayed
  Panel 7 — GCC character-level vote summary (if GCC flagged characters)

ASPECT RATIO RULE: every image panel preserves the tbox pixel aspect ratio.
No stretching, no squishing. Panels are sized to match the word's natural shape.

DISPLAY ROTATION RULE: if a tbox is portrait (taller than wide — typically
90°/270° oriented text, or any naturally tall/narrow word), every panel in
the report is rotated 90° CCW for legibility, so words never render squished
into a tall sliver. This is VISUALISATION ONLY: all reconstruction methods
run on, and all printed numbers (IoU/S/D, background polarity, GCC votes)
are measured from, the TRUE un-rotated crop. Whenever this rotation is
applied, it is announced loudly — in the terminal, in a red banner on the
figure itself, and as a tag on every rotated panel title — so it is never
mistaken for the word's actual reading orientation. Disable with --no-rotate.

Output: dev/results/inspect_{word_text}_{word_idx}.png

Usage (from ocr-render-verify/ directory):
    python dev/word_inspector.py --doc test_doc --word-idx 5
    python dev/word_inspector.py --doc test_doc --word-text LLG --gcc
    python dev/word_inspector.py --doc source2  --word-idx 207 --gcc   # local-only preset
    python dev/word_inspector.py --doc test_doc --word-idx 239 --no-rotate
    python dev/word_inspector.py --list-words test_doc
"""

import argparse
import json
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.patches as patches
import numpy as np
from PIL import Image

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)

def _path(*parts):
    return os.path.join(_ROOT, *parts)

# ORV_DEV_SOURCE / ORV_DEV_RESULTS redirect the two working folders (the test suite
# points them at a temporary directory so a test run never writes into the checkout).
_SRC = os.environ.get('ORV_DEV_SOURCE') or _path('dev', 'source')
_RES = os.environ.get('ORV_DEV_RESULTS') or _path('dev', 'results')

# 'source2' is a local-only preset: its two input files are a third-party page and its
# cached OCR output, neither of which is distributed with this repository.
DOCS = {
    'test_doc': {
        'image':      os.path.join(_SRC, 'test_doc_v1_300dpi.png'),
        'extraction': os.path.join(_RES, 'stage3_pymupdf.json'),
        'label':      'Synthetic test document (300 DPI, PyMuPDF extraction)',
    },
    'source2': {
        'image':      _path('dev', 'source', 'source-2.png'),
        'extraction': _path('dev', 'results', 'source-2_tesseract_word.json'),
        'label':      'Vendor certificate, local-only (Tesseract extraction)',
    },
}

OUT_DIR = _RES

ROTATE_NOTE = '  [DISPLAY ROTATED]'

# ---------------------------------------------------------------------------
# Maths helpers
# ---------------------------------------------------------------------------

def pearson_r(a, b):
    a = a.astype(float) - a.mean()
    b = b.astype(float) - b.mean()
    denom = np.sqrt((a**2).sum() * (b**2).sum())
    return float((a*b).sum() / denom) if denom > 1e-10 else 0.0


def iou_triple(src_bin, rec):
    inter = int((src_bin & rec).sum())
    union = int((src_bin | rec).sum())
    if union == 0:
        return 0.0, 0.0, 0.0
    return inter/union, int((~src_bin & rec).sum())/union, int((src_bin & ~rec).sum())/union


# ---------------------------------------------------------------------------
# Display-only rotation helpers
# ---------------------------------------------------------------------------
#
# These exist purely to make portrait (taller-than-wide) words legible in the
# report. They are NEVER applied to any array used for actual computation —
# reconstruction (_run_all_methods) always runs on the true, un-rotated crop.
# Only the arrays handed to the plotting functions are rotated.

def _rotate90_ccw(arr: np.ndarray) -> np.ndarray:
    """
    Rotate an array 90 deg CCW (np.rot90 k=1), display purposes only.
    Works for 2D (mask/gray) and 3D (H,W,3 RGB) arrays — channel axis,
    if present, is left untouched since rotation targets axes (0,1).
    """
    return np.ascontiguousarray(np.rot90(arr, k=1, axes=(0, 1)))


def _rotate90_ccw_box(norm):
    """
    Rotate a normalised [x0,y0,x1,y1] box to match _rotate90_ccw's k=1
    array rotation. Same convention used elsewhere in this codebase for
    orientation-aware bbox transforms: k=1 -> [y0, 1-x1, y1, 1-x0].
    """
    x0, y0, x1, y1 = norm
    return [y0, 1 - x1, y1, 1 - x0]


# ---------------------------------------------------------------------------
# Figure layout helpers
# ---------------------------------------------------------------------------

def _panel_dims(tw, th):
    """
    Compute (panel_w, panel_h) in inches for one image panel, preserving
    the aspect ratio tw/th exactly as given (caller passes DISPLAY
    dimensions — i.e. already swapped if rotation is in effect).

    Strategy: target a panel height of 2.5 inches; scale panel_w from that.
    Clamp both to prevent degenerate figures for extreme aspect ratios.
    """
    ar = tw / max(th, 1)
    panel_h = 2.5
    panel_w = panel_h * ar
    if panel_w > 3.5:
        panel_w = 3.5
        panel_h = panel_w / ar
    if panel_h > 4.0:
        panel_h = 4.0
        panel_w = panel_h * ar
    panel_h = max(panel_h, 0.6)
    panel_w = max(panel_w, 0.4)
    return panel_w, panel_h


# ---------------------------------------------------------------------------
# Image display — ALWAYS aspect='equal' so pixels stay square
# ---------------------------------------------------------------------------

def _ink_to_gray(mask: np.ndarray) -> np.ndarray:
    """
    Convert a boolean ink mask (True = ink) to a uint8 grayscale array where
    ink renders BLACK (0) and background renders WHITE (255) — matching how
    the real document actually looks (dark ink on a light page).

    Independent of the source's true light/dark polarity: detect_background()
    and binarise() already normalise that away, so a boolean mask is always
    True=ink regardless of the original page colour.
    """
    return np.where(mask, 0, 255).astype(np.uint8)


def _show(ax, arr, title, cmap='gray'):
    """Display an image with correct aspect ratio. Never stretches or squishes."""
    if arr.dtype == bool:
        arr = _ink_to_gray(arr)
    ax.imshow(arr, cmap=cmap, vmin=0, vmax=255, interpolation='nearest',
              aspect='equal', origin='upper')
    ax.set_title(title, fontsize=7, pad=2)
    ax.axis('off')


def _zoom(arr, factor):
    """Upscale by integer factor (nearest-neighbour) for pixel-level clarity."""
    if arr.dtype == bool:
        arr = _ink_to_gray(arr)
    img = Image.fromarray(arr)
    return np.array(img.resize(
        (img.width * factor, img.height * factor), Image.NEAREST))


# ---------------------------------------------------------------------------
# Panel 1+2: source and binary crops
# ---------------------------------------------------------------------------

def _panel_crops(fig, gs_row, source_crop_disp, bin_crop_disp, dark_bg,
                 disp_tw, disp_th, rotated, zoom=6):
    """
    Row 0 — four panels, two pairs:
      [0] Source, native size  — the actual extracted pixels, true scale
      [1] Source, upscaled     — same pixels, magnified for visibility only
      [2] Binary, native size  — the True=ink mask the algorithms operate on
      [3] Binary, upscaled     — same mask, magnified for visibility only
    All four receive ALREADY display-oriented arrays — this function does
    not decide whether to rotate, it only labels accordingly.
    """
    axes = [fig.add_subplot(gs_row[i]) for i in range(4)]
    bg  = 'dark bg' if dark_bg else 'light bg'
    tag = ROTATE_NOTE if rotated else ''
    _show(axes[0], source_crop_disp, f'Source — native ({disp_tw}×{disp_th}px){tag}')
    _show(axes[1], _zoom(source_crop_disp, zoom), f'Source — upscaled {zoom}× (visibility only)')
    _show(axes[2], bin_crop_disp, f'Binary mask — native  [{bg}]{tag}', cmap='gray')
    _show(axes[3], _zoom(bin_crop_disp, zoom), f'Binary mask — upscaled {zoom}×', cmap='gray')


# ---------------------------------------------------------------------------
# Panel 3: bbox / tbox overlay
# ---------------------------------------------------------------------------

def _panel_bbox(fig, gs_row, source_crop_disp, bbox_norm, tbox_norm, rotated):
    ax = fig.add_subplot(gs_row[0])

    if source_crop_disp.ndim == 3:
        ax.imshow(source_crop_disp, interpolation='nearest', aspect='equal', origin='upper')
    else:
        ax.imshow(source_crop_disp, cmap='gray', interpolation='nearest',
                  aspect='equal', origin='upper')

    h_px, w_px = source_crop_disp.shape[:2]
    tx0, ty0, tx1, ty1 = tbox_norm
    crw = tx1 - tx0
    crh = ty1 - ty0

    def crop_relative(norm):
        bx0 = (norm[0] - tx0) / crw
        by0 = (norm[1] - ty0) / crh
        bx1 = (norm[2] - tx0) / crw
        by1 = (norm[3] - ty0) / crh
        box = [bx0, by0, bx1, by1]
        return _rotate90_ccw_box(box) if rotated else box

    def draw_box(norm, colour, label):
        bx0, by0, bx1, by1 = crop_relative(norm)
        rx = bx0 * w_px
        ry = by0 * h_px
        rw = (bx1 - bx0) * w_px
        rh = (by1 - by0) * h_px
        rect = patches.Rectangle((rx - 0.5, ry - 0.5), rw, rh,
                                   linewidth=1.5, edgecolor=colour,
                                   facecolor='none', label=label)
        ax.add_patch(rect)

    draw_box(bbox_norm, 'orange', 'bbox (extractor)')
    draw_box(tbox_norm, 'cyan',   'tbox (library)')
    ax.legend(fontsize=6, loc='upper right', framealpha=0.7)
    tag = ROTATE_NOTE if rotated else ''
    ax.set_title(f'bbox (orange) vs tbox (cyan){tag}', fontsize=7, pad=2)
    ax.axis('off')


# ---------------------------------------------------------------------------
# Panel 4: reconstruction methods
# ---------------------------------------------------------------------------

def _panel_methods(fig, gs_row, method_results, winner, rotated):
    """
    Displays each method's TRUE canvas (computed on the un-rotated crop),
    rotating only the displayed array — the IoU/S/D numbers shown underneath
    always describe the true, un-rotated reconstruction.
    """
    method_names = ['GPA', 'GPA_BL', 'NMw']
    for i, name in enumerate(method_names):
        ax  = fig.add_subplot(gs_row[i])
        r   = method_results.get(name, {})
        canvas = r.get('canvas')

        if canvas is None:
            ax.text(0.5, 0.5, 'N/A\n(segmentation\nfailed)',
                    ha='center', va='center', fontsize=7, color='red',
                    transform=ax.transAxes)
            ax.set_facecolor('#fff0f0')
            ax.set_xticks([]); ax.set_yticks([])
        else:
            disp_canvas = _rotate90_ccw(canvas) if rotated else canvas
            ax.imshow(_ink_to_gray(disp_canvas),
                      cmap='gray', vmin=0, vmax=255, interpolation='nearest',
                      aspect='equal', origin='upper')
            iou  = r.get('iou',  0)
            sur  = r.get('sur',  0)
            def_ = r.get('def_', 0)
            rej  = r.get('rejected', False)
            font = r.get('font') or ''
            lbl  = f"IoU={iou:.3f}  S={sur:.3f}  D={def_:.3f}"
            if rej:
                lbl += '\n[REJECTED]'
            if font:
                lbl += f'\n{font[:24]}'
            ax.set_xlabel(lbl, fontsize=6)

        hl     = (name == winner)
        colour = '#00cc44' if hl else '#888888'
        tag    = ROTATE_NOTE if rotated else ''
        title  = (f'★ {name}  (WINNER){tag}' if hl else f'{name}{tag}')
        for spine in ax.spines.values():
            spine.set_edgecolor(colour)
            spine.set_linewidth(2.5 if hl else 0.8)
        ax.set_title(title, fontsize=7, pad=2, color=colour,
                     fontweight='bold' if hl else 'normal')
        if canvas is not None:
            ax.set_xticks([]); ax.set_yticks([])


# ---------------------------------------------------------------------------
# Panel 5: cp bar chart
# ---------------------------------------------------------------------------

def _panel_cp(ax, cp_src, cp_win, runs, text, box_aspect):
    cols = np.arange(len(cp_src))
    ax.bar(cols, cp_src, color='#aaaaaa', alpha=0.9, width=1.0, label='Source')
    ax.bar(cols, cp_win, color='#3377cc', alpha=0.55, width=1.0, label='Winner')
    for (s, e) in runs:
        ax.axvline(s - 0.5, color='red',    linestyle='--', linewidth=0.8, alpha=0.8)
        ax.axvline(e + 0.5, color='orange', linestyle='--', linewidth=0.8, alpha=0.8)
    ax.set_title(f'cp (column profile)  "{text}"  |  runs: {runs}', fontsize=7, pad=2)
    ax.set_xlabel('Column', fontsize=6)
    ax.set_ylabel('Ink pixels', fontsize=6)
    ax.tick_params(labelsize=5)
    ax.legend(fontsize=5, loc='upper right')
    # Lock the drawn box to the same width:height ratio as the displayed
    # image panels, so this chart's column axis lines up physically under them.
    ax.set_box_aspect(box_aspect)


# ---------------------------------------------------------------------------
# Panel 6: rp bar chart
# ---------------------------------------------------------------------------

def _panel_rp(ax, rp_src, rp_win, baseline, text, box_aspect):
    rows = np.arange(len(rp_src))
    r = pearson_r(rp_src, rp_win)
    ax.barh(rows, rp_src, color='#aaaaaa', alpha=0.9, height=1.0, label='Source')
    ax.barh(rows, rp_win, color='#cc5533', alpha=0.55, height=1.0, label='Winner')
    ax.axhline(baseline, color='blue', linestyle='-', linewidth=1.2,
               label=f'Baseline row {baseline}')
    ax.invert_yaxis()
    ax.set_title(f'rp (row profile)  "{text}"  |  Pearson r = {r:.3f}', fontsize=7, pad=2)
    ax.set_xlabel('Ink pixels', fontsize=6)
    ax.set_ylabel('Row', fontsize=6)
    ax.tick_params(labelsize=5)
    ax.legend(fontsize=5, loc='upper right')
    ax.set_box_aspect(box_aspect)


# ---------------------------------------------------------------------------
# Panel 7: GCC
# ---------------------------------------------------------------------------

def _panel_gcc(fig, gs_row, gcc_result, text):
    ax = fig.add_subplot(gs_row[0])
    if gcc_result is None or not gcc_result.ran:
        ax.text(0.5, 0.5, 'GCC: not run', ha='center', va='center',
                fontsize=9, transform=ax.transAxes)
        ax.axis('off')
        return
    flags = gcc_result.flags
    if not flags:
        ax.text(0.5, 0.5, 'GCC: ran — no AMBIGUOUS flags (CLEAN)',
                ha='center', va='center', fontsize=9,
                color='green', transform=ax.transAxes)
        ax.axis('off')
        return
    lines = [f'GCC result for  "{text}"', '']
    for f in flags:
        bar = '█' * f.sub_wins + '░' * (f.total_fonts - f.sub_wins)
        lines.append(
            f"  char[{f.char_idx}] '{f.original}' → '{f.substitute}' "
            f"  {f.sub_wins}/{f.total_fonts} fonts prefer substitute "
            f"  [{bar}]  {f.verdict}"
        )
    ax.text(0.02, 0.9, '\n'.join(lines), ha='left', va='top',
            fontsize=7.5, family='monospace', transform=ax.transAxes,
            color='#cc2200' if any(f.verdict == 'AMBIGUOUS' for f in flags) else 'black')
    ax.set_facecolor('#fff8f8')
    ax.axis('off')


# ---------------------------------------------------------------------------
# Reconstruction helpers — ALWAYS operate on the TRUE, un-rotated crop
# ---------------------------------------------------------------------------

def _run_all_methods(text, src_bin, tw, th):
    from ocr_render_verify.reconstruction import gpa_word, baseline_x_word, reconstruct_word
    from ocr_render_verify.fonts import FONT_PATHS
    from ocr_render_verify.config import CFG
    TR = CFG.hybrid.triple_reject_threshold
    results = {}

    canvas_gpa, _ = gpa_word(text, src_bin, tw, th, font_paths=FONT_PATHS)
    if canvas_gpa is not None:
        iou, sur, def_ = iou_triple(src_bin, canvas_gpa)
        rej = TR is not None and (sur > TR or def_ > TR)
        results['GPA'] = dict(canvas=canvas_gpa, iou=iou, sur=sur, def_=def_, font=None, rejected=rej)
    else:
        results['GPA'] = dict(canvas=None, iou=0.0, sur=0.0, def_=0.0, font=None, rejected=False)

    canvas_bl, _ = baseline_x_word(text, src_bin, tw, th, font_paths=FONT_PATHS)
    if canvas_bl is not None:
        iou, sur, def_ = iou_triple(src_bin, canvas_bl)
        rej = TR is not None and (sur > TR or def_ > TR)
        results['GPA_BL'] = dict(canvas=canvas_bl, iou=iou, sur=sur, def_=def_, font=None, rejected=rej)
    else:
        results['GPA_BL'] = dict(canvas=None, iou=0.0, sur=0.0, def_=0.0, font=None, rejected=False)

    best = dict(canvas=None, iou=-1.0, sur=0.0, def_=0.0, font=None, rejected=False)
    for fp in FONT_PATHS:
        canvas_n, iou, sur, def_ = reconstruct_word(text, src_bin, tw, th, fp, 128)
        rej = TR is not None and (sur > TR or def_ > TR)
        if not rej and iou > best['iou']:
            best = dict(canvas=canvas_n, iou=iou, sur=sur, def_=def_,
                        font=os.path.basename(fp), rejected=False)
    if best['canvas'] is None:
        for fp in FONT_PATHS:
            canvas_n, iou, sur, def_ = reconstruct_word(text, src_bin, tw, th, fp, 128)
            if iou > best['iou']:
                best = dict(canvas=canvas_n, iou=iou, sur=sur, def_=def_,
                            font=os.path.basename(fp), rejected=True)
    results['NMw'] = best
    return results


def _pick_winner(method_results):
    from ocr_render_verify.config import CFG
    TR = CFG.hybrid.triple_reject_threshold
    best_name, best_iou = None, -1.0
    for name, r in method_results.items():
        if r['canvas'] is None or r.get('rejected') and TR is not None:
            continue
        if r['iou'] > best_iou:
            best_iou, best_name = r['iou'], name
    if best_name is None:
        for name, r in method_results.items():
            if r['canvas'] is not None and r['iou'] > best_iou:
                best_iou, best_name = r['iou'], name
    return best_name


# ---------------------------------------------------------------------------
# Main inspector
# ---------------------------------------------------------------------------

def inspect(source_path, extraction_path, word_idx_or_text,
            run_gcc_flag=False, allow_rotate=True, out_dir=OUT_DIR):
    import sys
    sys.path.insert(0, _ROOT)

    from ocr_render_verify._imaging import (binarise, detect_background,
                                cp, cp_runs, rp, baseline_row)
    from ocr_render_verify.certification import run_gcc

    source_img  = Image.open(source_path).convert('RGB')
    source_arr  = np.array(source_img)
    ph, pw      = source_arr.shape[:2]
    source_gray = source_arr.mean(axis=2).astype(np.uint8)

    with open(extraction_path, encoding='utf-8') as f:
        ext = json.load(f)
    words_list = ext if isinstance(ext, list) else ext.get('words', [])

    if isinstance(word_idx_or_text, int):
        if word_idx_or_text >= len(words_list):
            raise IndexError(f"Word index {word_idx_or_text} out of range "
                             f"(document has {len(words_list)} words)")
        word_idx   = word_idx_or_text
        word_entry = words_list[word_idx]
    else:
        matches = [(i, w) for i, w in enumerate(words_list)
                   if w.get('text', '') == word_idx_or_text]
        if not matches:
            raise ValueError(f"Text '{word_idx_or_text}' not found.")
        word_idx, word_entry = matches[0]
        if len(matches) > 1:
            print(f"  Note: '{word_idx_or_text}' appears {len(matches)} times; "
                  f"using first (idx {word_idx}).")

    text   = word_entry['text']
    bbox_n = word_entry['bbox_norm']
    print(f"\nInspecting word {word_idx}: '{text}'")
    print(f"  bbox_norm = {[round(v,4) for v in bbox_n]}")

    from ocr_render_verify.preprocessing.tight_bbox import add_tight_bboxes
    unit  = add_tight_bboxes([dict(word_entry)], source_arr, pw, ph)[0]
    tbox_n = unit.get('tbox', bbox_n)
    x0 = round(tbox_n[0]*pw); y0 = round(tbox_n[1]*ph)
    x1 = round(tbox_n[2]*pw); y1 = round(tbox_n[3]*ph)
    tw, th_w = max(1, x1-x0), max(1, y1-y0)   # TRUE tbox pixel dims — never altered
    print(f"  tbox_norm = {[round(v,4) for v in tbox_n]}")

    source_crop = source_arr[y0:y1, x0:x1]
    gray_crop   = source_gray[y0:y1, x0:x1]
    dark_bg     = detect_background(gray_crop, x0, y0, source_gray, pw, ph)
    bin_crop    = binarise(gray_crop, dark_background=dark_bg)
    print(f"  pixels    = {tw}×{th_w}  ar={tw/th_w:.2f}  bg={'dark' if dark_bg else 'light'}")

    print("  Running GPA, GPA_BL, NMw ...")
    method_results = _run_all_methods(text, bin_crop, tw, th_w)   # TRUE crop, always
    winner         = _pick_winner(method_results)
    print(f"  Winner: {winner}  IoU={method_results.get(winner,{}).get('iou',0):.4f}")

    # ── Decide display rotation (visualisation only — see module docstring) ──
    rotate_display = allow_rotate and (th_w > tw)
    if rotate_display:
        disp_tw, disp_th = th_w, tw
        print(f"  ⚠ DISPLAY ROTATED 90° CCW for readability — native tbox is "
              f"portrait ({tw}×{th_w}px, ar={tw/th_w:.2f}). VISUALISATION ONLY: "
              f"every number above (IoU, S, D, bg) was computed on the TRUE, "
              f"un-rotated crop ({tw}×{th_w}px) — only the saved image is "
              f"rotated, shown here as {disp_tw}×{disp_th}px. Use --no-rotate "
              f"to disable.")
    else:
        disp_tw, disp_th = tw, th_w

    source_crop_disp = _rotate90_ccw(source_crop) if rotate_display else source_crop
    bin_crop_disp    = _rotate90_ccw(bin_crop)    if rotate_display else bin_crop

    win_canvas = method_results.get(winner or 'GPA', {}).get('canvas')
    win_canvas = win_canvas if win_canvas is not None else np.zeros_like(bin_crop, dtype=bool)
    win_canvas_disp = _rotate90_ccw(win_canvas) if rotate_display else win_canvas

    # cp/rp/runs/baseline are used only by the chart panels in this tool, so
    # computing them directly from the DISPLAY-oriented arrays keeps the
    # charts perfectly consistent with whatever orientation is actually shown.
    cp_src = cp(bin_crop_disp)
    bl     = baseline_row(bin_crop_disp)
    cp_win = cp(win_canvas_disp)
    rp_src = rp(bin_crop_disp)
    rp_win = rp(win_canvas_disp)
    max_cp = cp_src.max()
    is_ink = cp_src > 0.05 * max(max_cp, 1)
    runs   = cp_runs(is_ink)

    gcc_result = None
    if run_gcc_flag:
        print("  Running GCC ...")
        gcc_result = run_gcc(word_idx, text, bin_crop, th_w)   # TRUE crop, always
        verdict = 'AMBIGUOUS' if gcc_result.is_ambiguous else 'CLEAN'
        print(f"  GCC: {verdict}  ({len(gcc_result.flags)} flag(s))")

    # ── Figure layout ─────────────────────────────────────────────────────
    # All image panels preserve the DISPLAYED aspect ratio (no distortion).
    panel_w, panel_h = _panel_dims(disp_tw, disp_th)
    box_aspect = disp_th / disp_tw

    fig_w = max(8.0, min(18.0, 4 * panel_w + 1.5))

    row_heights = [
        panel_h + 0.3,   # Row 0: source / binary crops (4 panels)
        panel_h + 0.3,   # Row 1: bbox / tbox overlay
        panel_h + 0.6,   # Row 2: reconstruction methods (3 panels + labels)
        panel_h + 0.6,   # Row 3: cp bar chart
        panel_h + 0.6,   # Row 4: rp bar chart
    ]
    if gcc_result and gcc_result.ran:
        row_heights.append(1.5)

    title_h = 0.65 + (0.40 if rotate_display else 0.0)   # suptitle (+ banner)
    total_h = title_h + sum(row_heights)
    fig = plt.figure(figsize=(fig_w, total_h), facecolor='white')

    suptitle_lines = [
        f'Word Inspector  —  [{word_idx}] "{text}"  |  {os.path.basename(source_path)}',
        f'bbox: {[round(v,4) for v in bbox_n]}   tbox: {[round(v,4) for v in tbox_n]}',
        f'TRUE size: {tw}×{th_w}px  ar={tw/th_w:.2f}  bg: {"dark" if dark_bg else "light"}  winner: {winner or "none"}',
    ]
    if rotate_display:
        suptitle_lines.append(f'displayed size: {disp_tw}×{disp_th}px (rotated 90° CCW for readability)')
    fig.suptitle('\n'.join(suptitle_lines), fontsize=8, y=0.995, va='top', family='monospace')

    if rotate_display:
        fig.text(0.5, 1 - (0.62 / total_h),
                 '⚠  DISPLAY ROTATED 90° FOR READABILITY  —  the native tbox is '
                 'portrait (taller than wide). This is NOT the word\'s true '
                 'reading orientation — it is a visual convenience only. Every '
                 'computed metric reflects the TRUE, un-rotated crop.',
                 ha='center', va='top', fontsize=7.5, color='white',
                 fontweight='bold', transform=fig.transFigure,
                 bbox=dict(facecolor='#cc3300', edgecolor='none',
                          boxstyle='round,pad=0.4'))

    gs_top = 1 - title_h / total_h
    gs = gridspec.GridSpec(len(row_heights), 1,
                           figure=fig, hspace=0.45,
                           height_ratios=row_heights,
                           top=gs_top, bottom=0.03,
                           left=0.03, right=0.98)

    zoom = max(2, min(20, round(150 / min(disp_tw, disp_th))))

    gs0 = gridspec.GridSpecFromSubplotSpec(1, 4, subplot_spec=gs[0], wspace=0.05)
    _panel_crops(fig, gs0, source_crop_disp, bin_crop_disp, dark_bg,
                disp_tw, disp_th, rotate_display, zoom=zoom)

    gs1 = gridspec.GridSpecFromSubplotSpec(1, 1, subplot_spec=gs[1])
    _panel_bbox(fig, gs1, source_crop_disp, bbox_n, tbox_n, rotate_display)

    gs2 = gridspec.GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[2], wspace=0.10)
    _panel_methods(fig, gs2, method_results, winner, rotate_display)

    ax_cp = fig.add_subplot(gs[3])
    _panel_cp(ax_cp, cp_src, cp_win, runs, text, box_aspect)

    ax_rp = fig.add_subplot(gs[4])
    _panel_rp(ax_rp, rp_src, rp_win, bl, text, box_aspect)

    if gcc_result and gcc_result.ran:
        gs5 = gridspec.GridSpecFromSubplotSpec(1, 1, subplot_spec=gs[5])
        _panel_gcc(fig, gs5, gcc_result, text)

    os.makedirs(out_dir, exist_ok=True)
    safe_text = text.replace('/', '_').replace('\\', '_').replace(':', '_')
    fname     = f'inspect_{safe_text}_{word_idx}.png'
    out_path  = os.path.join(out_dir, fname)
    fig.savefig(out_path, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close(fig)
    print(f"  Saved → {fname}")
    return out_path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def list_words(extraction_path):
    with open(extraction_path, encoding='utf-8') as f:
        ext = json.load(f)
    words = ext if isinstance(ext, list) else ext.get('words', [])
    print(f"\n{len(words)} words in {os.path.basename(extraction_path)}:\n")
    for i, w in enumerate(words):
        bn   = w.get('bbox_norm', [])
        tags = ', '.join(w.get('tags', []))
        print(f"  [{i:4d}]  '{w['text']}'  {[round(v,3) for v in bn]}"
              + (f"  [{tags}]" if tags else ''))


def main():
    ap = argparse.ArgumentParser(
        description='Word inspector — visual report for one word.'
    )
    ap.add_argument('--doc', default='test_doc', choices=list(DOCS.keys()))
    ap.add_argument('--word-idx',  type=int, default=None)
    ap.add_argument('--word-text', type=str, default=None)
    ap.add_argument('--gcc',  action='store_true')
    ap.add_argument('--no-rotate', action='store_true',
                    help='Disable automatic 90° display rotation of portrait tboxes')
    ap.add_argument('--list-words', action='store_true')
    ap.add_argument('--image',      default=None)
    ap.add_argument('--extraction', default=None)
    args = ap.parse_args()

    doc        = DOCS[args.doc]
    image_path = args.image or doc['image']
    ext_path   = args.extraction or doc['extraction']

    for path, label in [(image_path, 'image'), (ext_path, 'extraction JSON')]:
        if not os.path.exists(path):
            sys.exit(f"Error: {label} not found: {path}")

    if args.list_words:
        list_words(ext_path)
        return

    if args.word_idx is None and args.word_text is None:
        ap.error("Specify --word-idx or --word-text")

    identifier = args.word_idx if args.word_idx is not None else args.word_text
    out = inspect(image_path, ext_path, identifier,
                  run_gcc_flag=args.gcc, allow_rotate=not args.no_rotate)
    print(f"\nDev visual saved: {out}")


if __name__ == '__main__':
    main()
