"""
dev/run_ocr_render_verify.py
============================
Command-line runner for the ocr_render_verify library: extract with Tesseract or
PyMuPDF, reconstruct, and write the image panels and the JSON result.

This is an older development script. The maintained public demo on the synthetic page is
dev/demo_character_check.py; see the README.

Usage
-----
    # Tesseract extractor, word-level reconstruction
    python dev/run_ocr_render_verify.py source.png --extractor tesseract

    # PyMuPDF extractor (requires source.pdf)
    python dev/run_ocr_render_verify.py source.pdf --extractor pymupdf

    # Choose specific panels
    python dev/run_ocr_render_verify.py source.png --panels source recon overlay diff

    # Specify regions file
    python dev/run_ocr_render_verify.py source.png --regions regions.json

    # Save outputs to a custom folder
    python dev/run_ocr_render_verify.py source.png --output_dir ./my_results

Requirements
------------
    pip install pillow numpy pyyaml
    Tesseract must be installed: https://github.com/UB-Mannheim/tesseract/wiki

Note on Python 3.14
-------------------
    pytesseract is NOT used. Tesseract is called directly via subprocess,
    avoiding the pytesseract → pandas → pyarrow dependency chain that is
    incompatible with Python 3.14.
    PyMuPDF (fitz) is still used for the pymupdf extractor.

Note on package location
------------------------
    The script adds the repository root (the parent of dev/) to sys.path, so it runs
    from a checkout without installing the package.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

# ── make the package importable from a checkout ──────────────────────────────────
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import importlib

from ocr_render_verify import reconstruct  # noqa: E402

# ── available panels ─────────────────────────────────────────────────────────
ALL_PANELS = [
    'source',
    'recon',
    'overlay',
    'diff',
    'diff_page_iou',
    'diff_region_iou',
    'diff_word_iou',
    'diff_word_iou_method',
    'boxes_original',
    'boxes_tight',
    'diff_gcc',
]


# ---------------------------------------------------------------------------
# Tesseract executable discovery
# ---------------------------------------------------------------------------

def _find_tesseract(tesseract_cmd: str = None) -> str:
    """
    Return path to the tesseract executable.
    Raises SystemExit if not found.
    """
    if tesseract_cmd and os.path.exists(tesseract_cmd):
        return tesseract_cmd

    # PATH lookup
    found = shutil.which('tesseract')
    if found:
        return found

    # Common install locations
    candidates = [
        r'C:\Program Files\Tesseract-OCR\tesseract.exe',
        r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
        r'C:\Users\{}\AppData\Local\Tesseract-OCR\tesseract.exe'.format(
            os.environ.get('USERNAME', '')),
        '/usr/bin/tesseract',
        '/usr/local/bin/tesseract',
        '/opt/homebrew/bin/tesseract',
    ]
    for c in candidates:
        if os.path.exists(c):
            return c

    sys.exit(
        'Tesseract not found. Install from:\n'
        '  Windows: https://github.com/UB-Mannheim/tesseract/wiki\n'
        '  macOS:   brew install tesseract\n'
        '  Linux:   sudo apt install tesseract-ocr\n'
        'Then pass --tesseract_cmd "path/to/tesseract.exe"'
    )


# ---------------------------------------------------------------------------
# Extractor adapters
# ---------------------------------------------------------------------------

def extract_tesseract(source_path: str, tesseract_cmd: str = None):
    """
    Run Tesseract via subprocess — no pytesseract, no pandas, no pyarrow.
    Compatible with Python 3.14.

    Matches pytesseract's internal behaviour:
      1. Open source image with PIL (handles all formats)
      2. Save as a lossless TIFF to a temp file (avoids format and path issues)
      3. Call  tesseract <tmp.tiff> stdout --dpi N -l eng --oem 3 --psm 3 tsv
      4. Parse the TSV output; clean up temp file

    The --dpi flag is read from the image metadata; defaults to 300 when
    the image carries no DPI information (same default as pytesseract).

    Returns List[TextUnit] with text, bbox_norm, conf, and (W, H).
    """
    import tempfile
    from PIL import Image

    tess = _find_tesseract(tesseract_cmd)

    # ── 1. Open image ────────────────────────────────────────────────────────
    img  = Image.open(source_path).convert('RGB')
    W, H = img.size

    # ── 2. Determine DPI ─────────────────────────────────────────────────────
    # pytesseract never passes --dpi to Tesseract (confirmed from source).
    # It lets Tesseract auto-detect from the TIFF metadata or its own
    # heuristics. Passing --dpi 300 to a ~200 DPI image miscalibrates
    # Tesseract's character-size model and degrades recognition across
    # the board (small symbols, degree signs, superscripts all suffer).
    #
    # Strategy: only pass --dpi when the image carries explicit, trustworthy
    # DPI metadata (jfif_unit=1 means DPI, jfif_unit=2 means DPCM).
    # For images with no DPI metadata, omit --dpi entirely — Tesseract
    # auto-detects and handles it correctly, just as pytesseract did.
    try:
        dpi_raw  = img.info.get('dpi')
        jfif_unit = img.info.get('jfif_unit', 0)   # 0=no unit, 1=DPI, 2=DPCM

        if dpi_raw is not None and jfif_unit == 1:
            # Explicit DPI in inches — trustworthy
            raw_val = dpi_raw[0] if isinstance(dpi_raw, (tuple, list)) else dpi_raw
            dpi = max(70, int(raw_val))
            use_dpi_flag = True
        elif dpi_raw is not None and jfif_unit == 2:
            # DPCM → convert to DPI
            raw_val = dpi_raw[0] if isinstance(dpi_raw, (tuple, list)) else dpi_raw
            dpi = max(70, int(raw_val * 2.54))
            use_dpi_flag = True
        else:
            # No unit / no metadata — let Tesseract auto-detect (pytesseract behaviour)
            dpi = 300          # only used for TIFF header, not passed on CLI
            use_dpi_flag = False
    except (TypeError, ValueError):
        dpi          = 300
        use_dpi_flag = False

    # ── 3. Write temp TIFF ───────────────────────────────────────────────────
    tmp_fd, tmp_path = tempfile.mkstemp(suffix='.tiff')
    os.close(tmp_fd)

    try:
        img.save(tmp_path, format='TIFF', dpi=(dpi, dpi))

        # ── 4. Call tesseract ────────────────────────────────────────────────
        cmd = [tess, tmp_path, 'stdout']
        if use_dpi_flag:
            cmd += ['--dpi', str(dpi)]
        cmd += ['-l', 'eng', '--oem', '3', '--psm', '3', 'tsv']

        dpi_note = f'dpi={dpi}' if use_dpi_flag else 'dpi=auto'

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                encoding='utf-8',   # Tesseract outputs UTF-8; Windows default is CP1252
                errors='replace',   # don't crash on any stray non-UTF-8 byte
                check=True,
            )
        except subprocess.CalledProcessError as e:
            sys.exit(f'Tesseract failed:\n{e.stderr}')
        except FileNotFoundError:
            sys.exit(f'Tesseract executable not found at: {tess}')

    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    # ── 5. Parse TSV output ──────────────────────────────────────────────────
    tsv = result.stdout.strip()
    if not tsv:
        print('  Warning: Tesseract produced no output.')
        return [], W, H

    lines = tsv.split('\n')
    if not lines:
        return [], W, H

    header = lines[0].split('\t')

    units = []
    for line in lines[1:]:
        parts = line.split('\t')
        if len(parts) != len(header):
            continue
        row = dict(zip(header, parts))

        text = row.get('text', '').strip()
        try:
            conf = int(float(row.get('conf', -1)))
        except (ValueError, TypeError):
            conf = -1

        if not text or conf < 0:
            continue

        try:
            x = int(row['left']);  y = int(row['top'])
            w = int(row['width']); h = int(row['height'])
        except (KeyError, ValueError):
            continue

        units.append({
            'text':      text,
            'bbox_norm': [
                round(x / W, 6),
                round(y / H, 6),
                round((x + w) / W, 6),
                round((y + h) / H, 6),
            ],
            'conf':      round(conf / 100.0, 4),
            'region':    '',
            'block_num': int(row.get('block_num', 0)),
        })

    mean_conf = sum(u['conf'] for u in units) / max(1, len(units))
    print(f'  Tesseract: {len(units)} words extracted  '
          f'(mean conf {mean_conf:.3f}  {dpi_note})')
    return units, W, H


def extract_pymupdf(source_path: str):
    """
    Run PyMuPDF on a PDF file.
    Returns List[TextUnit] with text, bbox_norm, conf=-1.
    """
    try:
        import fitz
        from PIL import Image
    except ImportError:
        sys.exit("Missing dependency: pip install pymupdf")

    DPI   = 150
    SCALE = DPI / 72.0

    doc  = fitz.open(source_path)
    page = doc[0]
    pw   = page.rect.width
    ph   = page.rect.height
    W    = int(pw * SCALE)
    H    = int(ph * SCALE)

    words = page.get_text('words', sort=True)
    doc.close()

    units = []
    for w in words:
        x0_pt, y0_pt, x1_pt, y1_pt, text = w[0], w[1], w[2], w[3], w[4]
        text = text.strip()
        if not text:
            continue
        x0 = x0_pt * SCALE; y0 = y0_pt * SCALE
        x1 = x1_pt * SCALE; y1 = y1_pt * SCALE
        units.append({
            'text':      text,
            'bbox_norm': [round(x0/W, 6), round(y0/H, 6),
                          round(x1/W, 6), round(y1/H, 6)],
            'conf':      -1.0,
            'region':    '',
        })

    print(f"  PyMuPDF: {len(units)} words extracted")
    return units, W, H


EXTRACTORS = {
    'tesseract': extract_tesseract,
    'pymupdf':   extract_pymupdf,
}


# ---------------------------------------------------------------------------
# PNG rendering for PDF source
# ---------------------------------------------------------------------------

def pdf_to_png(pdf_path: str) -> str:
    """Render first page of PDF to PNG at 150 DPI. Returns PNG path."""
    try:
        import fitz
    except ImportError:
        sys.exit("Missing dependency: pip install pymupdf")

    png_path = pdf_path.replace('.pdf', '_rendered.png')
    doc  = fitz.open(pdf_path)
    page = doc[0]
    mat  = fitz.Matrix(150/72, 150/72)
    pix  = page.get_pixmap(matrix=mat, alpha=False)
    pix.save(png_path)
    doc.close()
    print(f"  PDF rendered to {png_path}")
    return png_path


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description='Run ocr_render_verify library on a source document.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument('source',
        help='Path to source.png or source.pdf')
    parser.add_argument('--extractor', default='tesseract',
        choices=list(EXTRACTORS),
        help='Extractor to use (default: tesseract)')
    parser.add_argument('--panels', nargs='+', default=ALL_PANELS,
        choices=ALL_PANELS, metavar='PANEL',
        help=f'Panels to include in image output. '
             f'Available: {", ".join(ALL_PANELS)}')
    parser.add_argument('--regions',
        help='Path to regions.json (optional)')
    parser.add_argument('--output_dir', default=None,
        help='Output directory (default: same folder as source)')
    parser.add_argument('--tesseract_cmd',
        help=r'Path to tesseract executable. '
             r'Auto-detected on most systems. '
             r'Windows example: "C:\Program Files\Tesseract-OCR\tesseract.exe"')
    parser.add_argument('--font_dir',
        help='Path to folder containing NimbusSans .otf or .ttf fonts '
             '(optional — auto-detected on most systems)')
    parser.add_argument('--no_image', action='store_true',
        help='Skip image output (JSON only)')
    parser.add_argument('--no_json', action='store_true',
        help='Skip JSON output (image only)')
    parser.add_argument('--orientation_steps', type=int, default=4,
        help='Number of orientations to try per word (default: 4 → 0°/90°/180°/270°). '
             'Increase for finer detection: 36 → every 10°, 360 → every 1°.')
    parser.add_argument('--render_threshold', type=int, default=128,
        help='Gray-level cutoff when binarizing the rendered glyph (default: 128). '
             'Pixels below this value are counted as ink. '
             'Increase to 180 to include anti-aliased stroke edges, '
             'which fills visual holes in bold text at small sizes.')
    parser.add_argument('--thresholds', type=str, default='0.5,0.25,0.25',
        help='Threshold spec for diff_word_iou box colouring: '
             'iou_min,surplus_max,deficit_max  (default: 0.5,0.25,0.25). '
             'A box is green if IoU>iou_min AND surplus<surplus_max AND deficit<deficit_max. '
             'Append * to each value (e.g. 0.3*,0.1*,0.2*) to draw only failing (red) boxes.')
    parser.add_argument('--line-method', type=str, default='NM',
        choices=['NM', 'none'],
        dest='line_method',
        help='Line-level reconstruction method for step [4]. '
             'NM (default) = Nelder-Mead for every text line (all orientations). '
             'none = skip step [4]; recon_full starts empty.')
    parser.add_argument('--word-methods', nargs='+', default=None,
        metavar='METHOD',
        dest='word_methods',
        help='Per-word reconstruction methods for step [5], tried in order, '
             'best IoU wins. '
             'Valid: GPA  GPA_BL  NMw. Default (omitted): GPA GPA_BL NMw. '
             'GPA    = column-profile x-positioning. '
             'GPA_BL = baseline-x-positioning (single pixel row; '
             'works where GPA fails on italic text). '
             'NMw    = Nelder-Mead per word. '
             'Applies identically to words at any orientation (0/90/180/270). '
             'Examples: '
             '--word-methods GPA GPA_BL NMw    (default) '
             '--word-methods GPA_BL NMw        (skip column-profile) '
             '--word-methods GPA NMw           (skip baseline-x) '
             '--word-methods none              (skip per-word pass)')
    parser.add_argument('--gcc', action='store_true', default=False,
        help='Run GCC (Glyph Confusability Check) after reconstruction. '
             'Tests each character against visually similar confusables '
             '(G/C, 0/O, 1/l/I, S/5, B/8, ., commas etc.) using a 20-font '
             'voting pool.  AMBIGUOUS findings are printed to the terminal '
             'and included in the JSON output.  Use the "diff_gcc" panel '
             'to visualise flagged words.  Off by default — adds runtime.')

    args = parser.parse_args()

    # ── resolve paths ────────────────────────────────────────────────────
    source_path = os.path.abspath(args.source)
    if not os.path.exists(source_path):
        sys.exit(f"Source not found: {source_path}")

    out_dir = args.output_dir or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'results'
    )
    os.makedirs(out_dir, exist_ok=True)

    ext = os.path.splitext(source_path)[1].lower()

    # If PDF + tesseract → render to PNG first
    if ext == '.pdf' and args.extractor == 'tesseract':
        print("Rendering PDF to PNG for Tesseract...")
        png_path = pdf_to_png(source_path)
        extract_source = png_path
        recon_source   = png_path
    elif ext == '.pdf':
        extract_source = source_path
        # Still render PNG for recon (needs pixel data)
        print("Rendering PDF to PNG for reconstruction...")
        recon_source = pdf_to_png(source_path)
    else:
        extract_source = source_path
        recon_source   = source_path

    # ── load regions ─────────────────────────────────────────────────────
    regions = None
    regions_path = args.regions
    if regions_path is None:
        # auto-detect: look for regions.json next to source
        candidate = os.path.join(os.path.dirname(source_path), 'regions.json')
        if os.path.exists(candidate):
            regions_path = candidate
            print(f"  Auto-detected regions: {candidate}")

    if regions_path:
        with open(regions_path, encoding='utf-8') as f:
            regions = json.load(f)
        print(f"  Regions loaded: {len(regions)} regions")
    else:
        print("  No regions.json found — "
              "region IoU will not be computed. "
              "Use --regions to specify one.")

    # ── extract ──────────────────────────────────────────────────────────
    print(f"\nExtracting with {args.extractor}...")
    extractor_fn = EXTRACTORS[args.extractor]
    if args.extractor == 'tesseract':
        units, W, H = extractor_fn(extract_source,
                                    tesseract_cmd=args.tesseract_cmd)
    else:
        units, W, H = extractor_fn(extract_source)

    if not units:
        sys.exit("No words extracted. Check your source and extractor.")

    # ── apply custom font dir if specified ──────────────────────────────
    if args.font_dir:
        import os as _os
        _recon_mod = importlib.import_module('recon.reconstruction')
        fdir = args.font_dir.rstrip('/\\') + '/'
        new_weights = {}
        for wname, candidates in _recon_mod._FONT_CANDIDATES.items():
            user_candidates = [
                fdir + _os.path.basename(c)
                for c in candidates
            ] + candidates
            found = _recon_mod._find_font(user_candidates)
            if found:
                new_weights[wname] = found
        if new_weights:
            _recon_mod.WEIGHTS = new_weights
            print(f"  Fonts loaded from {args.font_dir}: "
                  f"{list(new_weights.keys())}")
        else:
            print(f"  Warning: no fonts found in {args.font_dir}")

    # ── reconstruct ──────────────────────────────────────────────────────
    print(f"\nReconstructing ("
          f"orientation_steps={args.orientation_steps}, "
          f"render_threshold={args.render_threshold})...")
    # Parse --word-methods: strip commas (allow "NMw, GPA" or "NMw GPA")
    word_methods = None
    if args.word_methods:
        word_methods = [m.rstrip(',') for m in args.word_methods]

    result = reconstruct(
        units,
        source_img=recon_source,
        regions=regions,
        orientation_steps=args.orientation_steps,
        render_threshold=args.render_threshold,
        line_method=args.line_method,
        word_methods=word_methods,
        run_gcc=args.gcc,
    )

    # ── print summary ────────────────────────────────────────────────────
    print(f"\n{'='*50}")
    print(f"Results")
    print(f"{'='*50}")
    print(f"  Extractor  : {args.extractor}")
    print(f"  Words      : {len(result.units)}")
    print(f"\n  Page IoU")
    print(f"    iou          = {result.page_iou.iou:.4f}")
    print(f"    red_fraction = {result.page_iou.red_fraction:.4f}  "
          f"(source ink missed by recon)")
    print(f"    blue_fraction= {result.page_iou.blue_fraction:.4f}  "
          f"(extra ink in recon)")

    if result.regions:
        print(f"\n  Region IoU")
        for name, rr in result.regions.items():
            print(f"    {name:<20} iou={rr.iou.iou:.4f}  "
                  f"red={rr.iou.red_fraction:.3f}  "
                  f"blue={rr.iou.blue_fraction:.3f}")

    # ── output files ─────────────────────────────────────────────────────
    base = f"{os.path.splitext(os.path.basename(source_path))[0]}"
    suffix = f"_{args.extractor}"

    if not args.no_image:
        img_path = os.path.join(out_dir, f"{base}{suffix}.png")
        print(f"\nSaving image → {img_path}")
        result.image_output(args.panels, format='png', path=img_path,
                            threshold_spec=args.thresholds)
        print(f"  Panels: {args.panels}")

    if not args.no_json:
        json_path = os.path.join(out_dir, f"{base}{suffix}.json")
        print(f"Saving JSON  → {json_path}")
        result.to_json(json_path)

    print(f"\nDone.")


if __name__ == '__main__':
    main()
