"""
ocr_render_verify — Conservative binary certifier for OCR output quality
====================================================

Orientation handling
--------------------
* Unified orientation pipeline — horizontal and vertical words go through
  exactly the same NM / GPA / NMw algorithms.  Before each word (or line)
  is processed its source crop is rotated to canonical (0°) space; after
  reconstruction the canvas is rotated back and placed on the page.
* use_hybrid / method_order replaced by two independent flags:
      line_method   controls step [4] (line-level NM)
      word_methods  controls step [5] (per-word hybrid)
* reconstruct_oriented_words no longer called (kept in orientation.py for compat).

Rotation convention
-------------------
orientation_deg θ = text rotated θ° CW from horizontal.
To canonical:  np.rot90(arr, k=θ//90, axes=(0,1))
To restore:    np.rot90(arr, k=(4−θ//90)%4, axes=(0,1))

    θ=0°   k_to_canon=0  k_back=0
    θ=90°  k_to_canon=1  k_back=3
    θ=180° k_to_canon=2  k_back=2
    θ=270° k_to_canon=3  k_back=1
"""

from __future__ import annotations
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import numpy as np
from PIL import Image

from ocr_render_verify.types import (TextUnit, Unit, IouTriple, WordResult,
                          RegionResult, ReconResult, ZERO_IOU,
                          CharPositions, GccFlag, GccWordResult)
from ocr_render_verify.codes import OcrRenderVerifySchemaError, describe, E_CODES, A_CODES, C_CODES
from ocr_render_verify.io import load_units, _ingest
from ocr_render_verify.preprocessing.tight_bbox import add_tight_bboxes, resolve_bbox_overlaps
from ocr_render_verify.preprocessing.line_grouping import group_lines
from ocr_render_verify.reconstruction.nm import reconstruct_line, text_mask, mask_iou, coverage
from ocr_render_verify.metrics.matching import match, MatchResult, MatchedPair
from ocr_render_verify.metrics.pixel import (page_iou, compute_region_metrics,
                           compute_word_metrics, InkProfiles, compute_profiles)
from ocr_render_verify.preprocessing.orientation import add_orientations, split_by_orientation
from ocr_render_verify.config import CFG

__version__ = '0.16.20'

# ---------------------------------------------------------------------------
# Rotation helpers
# ---------------------------------------------------------------------------

def _k_to_canon(deg: int) -> int:
    """k for np.rot90 to rotate deg-oriented source to canonical 0 deg."""
    return (deg // 90) % 4

def _k_back(deg: int) -> int:
    """k for np.rot90 to rotate canonical 0 deg back to deg orientation."""
    return (4 - _k_to_canon(deg)) % 4

def _rot_shape(H: int, W: int, k: int):
    """Shape after k-step np.rot90."""
    return (W, H) if k % 2 == 1 else (H, W)

def _rot_arr(arr: np.ndarray, k: int) -> np.ndarray:
    """Rotate a 2-D or 3-D array by k x 90deg CCW (axes 0 and 1)."""
    return arr if k == 0 else np.rot90(arr, k=k, axes=(0, 1))

def _bbox_rotate(bbox: list, k: int) -> list:
    """
    Transform normalised bbox [x0,y0,x1,y1] through a k-step CCW rotation.

    Derivation for (H,W) -> (W,H) under k=1:
        Old pixel (col=c, row=r) -> New (col'=r, row'=W-1-c).
        Normalised: k=1 -> [y0, 1-x1, y1, 1-x0]
                    k=2 -> [1-x1, 1-y1, 1-x0, 1-y0]
                    k=3 -> [1-y1, x0, 1-y0, x1]
    """
    x0, y0, x1, y1 = bbox
    if   k == 0: return [x0,     y0,     x1,     y1    ]
    elif k == 1: return [y0,   1-x1,     y1,   1-x0    ]
    elif k == 2: return [1-x1, 1-y1,   1-x0,   1-y0    ]
    else:        return [1-y1,   x0,   1-y0,     x1    ]


# ---------------------------------------------------------------------------
# Main reconstruct function
# ---------------------------------------------------------------------------

def reconstruct(
        units:             Union[str, Path, List[Any]],
        source_img:        Union[str, Image.Image, np.ndarray],
        regions:           Optional[Dict[str, List[float]]] = None,
        orientation_steps: int  = None,
        render_threshold:  int  = None,
        line_method:       str  = 'NM',
        word_methods:      Optional[List[str]] = None,
        run_gcc:           bool = False,
        verbose:           bool = True,
) -> ReconResult:
    """
    Reconstruct a document page from extracted TextUnits.

    line_method : 'NM' | 'none'
        'NM'   — run Nelder-Mead line reconstruction for all orientations.
        'none' — skip; recon_full starts empty (useful for word_methods=only runs).

    word_methods : list | None
        Per-word methods tried in order; highest IoU wins.
        Valid entries: 'GPA', 'NMw'.
        None   -> default ['GPA', 'NMw']
        []     -> skip per-word pass
        Examples: ['NMw'], ['NMw', 'GPA'], ['GPA']

    run_gcc : bool (default False)
        Run Glyph Confusability Check after reconstruction.
        Adds GccWordResult entries to result.gcc_results and prints
        AMBIGUOUS flags to the terminal.  Off by default because it adds
        significant runtime (20-font voting for every confusable character).

    Both line_method and word_methods apply identically to words at any
    orientation (0/90/180/270).
    """
    import time as _time

    def _p(*a, **kw):
        if verbose: print(*a, **kw, flush=True)

    def _done(t0):
        if verbose: print(f'  {(_time.perf_counter()-t0)*1000:.0f} ms', flush=True)

    # ── resolve defaults ──────────────────────────────────────────────────
    if orientation_steps is None:
        orientation_steps = CFG.orientation.steps
    if render_threshold is None:
        render_threshold = CFG.reconstruction.render_threshold

    if line_method not in ('NM', 'none'):
        raise ValueError("line_method must be 'NM' or 'none'")
    if word_methods is None:
        word_methods = ['GPA', 'GPA_BL', 'NMw']
    else:
        word_methods = [m.strip() for m in word_methods]
        if word_methods == ['none']:
            word_methods = []
        invalid = [m for m in word_methods if m not in ('GPA', 'NMw', 'GPA_BL')]
        if invalid:
            raise ValueError(f"Unknown word_method(s) {invalid}. Valid: GPA, GPA_BL, NMw")

    # ── [1] load source ───────────────────────────────────────────────────
    _p('  [1] loading source image...', end='  ')
    t0 = _time.perf_counter()
    if isinstance(source_img, str):
        source_arr = np.array(Image.open(source_img).convert('RGB'))
    elif isinstance(source_img, Image.Image):
        source_arr = np.array(source_img.convert('RGB'))
    else:
        source_arr = np.asarray(source_img)
        if source_arr.ndim == 2:
            source_arr = np.stack([source_arr]*3, axis=2)
    page_h, page_w = source_arr.shape[:2]
    _p(f'{page_w}x{page_h}px', end='  ')
    _done(t0)

    # ── ingest: the one door ─────────────────────────────────────────────
    # Accepts a path, a list of dicts, or a list of Units; all three are
    # validated, stripped to the two contract keys, and copied into ocr-render-verify's own
    # Unit objects. Units that fail a check arrive already carrying an AMBIGUOUS
    # verdict and an A-code; they are held aside rather than examined.
    all_units = _ingest(units)
    live_units = [u for u in all_units if u.certifiable]
    n_abstained_at_door = len(all_units) - len(live_units)
    if n_abstained_at_door:
        _p(f'  [0] {n_abstained_at_door} unit(s) abstained at the door '
           f'(AMBIGUOUS, not examined)')

    # SHIM — DELETE AT STEP 6.
    # The pipeline below still reads units as dicts at ~81 sites. These dicts are
    # freshly minted and owned by ocr-render-verify, so the pipeline writing tbox/orientation
    # onto them cannot touch caller data. As Steps 3-6 rebuild orientation.py,
    # nm.py and the metrics to take Unit objects directly, this line shrinks and
    # is finally removed. Tracked in docs/status.md; recorded as decision D-042.
    units = [u.to_dict() for u in live_units]

    # ── [2] tight bboxes ─────────────────────────────────────────────────
    n_words = len(units)
    _p(f'  [2] tight bboxes ({n_words} words)...', end='  ')
    t0 = _time.perf_counter()
    units = add_tight_bboxes(units, source_arr, page_w, page_h)
    units = resolve_bbox_overlaps(units, source_arr, page_w, page_h)
    _p('done', end='  ')
    _done(t0)

    # ── [3] orientation detection ─────────────────────────────────────────
    _p(f'  [3] orientation detection ({n_words} words)...', end='  ')
    t0 = _time.perf_counter()
    units = add_orientations(units, source_arr, page_w, page_h, orientation_steps)
    orientation_buckets = split_by_orientation(units, orientation_steps)
    counts = {a: len(b) for a, b in orientation_buckets.items()}
    _p('done  [' + '  '.join(f'{a}:{n}' for a, n in sorted(counts.items()) if n) + ']',
       end='  ')
    _done(t0)

    # ── shared resources ──────────────────────────────────────────────────
    recon_full      = np.zeros((page_h, page_w), dtype=bool)
    dark_bg_mask    = np.zeros((page_h, page_w), dtype=bool)
    weight_map      = {}
    line_idx_global = 0

    from ocr_render_verify._imaging import binarise as _binarise
    from ocr_render_verify.preprocessing.tight_bbox import detect_background as _detect_bg
    from ocr_render_verify.fonts import get_font_paths as _get_font_paths, verify_fonts as _verify_fonts
    _verify_fonts()
    _font_paths = _get_font_paths()
    _source_gray = np.mean(source_arr, axis=2).astype(np.uint8)

    def _word_iou(src_b, rec_b):
        i = int((src_b & rec_b).sum())
        u = int((src_b | rec_b).sum())
        if u == 0: return 0.0, 0.0, 0.0
        return i/u, int((~src_b & rec_b).sum())/u, int((src_b & ~rec_b).sum())/u

    # ── [4] NM line reconstruction — all orientations ─────────────────────
    if line_method == 'NM':

        for theta, bucket in sorted(orientation_buckets.items()):
            if not bucket:
                continue

            kc = _k_to_canon(theta)
            kb = _k_back(theta)
            rot_H, rot_W = _rot_shape(page_h, page_w, kc)

            # Rotate full source image to canonical space
            src_canon = _rot_arr(source_arr, kc)

            # Build rotated coordinate copies (shallow dicts, rotate bboxes)
            units_rot = []
            for u in bucket:
                u_r = dict(u)
                u_r['tbox'] = _bbox_rotate(
                    u.get('tbox', u['bbox_norm']), kc)
                u_r['bbox_norm'] = _bbox_rotate(u['bbox_norm'], kc)
                units_rot.append(u_r)

            # Group into lines in canonical space
            lines_canon = group_lines(units_rot)
            n_lines = len(lines_canon)
            _p(f'  [4] NM  theta={theta}deg  '
               f'{len(bucket)} words -> {n_lines} lines')

            # Reconstruct each line in canonical space
            recon_canon = np.zeros((rot_H, rot_W), dtype=bool)

            for line_no, line_rot in enumerate(lines_canon, 1):
                for u_r in line_rot:
                    u_r['_line_idx'] = line_idx_global
                if not line_rot:
                    line_idx_global += 1
                    continue

                preview = ' '.join(u['text'] for u in line_rot)[:42]
                _p(f'       line {line_no:>3}/{n_lines}  [{preview}]...', end='  ')
                t0 = _time.perf_counter()

                try:
                    r = reconstruct_line(line_rot, src_canon, rot_W, rot_H,
                                         font_paths=_font_paths,
                                         render_threshold=render_threshold)
                except Exception as e:
                    _p(f'error ({e}) -- skipped')
                    line_idx_global += 1
                    continue

                ly0, ly1, lx0, lx1 = r['line_box']
                lh, lw = r['canvas'].shape
                hf = min(lh, rot_H - ly0)
                wf = min(lw, rot_W - lx0)
                if hf > 0 and wf > 0:
                    recon_canon[ly0:ly0+hf, lx0:lx0+wf] |= r['canvas'][:hf, :wf]

                weight_map[line_idx_global] = r.get('weight', 'regular')
                line_idx_global += 1

                union_px = int((r['src_bin'] | r['canvas']).sum())
                l_sur = r['blue'] / union_px if union_px > 0 else 0.0
                l_def = r['red']  / union_px if union_px > 0 else 0.0
                _p(f'IoU={r["iou"]:.3f} S={l_sur:.3f} D={l_def:.3f}', end='  ')
                _done(t0)

            # Rotate canonical recon back to page space
            recon_full |= _rot_arr(recon_canon, kb)

            # Propagate _line_idx from rotated copies back to original units
            for u_r, u_orig in zip(units_rot, bucket):
                u_orig['_line_idx'] = u_r.get('_line_idx', 0)

    else:
        # line_method == 'none': assign line indices, no reconstruction
        for theta, bucket in sorted(orientation_buckets.items()):
            kc = _k_to_canon(theta)
            units_rot = [dict(u) for u in bucket]
            for u_r in units_rot:
                u_r['tbox'] = _bbox_rotate(
                    u_r.get('tbox', u_r['bbox_norm']), kc)
                u_r['bbox_norm'] = _bbox_rotate(u_r['bbox_norm'], kc)
            for line in group_lines(units_rot):
                for u_r in line:
                    u_r['_line_idx'] = line_idx_global
                weight_map[line_idx_global] = 'regular'
                line_idx_global += 1
            for u_r, u_orig in zip(units_rot, bucket):
                u_orig['_line_idx'] = u_r.get('_line_idx', 0)

    # ── [5] Per-word hybrid pass — all orientations ───────────────────────
    run_hybrid = bool(word_methods)

    if run_hybrid:
        from ocr_render_verify.reconstruction.gpa import gpa_word
        from ocr_render_verify.reconstruction.nm import reconstruct_word

        hybrid_units = [u for u in units if u.get('text', '').strip()]
        n_all = len(hybrid_units)
        _p(f'  [5] hybrid {"+".join(word_methods)}  ({n_all} words, all orientations)')

        _rt = CFG.hybrid.triple_reject_threshold
        _reject_t = float('inf') if _rt is None else float(_rt)

        for word_no, u in enumerate(hybrid_units, 1):
            theta = u.get('orientation_deg', 0)
            kc    = _k_to_canon(theta)
            kb    = _k_back(theta)

            tb  = u.get('tbox', u['bbox_norm'])
            py0 = round(tb[1] * page_h); py1 = round(tb[3] * page_h)
            px0 = round(tb[0] * page_w); px1 = round(tb[2] * page_w)
            if py1 <= py0 or px1 <= px0:
                u['_method'] = 'NM'
                continue

            _p(f'       word {word_no:>4}/{n_all}  "{u["text"][:16]}"...', end='  ')
            t0 = _time.perf_counter()

            # Source crop -> canonical
            src_crop   = source_arr[py0:py1, px0:px1]
            src_canon  = _rot_arr(src_crop, kc)
            tgt_h_c, tgt_w_c = src_canon.shape[:2]
            _gray_c    = np.mean(src_canon, axis=2).astype(np.uint8)
            _dark_c    = _detect_bg(_source_gray[py0:py1, px0:px1], px0, py0,
                                    _source_gray, page_w, page_h)
            src_bin    = _binarise(_gray_c, dark_background=_dark_c)

            # NM baseline -> canonical
            nm_orig   = recon_full[py0:py1, px0:px1]
            nm_canon  = _rot_arr(nm_orig, kc)
            nm_iou, nm_sur, nm_def = _word_iou(src_bin, nm_canon)

            best_c  = nm_canon
            best_iou, best_sur, best_def = nm_iou, nm_sur, nm_def
            winner  = 'NM'

            for _method in word_methods:
                if _method == 'GPA':
                    try:
                        gc, _ = gpa_word(u['text'], src_bin,
                                         tgt_w_c, tgt_h_c,
                                         font_paths=_font_paths)
                        if gc is not None:
                            g_iou, g_sur, g_def = _word_iou(src_bin, gc)
                            if (g_iou > best_iou
                                    and g_sur <= _reject_t
                                    and g_def <= _reject_t):
                                best_iou, best_sur, best_def = g_iou, g_sur, g_def
                                best_c = gc;  winner = 'GPA'
                    except Exception:
                        pass

                elif _method == 'GPA_BL':
                    try:
                        from ocr_render_verify.reconstruction.gpa import baseline_x_word
                        blc, _ = baseline_x_word(u['text'], src_bin,
                                                  tgt_w_c, tgt_h_c,
                                                  font_paths=_font_paths)
                        if blc is not None:
                            bl_iou, bl_sur, bl_def = _word_iou(src_bin, blc)
                            if (bl_iou > best_iou
                                    and bl_sur <= _reject_t
                                    and bl_def <= _reject_t):
                                best_iou, best_sur, best_def = bl_iou, bl_sur, bl_def
                                best_c = blc;  winner = 'GPA_BL'
                    except Exception:
                        pass

                elif _method == 'NMw':
                    for _fp in _font_paths:
                        try:
                            wc, wi, ws, wd = reconstruct_word(
                                u['text'], src_bin,
                                tgt_w_c, tgt_h_c, _fp, render_threshold)
                            if (wc is not None
                                    and wi > best_iou
                                    and ws <= _reject_t
                                    and wd <= _reject_t):
                                best_iou, best_sur, best_def = wi, ws, wd
                                best_c = wc;  winner = 'NMw'
                        except Exception:
                            pass

            # Write improved result back (rotate to original space first)
            if best_c is not nm_canon:
                recon_full[py0:py1, px0:px1] = _rot_arr(best_c, kb)

            u['_method'] = winner
            _p(f'{winner}  IoU={best_iou:.3f} S={best_sur:.3f} D={best_def:.3f}'
               f'  {(_time.perf_counter()-t0)*1000:.0f} ms')

    # ── [6] GCC — Glyph Confusability Check ──────────────────────────────
    gcc_results: List = []
    if run_gcc:
        from ocr_render_verify.certification.gcc import run_gcc as _run_gcc
        from ocr_render_verify._imaging import binarise as _bin
        from ocr_render_verify.preprocessing.tight_bbox import detect_background as _detect_bg

        _p(f'  [6] GCC ({len(units)} words)...', end='\n')
        t0 = _time.perf_counter()
        _src_gray_gcc = np.mean(source_arr, axis=2).astype(np.uint8)
        _n_amb = 0

        for _wi, _unit in enumerate(units):
            _tb = _unit.get('tbox', _unit['bbox_norm'])
            _x0 = max(0, round(_tb[0]*page_w)); _y0 = max(0, round(_tb[1]*page_h))
            _x1 = min(page_w, round(_tb[2]*page_w)); _y1 = min(page_h, round(_tb[3]*page_h))
            if _x1 <= _x0 or _y1 <= _y0:
                continue
            _cg      = _src_gray_gcc[_y0:_y1, _x0:_x1]
            _dark    = _detect_bg(_cg, _x0, _y0, _src_gray_gcc, page_w, page_h)
            _tbin    = _bin(_cg, dark_background=_dark)
            _tgt_h   = _y1 - _y0

            _gwr = _run_gcc(_wi, _unit.get('text', ''), _tbin, _tgt_h)
            # Attach bbox coordinates for visualisation
            _gwr.bbox_norm       = _unit.get('bbox_norm', [0,0,0,0])
            _gwr.tbox = list(_tb)
            gcc_results.append(_gwr)

            for _fl in _gwr.ambiguous_flags:
                _n_amb += 1
                _p(f'       word {_wi+1:>4}/{len(units)}  '
                   f'"{_unit.get("text","")[:16]}"  '
                   f'pos={_fl.char_idx}  '
                   f'{_fl.original}→{_fl.substitute}  '
                   f'{_fl.sub_wins}/{_fl.total_fonts} fonts  '
                   f'⚑ AMBIGUOUS')

        _elapsed = (_time.perf_counter()-t0)*1000
        _p(f'       GCC complete: {_n_amb} flag(s) on '
           f'{sum(1 for g in gcc_results if g.is_ambiguous)} word(s)'
           f'   {_elapsed:.0f} ms')

    # ── [7] Page IoU ──────────────────────────────────────────────────────
    _p('  [7] page IoU...', end='  ')
    t0 = _time.perf_counter()
    p_iou = page_iou(source_arr, recon_full, dark_bg_mask)
    _p(f'done  IoU={p_iou.iou:.4f} S={p_iou.surplus:.4f} D={p_iou.deficit:.4f}',
       end='  ')
    _done(t0)

    # ── [8] Region metrics ────────────────────────────────────────────────
    region_results: Dict[str, RegionResult] = {}
    if regions:
        _p('  [8] region metrics...', end='  ')
        t0 = _time.perf_counter()
        region_results = compute_region_metrics(
            source_arr, recon_full, regions, dark_bg_mask)
        _p('done', end='  ')
        _done(t0)

    # ── [9] Word metrics ──────────────────────────────────────────────────
    word_results: List[WordResult] = []
    _p('  [9] word metrics...', end='  ')
    t0 = _time.perf_counter()
    word_results = compute_word_metrics(
        source_arr, recon_full, units, weight_map, dark_bg_mask)
    if regions:
        for wr in word_results:
            cx = (wr.tbox[0] + wr.tbox[2]) / 2
            cy = (wr.tbox[1] + wr.tbox[3]) / 2
            for name, rr in region_results.items():
                b = rr.bbox_norm
                if b[0] <= cx <= b[2] and b[1] <= cy <= b[3]:
                    rr.words.append(wr);  break
    _p('done', end='  ')
    _done(t0)

    # ── [10] Return ───────────────────────────────────────────────────────
    return ReconResult(
        all_units=all_units,
        page_iou=p_iou,
        page_recon=recon_full,
        source_arr=source_arr,
        regions=region_results,
        words=word_results,
        units=units,
        dark_bg_mask=dark_bg_mask,
        gcc_results=gcc_results,
    )


__all__ = [
    'reconstruct',
    'TextUnit', 'IouTriple', 'WordResult', 'RegionResult', 'ReconResult',
    'CharPositions', 'GccFlag', 'GccWordResult',
    'add_tight_bboxes', 'group_lines', 'reconstruct_line',
    'text_mask', 'mask_iou', 'coverage',
    'match', 'MatchResult', 'MatchedPair',
    'InkProfiles', 'compute_profiles',
]
