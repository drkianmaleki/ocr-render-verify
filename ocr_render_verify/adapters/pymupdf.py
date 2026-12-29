"""
PyMuPDF adapter — word-level, axis-aligned rectangles, born-digital PDFs.

Reads a PDF's own text layer via PyMuPDF (fitz). This is NOT OCR: there is no
recognition step. It is the extraction path the ground-truth corpus depends on
(decision D-026).

An important correctness note, and a limitation to respect:
- PyMuPDF text-layer extraction has a MEASURED error floor; it is not exact
  (limitation L-022). On this project's own generated PDF it extracted 253 words
  where 250 existed — segmentation error from `get_text('words')` inferring word
  boundaries from spacing. So this adapter is the corpus oracle, but the oracle
  is ~99% accurate, not 100%.
- Coordinates are in PDF points. Normalising by the rasterised pixel dimensions
  is mathematically identical to normalising by the point dimensions, because the
  DPI scale cancels: (x_pt * SCALE) / (page_width_pt * SCALE) = x_pt /
  page_width_pt. So a PyMuPDF bbox_norm is independent of any chosen DPI, which
  is correct — the same PDF yields the same normalised boxes at every resolution.
"""

import sys
from pathlib import Path
from typing import List, Tuple, Union

from . import normalise_bbox, write_document, _is_pdf


def extract(source_path: Union[str, Path],
            page_index: int = 0) -> Tuple[List[dict], float, float]:
    """
    Read one page of a PDF's text layer and return (units, W, H).

    units are {text, bbox_norm} dicts. W, H are the page dimensions in points,
    used only for normalisation (the DPI scale cancels, so points are fine).
    """
    try:
        import fitz  # PyMuPDF — lazy import
    except ImportError as e:
        raise RuntimeError(
            'PyMuPDF is not installed. Install it with: pip install pymupdf') from e

    # PyMuPDF reads an EXISTING text layer; it is not an OCR engine. An image
    # file has no text layer, so this adapter cannot extract from one. Fail with
    # a clear, actionable message rather than silently returning zero units
    # (decision D-048). For OCR of an image or a scanned PDF, use the tesseract
    # or easyocr adapter, which rasterise and recognise.
    if not _is_pdf(source_path):
        raise RuntimeError(
            f'The PyMuPDF adapter reads a PDF text layer; {str(source_path)!r} is '
            f'not a PDF and has no text layer. Use the tesseract or easyocr '
            f'adapter to OCR an image.')

    doc = fitz.open(source_path)
    try:
        page = doc[page_index]
        W = page.rect.width
        H = page.rect.height
        words = page.get_text('words', sort=True)
    finally:
        doc.close()

    units = []
    for w in words:
        x0, y0, x1, y1, text = w[0], w[1], w[2], w[3], w[4]
        text = text.strip()
        if not text:
            continue
        units.append({'text': text, 'bbox_norm': normalise_bbox(x0, y0, x1, y1, W, H)})

    return units, W, H


def extract_to_file(source_path: Union[str, Path],
                    out_path: Union[str, Path],
                    page_index: int = 0) -> Path:
    """Read `source_path`'s text layer and write a schema-v1 ocr-render-verify input file to `out_path`."""
    units, _, _ = extract(source_path, page_index=page_index)
    return write_document(units, out_path)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: python -m ocr_render_verify.adapters.pymupdf <source.pdf> <out.json>')
    p = extract_to_file(sys.argv[1], sys.argv[2])
    print(f'wrote {p}')
