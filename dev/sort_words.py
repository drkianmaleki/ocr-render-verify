"""
dev/sort_words.py
==================
Page-wide triage tool: run reconstruction across a full document and display
every word ranked from worst to best by IoU triple.

Words with the most severe reconstruction problems appear at the top — use
this to decide which words to inspect in detail with word_inspector.py.

Operates on pre-computed extraction JSON files (same pattern as
word_inspector.py). Does NOT perform live Tesseract extraction.

Usage (from ocr-render-verify/):
    python dev/sort_words.py                          # default: test_doc (the synthetic page)
    python dev/sort_words.py --doc test_doc --top 20
    python dev/sort_words.py --doc source2            # local-only preset, inputs not distributed

Output:
    Console table (worst words first)
    dev/results/sort_words_{doc}.png  — colour-coded visual table
        red   = IoU < 0.40  (severe)
        amber = IoU < 0.60  (moderate)
        green = IoU ≥ 0.60  (acceptable)

Reconstruction mode: NM line-level only (line_method='NM', word_methods=[]).
This is intentionally lightweight — the goal is rapid triage across all words,
not best-possible reconstruction. Use word_inspector.py for full-pipeline
inspection of individual words flagged here.
"""

import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ocr_render_verify import reconstruct
from ocr_render_verify.fonts import FONT_PATHS

# ---------------------------------------------------------------------------
# Document presets — mirrors word_inspector.py
# ---------------------------------------------------------------------------
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)

# ORV_DEV_SOURCE / ORV_DEV_RESULTS redirect the two working folders (the test suite
# points them at a temporary directory so a test run never writes into the checkout).
_SRC = os.environ.get('ORV_DEV_SOURCE') or os.path.join(_ROOT, 'dev', 'source')
_RES = os.environ.get('ORV_DEV_RESULTS') or os.path.join(_ROOT, 'dev', 'results')

# 'source2' is a local-only preset: its inputs are not distributed with this repository.
DOCS = {
    'test_doc': {
        'image':      os.path.join(_SRC, 'test_doc_v1_300dpi.png'),
        'extraction': os.path.join(_RES, 'stage3_pymupdf.json'),
    },
    'source2': {
        'image':      os.path.join(_ROOT, 'dev', 'source', 'source-2.png'),
        'extraction': os.path.join(_ROOT, 'dev', 'results', 'source-2_tesseract_word.json'),
    },
}

OUT_DIR = _RES

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
ap = argparse.ArgumentParser(
    description='Page-wide word triage — rank all words by IoU worst-first.'
)
ap.add_argument('--doc', default='test_doc', choices=list(DOCS.keys()),
                help='Document preset (default: test_doc)')
ap.add_argument('--top', type=int, default=40,
                help='Number of worst words to show in console + image (default: 40)')
args = ap.parse_args()

doc        = DOCS[args.doc]
image_path = doc['image']
ext_path   = doc['extraction']

for path, label in [(image_path, 'image'), (ext_path, 'extraction JSON')]:
    if not os.path.exists(path):
        sys.exit(f"Error: {label} not found: {path}\n"
                 f"Run the appropriate Stage 3 script first.")

# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
print(f"Document : {args.doc}")
print(f"Image    : {os.path.basename(image_path)}")
print(f"Units    : {os.path.basename(ext_path)}")
print(f"Fonts    : {len(FONT_PATHS)} bundled fonts")
print()

with open(ext_path, encoding='utf-8') as f:
    ext = json.load(f)

# Extraction JSONs may be a bare list or have a 'units' key (pre-reconstruction
# input) or a 'words' key (post-reconstruction output). We always want the
# raw extracted units as reconstruct() input.
if isinstance(ext, list):
    units = ext
elif 'units' in ext:
    units = ext['units']
else:
    units = ext.get('words', [])

source_arr = np.array(Image.open(image_path).convert('RGB'))
W = source_arr.shape[1]
H = source_arr.shape[0]
print(f"Loaded {len(units)} units  ({W}×{H}px)")

# ---------------------------------------------------------------------------
# Reconstruct — NM only, no hybrid
# ---------------------------------------------------------------------------
print("Running NM reconstruction (word-level, no hybrid)...")
result = reconstruct(
    units,
    source_img=source_arr,
    line_method='NM',
    word_methods=[],
)
print(f"Page IoU : {result.page_iou.iou:.4f}  "
      f"Surplus: {result.page_iou.surplus:.4f}  "
      f"Deficit: {result.page_iou.deficit:.4f}")
print()

# ---------------------------------------------------------------------------
# Sort — IoU ascending (worst first), surplus/deficit as tiebreakers
# ---------------------------------------------------------------------------
words = sorted(
    result.words,
    key=lambda w: (w.iou_tight.iou, -w.iou_tight.surplus, -w.iou_tight.deficit)
)

print(f"{'Rank':<5} {'Text':<22} {'IoU':>6} {'Surplus':>8} {'Deficit':>8}  {'Size'}")
print('─' * 72)
for rank, w in enumerate(words[:args.top], 1):
    t  = w.iou_tight
    tb = w.tbox
    x0 = round(tb[0] * W);  y0 = round(tb[1] * H)
    x1 = round(tb[2] * W);  y1 = round(tb[3] * H)
    print(f"{rank:<5} {w.text:<22} {t.iou:>6.3f} {t.surplus:>8.3f} "
          f"{t.deficit:>8.3f}  {x1-x0}×{y1-y0}px  y={y0}")

# ---------------------------------------------------------------------------
# Visual colour-coded table
# ---------------------------------------------------------------------------
try:
    fnt  = ImageFont.truetype(
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 13)
    fnts = ImageFont.truetype(
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 11)
except Exception:
    fnt = fnts = ImageFont.load_default()

ROW_H   = 18
PAD     = 6
COLS    = [40, 200, 70, 80, 80, 150]
HEADERS = ['Rank', 'Text', 'IoU', 'Surplus', 'Deficit', 'Size / y']

N       = min(args.top, len(words))
total_w = sum(COLS) + PAD * (len(COLS) + 1)
total_h = ROW_H * (N + 2) + PAD * 2

img  = Image.new('RGB', (total_w, total_h), (245, 245, 245))
draw = ImageDraw.Draw(img)

def row_y(r):
    return PAD + r * ROW_H

# Header
draw.rectangle([0, 0, total_w, ROW_H + PAD], fill='#2c3e50')
x = PAD
for col_w, header in zip(COLS, HEADERS):
    draw.text((x, PAD // 2 + 2), header, fill='white', font=fnt)
    x += col_w + PAD

for rank, w in enumerate(words[:N], 1):
    t  = w.iou_tight
    tb = w.tbox
    x0 = round(tb[0] * W);  y0 = round(tb[1] * H)
    x1 = round(tb[2] * W);  y1 = round(tb[3] * H)

    bg = ('#ffe5e5' if t.iou < 0.40 else
          '#fff3e0' if t.iou < 0.60 else
          '#f1f8e9')
    ry = row_y(rank)
    draw.rectangle([0, ry, total_w, ry + ROW_H - 1], fill=bg)

    iou_col = ('#c0392b' if t.iou < 0.40 else
               '#e67e22' if t.iou < 0.60 else '#27ae60')
    sur_col = '#e74c3c' if t.surplus > 0.30 else '#2c3e50'
    def_col = '#e74c3c' if t.deficit > 0.30 else '#2c3e50'

    vals  = [str(rank), w.text,
             f'{t.iou:.3f}', f'{t.surplus:.3f}', f'{t.deficit:.3f}',
             f'{x1-x0}×{y1-y0}  y={y0}']
    cols_color = ['#2c3e50', '#2c3e50', iou_col, sur_col, def_col, '#7f8c8d']

    x = PAD
    for col_w, val, col in zip(COLS, vals, cols_color):
        draw.text((x, ry + 2), val, fill=col, font=fnts)
        x += col_w + PAD

# Footer
ry = row_y(N + 1)
draw.rectangle([0, ry, total_w, ry + ROW_H], fill='#ecf0f1')
draw.text(
    (PAD, ry + 2),
    f"Total: {len(words)} words   "
    f"Page IoU={result.page_iou.iou:.4f}  "
    f"Surplus={result.page_iou.surplus:.4f}  "
    f"Deficit={result.page_iou.deficit:.4f}",
    fill='#2c3e50', font=fnts,
)

os.makedirs(OUT_DIR, exist_ok=True)
out_path = os.path.join(OUT_DIR, f'sort_words_{args.doc}.png')
img.save(out_path)
print(f"\nVisual table → {out_path}")
print(f"Inspect flagged words with:")
print(f"  python dev/word_inspector.py --doc {args.doc} --word-idx N")
