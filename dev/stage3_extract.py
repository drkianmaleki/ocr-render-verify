"""
dev/stage3_extract.py
=====================
Stage 3 — Extraction and rasterization.

Runs two extraction engines on test_doc_v1.pdf and rasterizes at six DPIs.
Produces all input data needed by Stage 4 onwards.

Outputs written to dev/source/ and dev/results/:

  dev/source/test_doc_v1_{dpi}dpi.png          — rasterized page at each DPI
  dev/results/stage3_pymupdf.json              — PyMuPDF word extraction
  dev/results/stage3_tesseract_{dpi}dpi.json   — Tesseract output at each DPI
  dev/results/stage3_comparison.json           — agreement rates
  dev/results/stage3_overlay_{dpi}dpi.png      — bbox overlay panel at each DPI

Usage:
    python dev/stage3_extract.py
    python dev/stage3_extract.py --tesseract-cmd "C:/Program Files/Tesseract-OCR/tesseract.exe"
    python dev/stage3_extract.py --skip-tesseract   # PyMuPDF + rasterize only

Colour coding in overlay panels:
    GREEN  — ground truth bbox (from test_doc_v1_ground_truth.json)
    BLUE   — PyMuPDF extracted bbox
    RED    — Tesseract extracted bbox
"""

import argparse
import json
import os
import sys
import time

# Tesseract's OpenMP threads busy-wait. On a machine that is doing anything else, that can
# turn a half-second page into minutes; one thread is plenty for a single page.
os.environ.setdefault('OMP_THREAD_LIMIT', '1')

import fitz                        # PyMuPDF
import numpy as np
from PIL import Image, ImageDraw

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_HERE   = os.path.dirname(os.path.abspath(__file__))
_ROOT   = os.path.dirname(_HERE)
# ORV_DEV_SOURCE / ORV_DEV_RESULTS redirect the two working folders (the test suite
# points them at a temporary directory so a test run never writes into the checkout).
_SRC = os.environ.get('ORV_DEV_SOURCE') or os.path.join(_HERE, 'source')
_RES = os.environ.get('ORV_DEV_RESULTS') or os.path.join(_HERE, 'results')

PDF_PATH = os.path.join(_SRC, 'test_doc_v1.pdf')
GT_PATH  = os.path.join(_SRC, 'test_doc_v1_ground_truth.json')

DPIS = [72, 96, 150, 200, 300, 600]

os.makedirs(_SRC, exist_ok=True)
os.makedirs(_RES, exist_ok=True)

# ---------------------------------------------------------------------------
# IoU helper
# ---------------------------------------------------------------------------

def iou(a, b):
    """Compute IoU between two normalised [x0,y0,x1,y1] boxes."""
    ix0 = max(a[0], b[0]); iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2]); iy1 = min(a[3], b[3])
    inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    ua = (a[2]-a[0]) * (a[3]-a[1])
    ub = (b[2]-b[0]) * (b[3]-b[1])
    union = ua + ub - inter
    return inter / union if union > 0 else 0.0


def best_gt_match(bbox_norm, gt_words):
    """Return (gt_word, iou_score) for the ground truth word with highest IoU."""
    best, best_score = None, 0.0
    for w in gt_words:
        s = iou(bbox_norm, w['bbox_norm'])
        if s > best_score:
            best, best_score = w, s
    return best, best_score


# ---------------------------------------------------------------------------
# Step 1 — PyMuPDF extraction (direct from PDF, no rasterization)
# ---------------------------------------------------------------------------

def extract_pymupdf(doc, page, gt_words):
    """
    Extract words from the PDF using PyMuPDF's text engine.
    Returns a list of TextUnit-compatible dicts plus comparison metadata.
    """
    pw = page.rect.width
    ph = page.rect.height

    raw = page.get_text("words")     # (x0,y0,x1,y1, word, block,line,word_no)
    extracted = []
    for x0, y0, x1, y1, text, *_ in raw:
        if not text.strip():
            continue
        bbox_norm = [x0/pw, y0/ph, x1/pw, y1/ph]
        gt, score = best_gt_match(bbox_norm, gt_words)
        extracted.append({
            'text':       text,
            'bbox_norm':  [round(v, 6) for v in bbox_norm],
            'engine':     'pymupdf',
            'best_gt_text':  gt['text'] if gt else None,
            'best_gt_iou':   round(score, 4) if gt else 0.0,
            'text_match': text == gt['text'] if gt else False,
        })

    matched = [w for w in extracted if w['best_gt_iou'] >= 0.5]
    text_correct = sum(1 for w in matched if w['text_match'])

    summary = {
        'engine':              'pymupdf',
        'page_width_pt':       round(pw, 3),
        'page_height_pt':      round(ph, 3),
        'words_extracted':     len(extracted),
        'words_matched_gt':    len(matched),
        'text_agreement_rate': round(text_correct / len(matched), 4) if matched else 0.0,
        'text_correct':        text_correct,
        'words':               extracted,
    }
    return summary


# ---------------------------------------------------------------------------
# Step 2 — Rasterization
# ---------------------------------------------------------------------------

def rasterize_all(doc, page):
    """Render the PDF page at each DPI and save as PNG."""
    print("\nRasterizing PDF at each DPI...")
    paths = {}
    for dpi in DPIS:
        mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
        pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
        path = os.path.join(_SRC, f'test_doc_v1_{dpi}dpi.png')
        pix.save(path)
        paths[dpi] = path
        w, h = pix.width, pix.height
        print(f"  {dpi:4d} DPI  →  {w}×{h}px  ({os.path.getsize(path)//1024} KB)")
    return paths


# ---------------------------------------------------------------------------
# Step 3 — Tesseract extraction
# ---------------------------------------------------------------------------

def extract_tesseract_dpi(png_path, dpi, gt_words, tesseract_cmd=None):
    """
    Run Tesseract on one PNG and return word-level extraction with comparison.
    """
    try:
        import pytesseract
    except ImportError:
        return None

    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    img = Image.open(png_path).convert('RGB')
    pw_px, ph_px = img.size

    t0 = time.perf_counter()
    data = pytesseract.image_to_data(
        img,
        output_type=pytesseract.Output.DICT,
        config='--psm 11 --oem 3',
    )
    elapsed = time.perf_counter() - t0

    extracted = []
    n = len(data['text'])
    for i in range(n):
        text = data['text'][i].strip()
        conf = int(data['conf'][i])
        if not text or conf < 0:
            continue
        left   = data['left'][i]
        top    = data['top'][i]
        width  = data['width'][i]
        height = data['height'][i]
        bbox_norm = [
            left          / pw_px,
            top           / ph_px,
            (left + width) / pw_px,
            (top + height) / ph_px,
        ]
        gt, score = best_gt_match(bbox_norm, gt_words)
        extracted.append({
            'text':          text,
            'conf':          conf,
            'bbox_norm':     [round(v, 6) for v in bbox_norm],
            'engine':        'tesseract',
            'dpi':           dpi,
            'best_gt_text':  gt['text'] if gt else None,
            'best_gt_iou':   round(score, 4) if gt else 0.0,
            'text_match':    text == gt['text'] if gt and score >= 0.5 else False,
        })

    matched = [w for w in extracted if w['best_gt_iou'] >= 0.5]
    text_correct = sum(1 for w in matched if w['text_match'])

    return {
        'engine':              'tesseract',
        'dpi':                 dpi,
        'elapsed_s':           round(elapsed, 2),
        'image_size_px':       [pw_px, ph_px],
        'words_extracted':     len(extracted),
        'words_matched_gt':    len(matched),
        'text_agreement_rate': round(text_correct / len(matched), 4) if matched else 0.0,
        'text_correct':        text_correct,
        'words':               extracted,
    }


# ---------------------------------------------------------------------------
# Step 4 — Dev visual: bbox overlay panels
# ---------------------------------------------------------------------------

def draw_overlay(png_path, dpi, gt_words, pymupdf_words, tesseract_words=None):
    """
    Composite three sets of bboxes onto the rasterized page:
      GREEN  = ground truth
      BLUE   = PyMuPDF
      RED    = Tesseract (if provided)
    Returns a PIL Image.
    """
    img = Image.open(png_path).convert('RGB')
    draw = ImageDraw.Draw(img)
    pw, ph = img.size

    scale = dpi / 72.0   # points → pixels

    def norm_to_px(bn):
        return (
            int(bn[0] * pw), int(bn[1] * ph),
            int(bn[2] * pw), int(bn[3] * ph),
        )

    # Ground truth — GREEN (draw first so other boxes appear on top)
    for w in gt_words:
        r = norm_to_px(w['bbox_norm'])
        draw.rectangle(r, outline=(0, 180, 60), width=1)

    # PyMuPDF — BLUE
    for w in pymupdf_words:
        r = norm_to_px(w['bbox_norm'])
        draw.rectangle(r, outline=(30, 100, 220), width=1)

    # Tesseract — RED
    if tesseract_words:
        for w in tesseract_words:
            r = norm_to_px(w['bbox_norm'])
            draw.rectangle(r, outline=(210, 40, 40), width=1)

    # Legend strip at bottom
    legend_y = ph - 18
    draw.rectangle([0, legend_y - 2, pw, ph], fill=(255, 255, 255))
    draw.rectangle([4, legend_y, 14, ph - 4], fill=(0, 180, 60))
    draw.text((18, legend_y), 'Ground truth', fill=(0, 0, 0))
    draw.rectangle([100, legend_y, 110, ph - 4], fill=(30, 100, 220))
    draw.text((114, legend_y), 'PyMuPDF', fill=(0, 0, 0))
    if tesseract_words:
        draw.rectangle([185, legend_y, 195, ph - 4], fill=(210, 40, 40))
        draw.text((199, legend_y), 'Tesseract', fill=(0, 0, 0))

    return img


# ---------------------------------------------------------------------------
# Step 5 — Comparison report
# ---------------------------------------------------------------------------

def build_comparison_report(pymupdf_result, tesseract_results):
    """Summarise agreement rates across all engines and DPIs."""
    rows = []

    rows.append({
        'engine':              'pymupdf',
        'dpi':                 'native',
        'words_extracted':     pymupdf_result['words_extracted'],
        'words_matched_gt':    pymupdf_result['words_matched_gt'],
        'text_agreement_rate': pymupdf_result['text_agreement_rate'],
        'text_correct':        pymupdf_result['text_correct'],
    })

    for res in tesseract_results:
        if res is None:
            continue
        rows.append({
            'engine':              'tesseract',
            'dpi':                 res['dpi'],
            'words_extracted':     res['words_extracted'],
            'words_matched_gt':    res['words_matched_gt'],
            'text_agreement_rate': res['text_agreement_rate'],
            'text_correct':        res['text_correct'],
        })

    return {
        'document':   'test_doc_v1',
        'gt_words':   None,   # filled by caller
        'summary':    rows,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description='Stage 3 — extraction and rasterization.')
    ap.add_argument('--tesseract-cmd', default=None,
                    help='Path to tesseract executable (default: system PATH)')
    ap.add_argument('--skip-tesseract', action='store_true',
                    help='Skip Tesseract extraction (PyMuPDF + rasterize only)')
    args = ap.parse_args()

    # ── Checks ───────────────────────────────────────────────────────────
    if not os.path.exists(PDF_PATH):
        sys.exit(f"PDF not found: {PDF_PATH}\nRun: python dev/generate_test_doc.py")
    if not os.path.exists(GT_PATH):
        sys.exit(f"Ground truth not found: {GT_PATH}\nRun: python dev/generate_test_doc.py")

    print(f"Loading ground truth from {os.path.basename(GT_PATH)} ...")
    gt = json.load(open(GT_PATH, encoding='utf-8'))
    gt_words = gt['words']
    print(f"  {len(gt_words)} ground-truth words")

    doc  = fitz.open(PDF_PATH)
    page = doc[0]
    pw_pt = page.rect.width
    ph_pt = page.rect.height
    print(f"  Page: {pw_pt:.2f} × {ph_pt:.2f} pt")

    # ── Step 1: PyMuPDF extraction ────────────────────────────────────────
    print("\n[1] PyMuPDF extraction (direct from PDF) ...")
    pymupdf_result = extract_pymupdf(doc, page, gt_words)
    out_path = os.path.join(_RES, 'stage3_pymupdf.json')
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(pymupdf_result, f, indent=2, ensure_ascii=False)
    rate = pymupdf_result['text_agreement_rate']
    matched = pymupdf_result['words_matched_gt']
    print(f"  Extracted: {pymupdf_result['words_extracted']} words")
    print(f"  Matched gt (IoU ≥ 0.5): {matched}")
    print(f"  Text agreement: {rate*100:.1f}%  "
          f"({pymupdf_result['text_correct']}/{matched})")
    print(f"  Saved → {os.path.basename(out_path)}")

    # ── Step 2: Rasterization ─────────────────────────────────────────────
    print("\n[2] Rasterizing ...")
    png_paths = rasterize_all(doc, page)

    # ── Step 3: Tesseract extraction ──────────────────────────────────────
    tesseract_results = []
    if not args.skip_tesseract:
        print("\n[3] Tesseract extraction ...")
        try:
            import pytesseract
            if args.tesseract_cmd:
                pytesseract.pytesseract.tesseract_cmd = args.tesseract_cmd
            pytesseract.get_tesseract_version()   # quick check
        except Exception as e:
            print(f"  Tesseract not available: {e}")
            print("  Skipping. Re-run with --tesseract-cmd if needed.")
            args.skip_tesseract = True

    if not args.skip_tesseract:
        for dpi in DPIS:
            print(f"  {dpi} DPI ...", end=' ', flush=True)
            res = extract_tesseract_dpi(
                png_paths[dpi], dpi, gt_words,
                tesseract_cmd=args.tesseract_cmd,
            )
            tesseract_results.append(res)
            if res:
                out_t = os.path.join(_RES, f'stage3_tesseract_{dpi}dpi.json')
                with open(out_t, 'w', encoding='utf-8') as f:
                    json.dump(res, f, indent=2, ensure_ascii=False)
                print(f"{res['text_agreement_rate']*100:.1f}% agreement  "
                      f"({res['words_matched_gt']} matched)  {res['elapsed_s']}s")

    # ── Step 4: Overlay panels ────────────────────────────────────────────
    print("\n[4] Generating overlay panels ...")
    pymupdf_words = pymupdf_result['words']
    for dpi in DPIS:
        tess_words = None
        if tesseract_results:
            match = next((r for r in tesseract_results if r and r['dpi'] == dpi), None)
            tess_words = match['words'] if match else None

        overlay = draw_overlay(png_paths[dpi], dpi, gt_words,
                               pymupdf_words, tess_words)

        # Save at 1:1 pixel for low DPIs, downscale high DPIs for manageability
        if dpi >= 300:
            scale = 300 / dpi
            new_w = int(overlay.width * scale)
            new_h = int(overlay.height * scale)
            overlay = overlay.resize((new_w, new_h), Image.LANCZOS)

        out_o = os.path.join(_RES, f'stage3_overlay_{dpi}dpi.png')
        overlay.save(out_o)
        print(f"  {dpi} DPI overlay → {os.path.basename(out_o)}")

    # ── Step 5: Comparison report ─────────────────────────────────────────
    print("\n[5] Writing comparison report ...")
    report = build_comparison_report(pymupdf_result, tesseract_results)
    report['gt_words'] = len(gt_words)
    out_r = os.path.join(_RES, 'stage3_comparison.json')
    with open(out_r, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2)
    print(f"  Saved → {os.path.basename(out_r)}")

    # ── Summary table ─────────────────────────────────────────────────────
    print(f"\n{'─'*60}")
    print(f"  {'Engine':<12} {'DPI':<8} {'Extracted':<12} {'Matched':<10} {'Agreement'}")
    print(f"  {'─'*56}")
    for row in report['summary']:
        print(f"  {'pymupdf' if row['engine']=='pymupdf' else 'tesseract':<12} "
              f"{str(row['dpi']):<8} "
              f"{row['words_extracted']:<12} "
              f"{row['words_matched_gt']:<10} "
              f"{row['text_agreement_rate']*100:.1f}%")
    print(f"{'─'*60}")
    print(f"\nDev visual: open dev/results/stage3_overlay_*dpi.png")
    print("  GREEN=ground truth  BLUE=PyMuPDF  RED=Tesseract")
    print("  Inspect: 8pt text, dark background, single letters,")
    print("           Roman numerals, confusable chars, orientations.")
    print("  Key question: at which DPI does Tesseract start degrading?")

    doc.close()


if __name__ == '__main__':
    main()
