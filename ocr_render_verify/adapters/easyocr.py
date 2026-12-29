"""
EasyOCR adapter — line/phrase-level units, four-point polygons.

This is the adapter that stresses ocr-render-verify's contract on both axes at once:

- **Granularity.** EasyOCR groups text into lines or phrases, not words. Under
  ocr-render-verify's granularity-blind contract (decision D-029) that needs no special
  handling — a unit is a text string and a box, whether it holds one word or
  seven. The text may contain spaces. ocr-render-verify renders it, fits it, compares pixels.
  Verdicts attach to the units as supplied; a caller wanting word-level verdicts
  chooses a word-level engine (recall is the caller's concern, D-029/L-024).

- **Geometry.** EasyOCR reports each unit as a four-point polygon. ocr-render-verify's
  contract is axis-aligned rectangles (decision D-033), so the adapter flattens
  each quad to its axis-aligned enclosing box via quad_to_bbox. ocr-render-verify's input
  scope is horizontal or vertical text (decision D-045) — de-skewing is the
  caller's responsibility upstream — and on an unskewed page the four points
  already form an axis-aligned rectangle, so the flatten is exact. On skewed
  (out-of-scope) input the box would inflate; that is the caller's problem by
  design, not ocr-render-verify's.

Requires: pip install ocr-render-verify[easyocr]  (pulls easyocr, which pulls PyTorch).
The first run downloads recognition models (~100 MB) to ~/.EasyOCR/.
"""

import sys
from pathlib import Path
from typing import List, Optional, Tuple, Union

from . import quad_to_bbox, write_document, load_raster


def extract(source_path: Union[str, Path],
            languages: Optional[List[str]] = None,
            gpu: bool = False,
            dpi: int = 300,
            page_index: int = 0) -> Tuple[List[dict], int, int]:
    """
    Run EasyOCR on an image OR a PDF and return (units, W, H).

    units are {text, bbox_norm} dicts — one per EasyOCR detection, which is
    typically a line or phrase, not a word. W, H are the source pixel dimensions.

    Both input types are accepted (decision D-048): a PDF page is rasterised at
    `dpi` via the shared `load_raster` helper, an image is opened unchanged, and
    the resulting raster is handed to EasyOCR as a NumPy array (so the same call
    path serves both). `page_index` selects the PDF page, ignored for images.

    `languages` defaults to ['en']. `gpu=False` by default so the adapter runs
    anywhere; pass gpu=True if a CUDA/MPS device is available.

    EasyOCR also returns a confidence per detection; it is read and discarded,
    because confidence is not part of ocr-render-verify's contract (decision D-038) — the
    project's own founding observation is that engine confidence is untrustworthy.
    """
    try:
        import easyocr  # lazy: keep `import ocr_render_verify.adapters` engine-free
    except ImportError as e:
        raise RuntimeError(
            'EasyOCR is not installed. Install it with: pip install ocr-render-verify[easyocr] '
            '(or: pip install easyocr). Note it requires PyTorch.') from e
    import numpy as np

    img = load_raster(source_path, dpi=dpi, page_index=page_index)
    W, H = img.size
    arr = np.array(img)  # RGB ndarray; readtext accepts an array, so PDFs work too

    reader = easyocr.Reader(languages or ['en'], gpu=gpu, verbose=False)
    # detail=1 -> list of (quad, text, confidence); quad is 4 [x, y] points in pixels
    results = reader.readtext(arr, detail=1)

    units = []
    for quad, text, _conf in results:
        text = text.strip()
        if not text:
            continue
        units.append({'text': text, 'bbox_norm': quad_to_bbox(quad, W, H)})

    return units, W, H


def extract_to_file(source_path: Union[str, Path],
                    out_path: Union[str, Path],
                    languages: Optional[List[str]] = None,
                    gpu: bool = False,
                    dpi: int = 300,
                    page_index: int = 0) -> Path:
    """Run EasyOCR on `source_path` (image or PDF) and write a schema-v1 file to `out_path`."""
    units, _, _ = extract(source_path, languages=languages, gpu=gpu,
                          dpi=dpi, page_index=page_index)
    return write_document(units, out_path)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: python -m ocr_render_verify.adapters.easyocr <source_image> <out.json>')
    p = extract_to_file(sys.argv[1], sys.argv[2])
    print(f'wrote {p}')
