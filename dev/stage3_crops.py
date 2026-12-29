"""
dev/stage3_crops.py
====================
Stage 3 continuation — zoomed crop panels and per-category DPI analysis.

Requires: dev/stage3_extract.py to have been run first.

Generates:
    dev/results/stage3_crop_{region}.png    — zoomed comparison grid per region
    dev/results/stage3_dpi_analysis.json    — per-category agreement at every DPI

Regions covered:
    small_text       — size_pt ≤ 8, orientation 0° (tight spacing + spec lines)
    dark_bg          — dark background section
    gray_bg          — gray background section
    single_letters   — single_letter_upper and single_letter_lower rows
    roman_numerals   — roman_upper and roman_lower rows
    confusable       — LLG, GLYCOL, L0T-001, 1SO-9001, S5ULFATE
    orientation_90   — top-to-bottom block
    orientation_180  — upside-down block
    orientation_270  — bottom-to-top block

Each crop grid shows all 6 DPIs side by side, scaled to the same height,
with GREEN=GT, BLUE=PyMuPDF, RED=Tesseract overlays.

Run from ocr-render-verify/:
    python dev/stage3_crops.py
"""

import json
import os
import sys

from PIL import Image, ImageDraw

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
# ORV_DEV_SOURCE / ORV_DEV_RESULTS redirect the two working folders (the test suite
# points them at a temporary directory so a test run never writes into the checkout).
_SRC = os.environ.get('ORV_DEV_SOURCE') or os.path.join(_HERE, 'source')
_RES = os.environ.get('ORV_DEV_RESULTS') or os.path.join(_HERE, 'results')

DPIS = [72, 96, 150, 200, 300, 600]

GT_PATH      = os.path.join(_SRC, 'test_doc_v1_ground_truth.json')
PYMUPDF_PATH = os.path.join(_RES, 'stage3_pymupdf.json')

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_inputs():
    """Load GT, PyMuPDF result, and all Tesseract DPI results."""
    for path in [GT_PATH, PYMUPDF_PATH]:
        if not os.path.exists(path):
            sys.exit(f"Missing: {path}\nRun: python dev/stage3_extract.py first.")

    gt     = json.load(open(GT_PATH, encoding='utf-8'))
    pymupdf = json.load(open(PYMUPDF_PATH, encoding='utf-8'))

    tess_by_dpi = {}
    for dpi in DPIS:
        p = os.path.join(_RES, f'stage3_tesseract_{dpi}dpi.json')
        if os.path.exists(p):
            with open(p, encoding='utf-8') as _fh:
                tess_by_dpi[dpi] = json.load(_fh)
        else:
            print(f"  Warning: Tesseract {dpi} DPI not found — overlays will skip RED boxes")

    return gt, pymupdf, tess_by_dpi


def region_from_tags(gt_words, *tags):
    """
    Compute the union bounding box of all GT words matching any of the given tags.
    Returns [x0, y0, x1, y1] in normalised coordinates, or None if no words match.
    """
    matching = [
        w for w in gt_words
        if any(t in w.get('tags', []) for t in tags)
    ]
    if not matching:
        return None
    x0 = min(w['bbox_norm'][0] for w in matching)
    y0 = min(w['bbox_norm'][1] for w in matching)
    x1 = max(w['bbox_norm'][2] for w in matching)
    y1 = max(w['bbox_norm'][3] for w in matching)
    return [x0, y0, x1, y1]


def region_from_size(gt_words, max_size, orientation=0):
    """Compute union bbox of GT words at or below max_size pt in given orientation."""
    matching = [
        w for w in gt_words
        if w.get('size_pt', 99) <= max_size
        and w.get('orientation_deg', 0) == orientation
        and 'section_label' not in w.get('tags', [])
    ]
    if not matching:
        return None
    x0 = min(w['bbox_norm'][0] for w in matching)
    y0 = min(w['bbox_norm'][1] for w in matching)
    x1 = max(w['bbox_norm'][2] for w in matching)
    y1 = max(w['bbox_norm'][3] for w in matching)
    return [x0, y0, x1, y1]


def in_region(bn, x0, y0, x1, y1, tol=0.015):
    """True if bbox centre is within the region (with tolerance)."""
    cx = (bn[0] + bn[2]) / 2
    cy = (bn[1] + bn[3]) / 2
    return (x0 - tol) <= cx <= (x1 + tol) and (y0 - tol) <= cy <= (y1 + tol)


# ---------------------------------------------------------------------------
# Crop grid generation
# ---------------------------------------------------------------------------

def make_crop_grid(label, region_norm, gt_words, pymupdf_words, tess_by_dpi,
                   target_h=220, padding=0.015):
    """
    Build a horizontal grid image: one column per DPI, each column is a
    zoomed crop of the region with three bbox overlay layers:
      GREEN  — ground truth
      BLUE   — PyMuPDF
      RED    — Tesseract (if available for that DPI)

    Returns a PIL Image.
    """
    pad = padding
    rx0 = max(0.0, region_norm[0] - pad)
    ry0 = max(0.0, region_norm[1] - pad)
    rx1 = min(1.05, region_norm[2] + pad)   # allow small overflow for GT words at edge
    ry1 = min(1.05, region_norm[3] + pad)

    columns = []

    for dpi in DPIS:
        png = os.path.join(_SRC, f'test_doc_v1_{dpi}dpi.png')
        if not os.path.exists(png):
            continue

        img = Image.open(png).convert('RGB')
        pw_px, ph_px = img.size

        # Pixel crop bounds
        cx0 = max(0, int(rx0 * pw_px))
        cy0 = max(0, int(ry0 * ph_px))
        cx1 = min(pw_px, int(rx1 * pw_px))
        cy1 = min(ph_px, int(ry1 * ph_px))
        crop = img.crop((cx0, cy0, cx1, cy1))
        cw, ch = crop.size
        if cw < 1 or ch < 1:
            continue

        draw = ImageDraw.Draw(crop)
        rw = rx1 - rx0
        rh = ry1 - ry0

        def to_px(bn):
            """Normalised page coords → crop pixel coords."""
            return (
                int((bn[0] - rx0) / rw * cw),
                int((bn[1] - ry0) / rh * ch),
                int((bn[2] - rx0) / rw * cw),
                int((bn[3] - ry0) / rh * ch),
            )

        # Green — ground truth
        for w in gt_words:
            if in_region(w['bbox_norm'], rx0, ry0, rx1, ry1):
                r = to_px(w['bbox_norm'])
                draw.rectangle(r, outline=(0, 190, 70), width=1)

        # Blue — PyMuPDF
        for w in pymupdf_words:
            if in_region(w['bbox_norm'], rx0, ry0, rx1, ry1):
                r = to_px(w['bbox_norm'])
                draw.rectangle(r, outline=(30, 110, 220), width=1)

        # Red — Tesseract
        if dpi in tess_by_dpi:
            for w in tess_by_dpi[dpi].get('words', []):
                if in_region(w['bbox_norm'], rx0, ry0, rx1, ry1):
                    r = to_px(w['bbox_norm'])
                    draw.rectangle(r, outline=(210, 40, 40), width=1)

        # Scale to target height
        scale = target_h / ch
        new_w = max(1, int(cw * scale))
        crop_scaled = crop.resize((new_w, target_h), Image.NEAREST
                                  if dpi <= 96 else Image.LANCZOS)
        columns.append((dpi, crop_scaled))

    if not columns:
        return None

    # Assemble horizontal grid
    label_h   = 16
    gap       = 3
    legend_h  = 14
    total_w   = sum(c.width for _, c in columns) + gap * (len(columns) - 1)
    total_h   = label_h + target_h + legend_h + 4

    grid = Image.new('RGB', (total_w, total_h), (240, 240, 240))
    draw = ImageDraw.Draw(grid)
    x = 0
    for dpi, col in columns:
        # DPI label at top
        lbl = f'{dpi} DPI'
        draw.text((x + col.width // 2 - len(lbl) * 3, 2), lbl, fill=(30, 30, 30))
        grid.paste(col, (x, label_h))
        x += col.width + gap

    # Legend strip
    ly = label_h + target_h + 2
    for colour, name, offset in [
        ((0, 190, 70),   'GT',         0),
        ((30, 110, 220), 'PyMuPDF', 80),
        ((210, 40, 40),  'Tesseract', 170),
    ]:
        draw.rectangle([offset + 2, ly + 2, offset + 11, ly + 11], fill=colour)
        draw.text((offset + 14, ly + 1), name, fill=(30, 30, 30))

    return grid


# ---------------------------------------------------------------------------
# Per-category DPI analysis
# ---------------------------------------------------------------------------

def per_category_analysis(gt_words, tess_by_dpi):
    """
    For each GT tag category and each DPI, compute:
      - n_words: number of GT words in this category
      - n_matched: how many were extracted (IoU ≥ 0.5) by Tesseract
      - n_correct: how many were extracted AND text-correct

    Returns a nested dict: category → dpi → {n_words, n_matched, n_correct, rate}
    """
    # Build GT word index: word_id → word
    gt_index = {w['word_id']: w for w in gt_words}

    # Categories to track
    CATEGORIES = {
        'overall':           lambda w: True,
        'small_text_8pt':    lambda w: w.get('size_pt', 99) <= 8
                                       and w.get('orientation_deg', 0) == 0
                                       and 'section_label' not in w.get('tags', []),
        'dark_background':   lambda w: w.get('dark_background', False),
        'gray_background':   lambda w: 'gray_background' in w.get('tags', []),
        'single_letter':     lambda w: ('single_letter_upper' in w.get('tags', [])
                                        or 'single_letter_lower' in w.get('tags', []))
                                       and len(w['text'].strip('.,;:\'"')) == 1,
        'roman_numeral':     lambda w: ('roman_upper' in w.get('tags', [])
                                        or 'roman_lower' in w.get('tags', []))
                                       and w['text'].strip('.,;:\'"').lower()
                                           in {'i','ii','iii','iv','v','vi','vii','viii','ix','x','xi'},
        'confusable':        lambda w: 'confusable' in w.get('tags', []),
        'orientation_90':    lambda w: w.get('orientation_deg') == 90
                                       and 'orientation_label' not in w.get('tags', []),
        'orientation_180':   lambda w: w.get('orientation_deg') == 180,
        'orientation_270':   lambda w: w.get('orientation_deg') == 270,
        'tight_spacing':     lambda w: 'tight_spacing' in w.get('tags', []),
        'serif_font':        lambda w: 'serif' in w.get('tags', []),
    }

    # GT words per category
    gt_by_cat = {cat: [w for w in gt_words if fn(w)]
                 for cat, fn in CATEGORIES.items()}

    results = {}
    for cat, gt_cat_words in gt_by_cat.items():
        results[cat] = {}
        n_gt = len(gt_cat_words)
        gt_texts = {w['word_id']: w['text'] for w in gt_cat_words}

        for dpi in DPIS:
            if dpi not in tess_by_dpi:
                continue
            tess_words = tess_by_dpi[dpi].get('words', [])

            # For each GT word in category, find best Tesseract match
            n_matched = 0
            n_correct = 0
            for gt_w in gt_cat_words:
                best_iou  = 0.0
                best_text = None
                gt_bn     = gt_w['bbox_norm']
                for tw in tess_words:
                    # Quick bbox overlap check before full IoU
                    tbn = tw['bbox_norm']
                    if (tbn[2] < gt_bn[0] or tbn[0] > gt_bn[2] or
                            tbn[3] < gt_bn[1] or tbn[1] > gt_bn[3]):
                        continue
                    # IoU
                    ix0 = max(gt_bn[0], tbn[0]); iy0 = max(gt_bn[1], tbn[1])
                    ix1 = min(gt_bn[2], tbn[2]); iy1 = min(gt_bn[3], tbn[3])
                    inter = max(0.0, ix1-ix0) * max(0.0, iy1-iy0)
                    ua = (gt_bn[2]-gt_bn[0]) * (gt_bn[3]-gt_bn[1])
                    ub = (tbn[2]-tbn[0])     * (tbn[3]-tbn[1])
                    union = ua + ub - inter
                    s = inter / union if union > 0 else 0.0
                    if s > best_iou:
                        best_iou, best_text = s, tw['text']

                if best_iou >= 0.5:
                    n_matched += 1
                    if best_text == gt_w['text']:
                        n_correct += 1

            rate = round(n_correct / n_gt, 4) if n_gt > 0 else None
            results[cat][dpi] = {
                'n_gt':       n_gt,
                'n_matched':  n_matched,
                'n_correct':  n_correct,
                'rate':       rate,
            }

    return results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("Stage 3 — zoomed crop panels and DPI analysis")
    print("Loading inputs ...")
    gt, pymupdf, tess_by_dpi = load_inputs()
    gt_words      = gt['words']
    pymupdf_words = pymupdf['words']
    print(f"  GT: {len(gt_words)} words")
    print(f"  PyMuPDF: {len(pymupdf_words)} extracted words")
    print(f"  Tesseract DPIs: {sorted(tess_by_dpi.keys())}")

    # ── Define regions ───────────────────────────────────────────────────
    regions = {
        'small_text':     region_from_size(gt_words, max_size=8, orientation=0),
        'dark_bg':        region_from_tags(gt_words, 'dark_background'),
        'gray_bg':        region_from_tags(gt_words, 'gray_background'),
        'single_letters': region_from_tags(gt_words, 'single_letter_upper',
                                           'single_letter_lower'),
        'roman_numerals': region_from_tags(gt_words, 'roman_upper', 'roman_lower'),
        'confusable':     region_from_tags(gt_words, 'confusable', 'gcc_positive'),
        'orientation_90': region_from_tags(gt_words, 'orientation_90'),
        'orientation_180': region_from_tags(gt_words, 'orientation_180'),
        'orientation_270': region_from_tags(gt_words, 'orientation_270'),
        'tight_spacing':  region_from_tags(gt_words, 'tight_spacing'),
    }

    print("\n[1] Generating zoomed crop panels ...")
    generated = []
    for name, region in regions.items():
        if region is None:
            print(f"  {name}: no matching words — skipped")
            continue
        grid = make_crop_grid(name, region, gt_words, pymupdf_words, tess_by_dpi)
        if grid is None:
            print(f"  {name}: could not generate grid — skipped")
            continue
        out = os.path.join(_RES, f'stage3_crop_{name}.png')
        grid.save(out)
        print(f"  {name}: {grid.width}×{grid.height}px → {os.path.basename(out)}")
        generated.append(out)

    # ── Per-category DPI analysis ─────────────────────────────────────────
    print("\n[2] Per-category DPI analysis ...")
    analysis = per_category_analysis(gt_words, tess_by_dpi)

    out_json = os.path.join(_RES, 'stage3_dpi_analysis.json')
    with open(out_json, 'w', encoding='utf-8') as f:
        json.dump(analysis, f, indent=2, ensure_ascii=False)
    print(f"  Saved → {os.path.basename(out_json)}")

    # ── Print agreement table ─────────────────────────────────────────────
    print(f"\n{'─'*72}")
    print(f"  {'Category':<22}", end='')
    for dpi in DPIS:
        if dpi in tess_by_dpi:
            print(f"  {dpi:>5}DPI", end='')
    print()
    print(f"  {'─'*68}")

    for cat, dpi_data in analysis.items():
        if not dpi_data:
            continue
        n_gt = next(iter(dpi_data.values()))['n_gt']
        print(f"  {cat:<22}", end='')
        for dpi in DPIS:
            if dpi not in dpi_data:
                continue
            r = dpi_data[dpi]['rate']
            print(f"  {r*100:6.1f}%" if r is not None else f"  {'N/A':>7}", end='')
        print(f"  (n={n_gt})")

    # ── Key findings ──────────────────────────────────────────────────────
    print(f"\n{'─'*72}")
    print("  Key findings:")

    overall = analysis.get('overall', {})
    if overall:
        dpis_avail = sorted(overall.keys())
        rates = [(d, overall[d]['rate']) for d in dpis_avail if overall[d]['rate'] is not None]

        # Find knee point: first DPI where improvement vs next is < 3%
        knee = None
        for i in range(len(rates) - 1):
            gain = rates[i+1][1] - rates[i][1]
            if gain < 0.03:
                knee = rates[i][0]
                break

        print(f"  Overall agreement:  ", end='')
        for d, r in rates:
            print(f"  {d} DPI → {r*100:.1f}%", end='')
        print()
        if knee:
            print(f"  Diminishing returns after {knee} DPI"
                  f" (next gain < 3 percentage points)")

    # Category-specific notes
    for cat in ['small_text_8pt', 'dark_background', 'single_letter',
                'roman_numeral', 'orientation_90']:
        data = analysis.get(cat, {})
        if not data:
            continue
        rates = [(d, data[d]['rate']) for d in sorted(data)
                 if data[d]['rate'] is not None]
        if rates:
            worst  = min(rates, key=lambda x: x[1])
            best   = max(rates, key=lambda x: x[1])
            gap    = best[1] - worst[1]
            if gap > 0.05:
                print(f"  {cat:<22}: worst {worst[1]*100:.0f}% @ {worst[0]}DPI  "
                      f"best {best[1]*100:.0f}% @ {best[0]}DPI  "
                      f"(gap {gap*100:.0f}pp)")

    print(f"{'─'*72}")
    print(f"\nDev visual inspection checklist:")
    print(f"  Open each stage3_crop_*.png in dev/results/")
    for name in regions:
        print(f"    stage3_crop_{name}.png")
    print(f"\n  For each crop, verify:")
    print(f"    - GREEN boxes (GT) correctly enclose the text")
    print(f"    - BLUE boxes (PyMuPDF) closely match GREEN")
    print(f"    - RED boxes (Tesseract) align from 150 DPI upward")
    print(f"    - At 72 DPI, observe where RED boxes break down first")
    print(f"    - Single-letter and Roman numeral crops: are 1-char bboxes detected?")
    print(f"    - Dark background crop: does Tesseract detect inverted text?")
    print(f"    - Orientation crops: can Tesseract extract rotated words?")


if __name__ == '__main__':
    main()
