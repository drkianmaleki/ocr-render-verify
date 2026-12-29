"""
dev/tbox_overlay.py
===================
Whole-page visual verification of the tbox pass — draws every unit's extractor
bounding box against ocr-render-verify's computed tight box (tbox) on the full source page,
so the entire document can be scanned at once for bad boxes.

WHAT IT EXERCISES (the whole built pipeline, end to end)
--------------------------------------------------------
Unlike word_inspector.py (one word, seven panels, full reconstruction) and
sort_words.py (a ranked crop table driven by reconstruction IoU), this tool runs
*only* the parts of ocr-render-verify that exist through Step 2, and runs them for real:

    1. ADAPTER  ocr_render_verify.adapters.get_adapter(name) runs the extraction engine on the
                source document and WRITES a schema-v1 JSON file to disk. ocr-render-verify does
                not accept a hand-made JSON here — the adapter generates it (D-034).
    2. LOADER   ocr_render_verify.io.load_units reads that JSON back and validates it into
                Unit objects (Step 1: schema E-codes, per-unit A-codes, read-only
                text/bbox_norm).
    3. SHIM     Unit.to_dict() (the D-042 transitional shim) converts each Unit to
                the legacy {text, bbox_norm} dict that the not-yet-migrated tbox
                pass still consumes.
    4. TBOX     ocr_render_verify.preprocessing.tight_bbox.add_tight_bboxes measures the tight
                ink box for every unit from the source raster; resolve_bbox_overlaps
                then resolves fully-contained overlaps (the one sanctioned exception
                to the unit-independence invariant, D-028).
    5. OVERLAY  Every unit is drawn on a copy of the source page: extractor bbox in
                ORANGE, computed tbox in CYAN. Flagged conditions are highlighted.

So a single run tests the loaders, the Unit class, the input contract, the shim,
and the tbox pass together — which is the point.

TWO SOURCE FILES CAN BE INVOLVED
--------------------------------
The engine may run on a different file from the one drawn on. For a born-digital
PDF, PyMuPDF reads boxes from the PDF text layer (--source the .pdf) while the ink
must be measured from a raster of that page (--image the .png). bbox_norm is
normalised to [0,1], so it maps onto any raster of the same page regardless of DPI.
For an image document (Tesseract) the two files are the same.

COLOUR KEY
----------
    orange   extractor bbox (bbox_norm, the engine's box)
    cyan     tbox (ocr-render-verify's tight box)
    red      partial-overlap flag — boxes overlap but neither is fully inside the
             other, so resolve_bbox_overlaps could not resolve it (drawn on tbox)
    magenta  tbox fell back to bbox: NO ink was found in the search region, so the
             tbox pass could not tighten. Distinct from the common, benign case
             where tbox == bbox because the extractor box was ALREADY ink-tight
             (ink present) — that is drawn cyan, not magenta.

Units that abstained at the loader on a bbox A-code (A2-A7, A9) have no usable
box and are reported in the console summary but not drawn.

USAGE (from ocr-render-verify/)
----------------------------
    python dev/tbox_overlay.py                       # default preset: test_doc (the synthetic page)
    python dev/tbox_overlay.py --doc syn_01          # local-only presets: syn_01, source2, sample4
    python dev/tbox_overlay.py --source scan.png --adapter tesseract
    python dev/tbox_overlay.py --source doc.pdf --image doc_300dpi.png --adapter pymupdf

    --doc      built-in preset (test_doc; syn_01 | source2 | sample4 are local-only)
    --source   document the ENGINE runs on (image for tesseract/easyocr, pdf for pymupdf)
    --image    raster to DRAW on / measure ink from (defaults to --source)
    --adapter  tesseract | pymupdf | easyocr  (default tesseract)
    --out      output PNG path (default dev/results/tbox_overlay_<name>.png)
    --json     intermediate JSON path (default dev/results/tbox_overlay_<name>.json)
    --width    line width in pixels (default 2)

OUTPUT
------
    dev/results/tbox_overlay_<name>.png   the overlay, at the source raster's
                                          native resolution
    dev/results/tbox_overlay_<name>.json  the adapter's schema-v1 JSON (kept so the
                                          intermediate artifact is inspectable)
    a console summary (unit counts, fallbacks, overlaps, abstentions)

This is a dev script. It is not part of the ocr_render_verify package and nothing in ocr_render_verify
imports it.
"""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Make the ocr_render_verify package importable when run from the repo root.
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from ocr_render_verify.adapters import get_adapter, load_raster, _is_pdf   # noqa: E402
from ocr_render_verify.io import load_units                             # noqa: E402
from ocr_render_verify.config import CFG                                # noqa: E402
from ocr_render_verify._imaging import binarise                         # noqa: E402
from ocr_render_verify.preprocessing.tight_bbox import (                # noqa: E402
    add_tight_bboxes, resolve_bbox_overlaps, detect_background)

# ORV_DEV_SOURCE / ORV_DEV_RESULTS redirect the two working folders (the test suite
# points them at a temporary directory so a test run never writes into the checkout).
_SRC = os.environ.get('ORV_DEV_SOURCE') or os.path.join(_ROOT, 'dev', 'source')
OUT_DIR = os.environ.get('ORV_DEV_RESULTS') or os.path.join(_ROOT, 'dev', 'results')

# Presets. 'extract_source' is what the engine runs on; 'image' is the raster to
# draw on and measure ink from (None -> run() resolves it, rendering a PDF page).
# For an image document the two are identical.
# 'test_doc' is the synthetic page written by dev/generate_test_doc.py. The other three
# presets are local-only: their source documents are not distributed with this repository.
DOCS = {
    'test_doc': {
        'extract_source': os.path.join(_SRC, 'test_doc_v1.pdf'),
        'image':          None,          # PDF: rendered at --dpi for drawing
        'adapter':        'pymupdf',     # born-digital PDF with a text layer
    },
    'syn_01': {
        'extract_source': os.path.join(_ROOT, 'dev', 'source', 'Syn_01.pdf'),
        'image':          None,          # PDF: rendered at --dpi for OCR + drawing
        'adapter':        'tesseract',   # Syn_01.pdf has no text layer (outlined
                                         # curves), and the project focus is
                                         # Tesseract for now — OCR the raster.
    },
    'source2': {
        'extract_source': os.path.join(_ROOT, 'dev', 'source', 'archive', 'source-2.png'),
        'image':          os.path.join(_ROOT, 'dev', 'source', 'archive', 'source-2.png'),
        'adapter':        'tesseract',
    },
    'sample4': {
        'extract_source': os.path.join(_ROOT, 'dev', 'source', 'archive', 'sample-4.png'),
        'image':          os.path.join(_ROOT, 'dev', 'source', 'archive', 'sample-4.png'),
        'adapter':        'tesseract',
    },
}

# Colours (RGB).
C_BBOX    = (240, 140, 20)    # orange
C_TBOX    = (0, 200, 220)     # cyan
C_PARTIAL = (230, 30, 30)     # red
C_FALLBACK = (220, 40, 220)   # magenta


def _denorm(box, W, H):
    """Normalised [x0,y0,x1,y1] -> integer pixel corners."""
    return (round(box[0] * W), round(box[1] * H),
            round(box[2] * W), round(box[3] * H))


def _boxes_equal(a, b, eps=1e-9):
    return all(abs(float(x) - float(y)) <= eps for x, y in zip(a, b))


def _has_ink(bbox, source_gray, W, H):
    """
    True if the tbox pass would find ink in this unit's search region.

    Mirrors the crop + background detection + binarise + `.any()` test inside
    tight_bbox._measure_tight_bbox, so the overlay can tell apart the two ways a
    tbox can equal the extractor bbox: (a) ink WAS found and the extractor box was
    already ink-tight, so re-tightening returned the same box (fine), versus
    (b) NO ink was found and the pass fell back to the extractor box (the real
    concern — a bad box or a background-detection miss). This is a read-only
    diagnostic; it changes nothing the pass computed.
    """
    pad = CFG.tight_bbox.pad_px
    sx0 = max(0, round(bbox[0] * W) - pad)
    sy0 = max(0, round(bbox[1] * H) - pad)
    sx1 = min(W, round(bbox[2] * W) + pad)
    sy1 = min(H, round(bbox[3] * H) + pad)
    if sx1 <= sx0 or sy1 <= sy0:
        return False
    crop_gray = source_gray[sy0:sy1, sx0:sx1]
    dark = detect_background(crop_gray, sx0, sy0, source_gray, W, H)
    return bool(binarise(crop_gray, dark_background=dark).any())


def run(extract_source, image_path, adapter_name, out_png, out_json, width,
        dpi=300, page_index=0):
    if not os.path.exists(extract_source):
        sys.exit(f'source not found: {extract_source}')
    os.makedirs(os.path.dirname(out_json) or '.', exist_ok=True)

    # -- 0. RESOLVE THE DRAW RASTER --------------------------------------------
    # The tbox pass measures ink from, and boxes are drawn on, a raster. If the
    # source is a PDF we render one page to a PNG (unless an explicit --image was
    # given). For the raster engines (tesseract/easyocr) we then OCR that very
    # same PNG, so the OCR raster and the draw raster are identical and the boxes
    # line up. PyMuPDF instead reads the PDF's text layer (DPI-independent), so it
    # keeps the original PDF as its source and simply draws on the rendered PNG.
    if image_path is None:
        if _is_pdf(extract_source):
            os.makedirs(os.path.dirname(out_png) or '.', exist_ok=True)
            base = os.path.splitext(os.path.basename(extract_source))[0]
            image_path = os.path.join(os.path.dirname(out_png) or '.',
                                      f'{base}_p{page_index}_{dpi}dpi.png')
            print(f'[0/5] raster   : rendering PDF page {page_index} at {dpi} DPI')
            load_raster(extract_source, dpi=dpi, page_index=page_index).save(image_path)
            print(f'         wrote  : {image_path}')
        else:
            image_path = extract_source

    if adapter_name == 'pymupdf':
        adapter_source = extract_source           # text layer, from the PDF
    elif _is_pdf(extract_source):
        adapter_source = image_path               # OCR the same PNG we draw on
    else:
        adapter_source = extract_source

    # A born-digital PDF certified through an OCR engine is unusual; note it so a
    # surprising result is explained rather than mysterious.
    if _is_pdf(extract_source) and adapter_name != 'pymupdf':
        print(f'         note   : OCRing a rendered raster of a PDF with '
              f'{adapter_name}; use --adapter pymupdf for its text layer')

    # -- 1. ADAPTER: engine -> schema-v1 JSON file on disk (D-034) -------------
    extract_to_file = get_adapter(adapter_name)
    print(f'[1/5] adapter  : {adapter_name} on {os.path.basename(adapter_source)}')
    try:
        extract_to_file(adapter_source, out_json)
    except RuntimeError as e:
        sys.exit(f'adapter error: {e}')
    print(f'         wrote  : {out_json}')

    # -- 2. LOADER: JSON -> validated Unit objects (Step 1) --------------------
    units = load_units(out_json)
    print(f'[2/5] loader   : {len(units)} Unit(s) loaded from JSON')

    # Split by whether the loader kept a usable box. Units that abstained on a
    # bbox A-code (A2-A7, A9) have bbox_norm None and cannot be measured; units
    # that abstained on a text A-code (A1/A10/A11) still carry a valid box.
    usable      = [u for u in units if u.bbox_norm is not None]
    no_box      = [u for u in units if u.bbox_norm is None]
    text_abst   = [u for u in usable if u.verdict == 'AMBIGUOUS']
    if no_box:
        print(f'         abstain: {len(no_box)} unit(s) had no usable bbox '
              f'(loader A-code) — not drawn')
    if text_abst:
        print(f'         note   : {len(text_abst)} unit(s) abstained on text but '
              f'keep a box — drawn')

    # -- 3. SHIM: Unit -> legacy dict for the not-yet-migrated tbox pass (D-042)
    dicts = [u.to_dict() for u in usable]
    print(f'[3/5] shim     : {len(dicts)} Unit(s) -> legacy dict via to_dict()')

    # -- 4. TBOX: measure tight boxes + resolve overlaps -----------------------
    img = Image.open(image_path).convert('RGB')
    W, H = img.size
    source_arr = np.array(img)
    add_tight_bboxes(dicts, source_arr, W, H)
    resolve_bbox_overlaps(dicts, source_arr, W, H)
    print(f'[4/5] tbox     : measured on {os.path.basename(image_path)} '
          f'({W}x{H} px)')

    # -- 5. OVERLAY ------------------------------------------------------------
    source_gray = np.mean(source_arr, axis=2).astype(np.uint8)
    canvas = img.copy()
    draw = ImageDraw.Draw(canvas)

    n_tight = n_unchanged = n_noink = n_partial = 0
    for d in dicts:
        bbox = d['bbox_norm']
        tbox = d.get('tbox', bbox)
        partial = bool(d.get('bbox_overlap_partial', False))
        equal = _boxes_equal(tbox, bbox)

        # Categorise. A tbox equal to the extractor box is only a fallback if the
        # search region actually had no ink; if ink was present the extractor box
        # was simply already tight.
        if not equal:
            n_tight += 1
            tcol = C_TBOX
        elif _has_ink(bbox, source_gray, W, H):
            n_unchanged += 1
            tcol = C_TBOX          # coincides with the orange bbox; fine
        else:
            n_noink += 1
            tcol = C_FALLBACK      # magenta: the real concern
        if partial:
            n_partial += 1
            tcol = C_PARTIAL       # red takes precedence in the drawing

        bx0, by0, bx1, by1 = _denorm(bbox, W, H)
        tx0, ty0, tx1, ty1 = _denorm(tbox, W, H)
        draw.rectangle([bx0, by0, bx1, by1], outline=C_BBOX, width=width)
        draw.rectangle([tx0, ty0, tx1, ty1], outline=tcol, width=width)

    _draw_legend(draw, W, H)
    os.makedirs(os.path.dirname(out_png) or '.', exist_ok=True)
    canvas.save(out_png)

    # -- console summary -------------------------------------------------------
    print(f'[5/5] overlay  : {out_png}')
    print('       ------------------------------------------------------------')
    print(f'       units loaded                       : {len(units)}')
    print(f'       drawn (usable bbox)                : {len(dicts)}')
    print(f'       tbox tightened (cyan != orange)    : {n_tight}')
    print(f'       tbox unchanged, ink present (fine) : {n_unchanged}')
    print(f'       tbox fell back, NO ink (magenta)   : {n_noink}')
    print(f'       partial overlaps (red, unresolved) : {n_partial}')
    print(f'       no-box abstentions (not drawn)     : {len(no_box)}')
    print('       ------------------------------------------------------------')
    return out_png


def _draw_legend(draw, W, H):
    """Small colour key in the top-left corner."""
    try:
        font = ImageFont.load_default()
    except Exception:
        font = None
    pad = 8
    line_h = 16
    rows = [
        (C_BBOX,     'bbox (extractor)'),
        (C_TBOX,     'tbox (library)'),
        (C_FALLBACK, 'tbox=bbox, NO ink (fallback)'),
        (C_PARTIAL,  'partial overlap (unresolved)'),
    ]
    box_w, box_h = 240, pad * 2 + line_h * len(rows)
    draw.rectangle([pad, pad, pad + box_w, pad + box_h],
                   fill=(255, 255, 255), outline=(0, 0, 0), width=1)
    y = pad + pad
    for col, label in rows:
        draw.rectangle([pad + 6, y + 3, pad + 22, y + 13], fill=col, outline=col)
        draw.text((pad + 30, y), label, fill=(0, 0, 0), font=font)
        y += line_h


def main():
    ap = argparse.ArgumentParser(
        description='Whole-page bbox-vs-tbox visual verification of the tbox pass.')
    ap.add_argument('--doc', choices=list(DOCS.keys()),
                    help='built-in preset (default: test_doc)')
    ap.add_argument('--source', help='document the engine runs on')
    ap.add_argument('--image', help='raster to draw on / measure ink from. For an '
                                     'image source it defaults to --source; for a '
                                     'PDF source it defaults to a page rendered at '
                                     '--dpi.')
    ap.add_argument('--adapter', default='tesseract',
                    choices=['tesseract', 'pymupdf', 'easyocr'])
    ap.add_argument('--dpi', type=int, default=300,
                    help='DPI for rendering a PDF source to a raster (default 300)')
    ap.add_argument('--page', type=int, default=0,
                    help='0-based page index for a PDF source (default 0)')
    ap.add_argument('--out', help='output overlay PNG path')
    ap.add_argument('--json', help='intermediate schema-v1 JSON path')
    ap.add_argument('--width', type=int, default=2, help='line width in px')
    args = ap.parse_args()

    if args.doc:
        cfg = DOCS[args.doc]
        extract_source = cfg['extract_source']
        image_path = cfg['image']
        adapter_name = cfg['adapter']
        name = args.doc
    elif args.source:
        extract_source = args.source
        image_path = args.image        # None -> run() resolves (renders PDF if needed)
        adapter_name = args.adapter
        name = os.path.splitext(os.path.basename(extract_source))[0]
    else:
        # no args -> default preset
        cfg = DOCS['test_doc']
        extract_source, image_path, adapter_name, name = (
            cfg['extract_source'], cfg['image'], cfg['adapter'], 'test_doc')

    out_png = args.out or os.path.join(OUT_DIR, f'tbox_overlay_{name}.png')
    out_json = args.json or os.path.join(OUT_DIR, f'tbox_overlay_{name}.json')
    run(extract_source, image_path, adapter_name, out_png, out_json, args.width,
        dpi=args.dpi, page_index=args.page)


if __name__ == '__main__':
    main()
