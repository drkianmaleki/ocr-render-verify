"""
ocr-render-verify — extraction adapters.

WHAT AN ADAPTER IS
------------------
An adapter runs one OCR or text-extraction engine against a source document and
writes a schema-version-1 JSON file that ocr-render-verify's certification path can read
(see ocr_render_verify/io.py, decision D-033). That is its whole job.

    engine  --run-->  {schema_version: 1, units: [{text, bbox_norm}, ...]}  --> file

ocr-render-verify's certification path never runs an engine itself (decision D-034). The file
on disk is the seam. Running an engine and certifying its output are two separate
steps, and the artifact between them is inspectable, diffable, and reproducible.

WHY ENGINES ARE NOT DEPENDENCIES OF THIS PACKAGE
------------------------------------------------
`pip install ocr-render-verify` must not drag in Tesseract, PyMuPDF, PyTorch or any other
engine runtime. A user certifying a Tesseract JSON file should not have to
install a gigabyte of deep-learning stack that another engine happens to need.

So every adapter imports its engine LAZILY — inside the function, never at module
top — and the engines are optional install extras:

    pip install ocr-render-verify[tesseract]
    pip install ocr-render-verify[pymupdf]
    pip install ocr-render-verify[easyocr]

Importing `ocr_render_verify` or `ocr_render_verify.adapters` imports no engine. A missing engine
produces a clear, actionable message ("pip install ...") rather than an
ImportError at import time.

THE CONTRACT EVERY ADAPTER MEETS
--------------------------------
- Output units carry exactly `text` and `bbox_norm`. Nothing else. Confidence,
  block numbers and region tags were dropped from the contract (decision D-038);
  an adapter does not emit them.
- `bbox_norm` is [x0, y0, x1, y1] normalised to [0,1]. The ADAPTER normalises,
  never ocr-render-verify (decision D-044): the adapter has just run the engine against a
  specific raster and therefore knows its width and height for certain, whereas
  ocr-render-verify cannot know which page dimensions a coordinate was measured against.
- Coordinates are rounded to 6 decimals. Six decimals is sub-pixel at any
  realistic DPI (1/W is ~4e-4 at 300 DPI on an 8.5-inch page), so further digits
  carry no positional information (decision D-044).
- ocr-render-verify's input contract assumes text is horizontal or vertical, not skewed
  (decision D-045). Ensuring a document is not skewed before extraction is the
  caller's responsibility. On an unskewed page an engine's bounding geometry is
  axis-aligned, so adapters emit axis-aligned rectangles with no loss.

An adapter does NOT validate its own output beyond what it naturally produces;
validation is ocr-render-verify's job at load time (ocr_render_verify/io.py). An adapter that emits, say,
an empty-text unit is not wrong — ocr-render-verify will give that unit an AMBIGUOUS verdict
with an A-code when the file is loaded.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

SCHEMA_VERSION = 1


def build_document(units: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Wrap a list of {text, bbox_norm} dicts in the schema-v1 envelope.

    Keeps only the two contract keys from each unit, so an adapter that carries
    extra fields internally (for its own logging, say) cannot leak them into the
    file. This is belt-and-braces with ocr-render-verify's own drop rule at load time.
    """
    clean = [{'text': u['text'], 'bbox_norm': list(u['bbox_norm'])} for u in units]
    return {'schema_version': SCHEMA_VERSION, 'units': clean}


def write_document(units: List[Dict[str, Any]], path: Union[str, Path]) -> Path:
    """
    Write units to `path` as a schema-v1 ocr-render-verify input file.

    encoding='utf-8' and ensure_ascii=False are both mandatory: the text may
    contain non-ASCII characters (a ™ sign, 121°C), and omitting the encoding would
    let a non-UTF-8 platform default corrupt them — the exact failure that
    produced a phantom cross-platform baseline for months (limitation L-025).
    """
    p = Path(path)
    doc = build_document(units)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
    return p


def normalise_bbox(x0: float, y0: float, x1: float, y1: float,
                   W: float, H: float) -> List[float]:
    """
    Pixel (or point) box -> [0,1] rectangle, rounded to 6 decimals.

    Orders the corners so x0 < x1 and y0 < y1 regardless of how the engine
    reported them, which keeps the result a valid ocr-render-verify box (a reversed box would
    otherwise draw an A6/A7 verdict at load time).
    """
    lo_x, hi_x = sorted((x0, x1))
    lo_y, hi_y = sorted((y0, y1))
    return [round(lo_x / W, 6), round(lo_y / H, 6),
            round(hi_x / W, 6), round(hi_y / H, 6)]


def quad_to_bbox(quad: List[List[float]], W: float, H: float) -> List[float]:
    """
    Four corner points -> axis-aligned [0,1] rectangle (the enclosing box).

    Engines such as EasyOCR report a four-point polygon. ocr-render-verify's contract is
    rectangles (decision D-033), so the adapter flattens the quad to its
    axis-aligned bounding box. On an unskewed page (the only supported case,
    D-045) the four points already form an axis-aligned rectangle, so this is
    exact; on a skewed page it would inflate, which is why skew is out of scope
    and the caller's responsibility to prevent.
    """
    xs = [p[0] for p in quad]
    ys = [p[1] for p in quad]
    return normalise_bbox(min(xs), min(ys), max(xs), max(ys), W, H)


def _is_pdf(source_path: Union[str, Path]) -> bool:
    """True if the path names a PDF, by extension (case-insensitive)."""
    return str(source_path).lower().endswith('.pdf')


def load_raster(source_path: Union[str, Path],
                dpi: int = 300,
                page_index: int = 0):
    """
    Load a source document as a PIL RGB image, rasterising a PDF page if needed.

    This is the shared front door that lets the raster engines (Tesseract,
    EasyOCR) accept BOTH images and PDFs (decision D-048): an image is opened
    directly, while a PDF page is rendered to a raster at `dpi` via PyMuPDF. The
    PyMuPDF import is lazy and happens only on the PDF branch, so an image-only
    workflow never needs PyMuPDF installed and `import ocr_render_verify.adapters` still pulls
    in no engine.

    For an image source, `dpi` and `page_index` are ignored and the bytes are
    opened unchanged — so an adapter's behaviour on an image is exactly what it
    was before this helper existed (no baseline shift).

    Returns a PIL Image in RGB mode.
    """
    from PIL import Image  # lazy: keep `import ocr_render_verify.adapters` engine-free

    if _is_pdf(source_path):
        try:
            import fitz  # PyMuPDF — lazy, PDF branch only
        except ImportError as e:
            raise RuntimeError(
                'Reading a PDF source requires PyMuPDF. Install it with: '
                'pip install pymupdf') from e
        import io as _io
        doc = fitz.open(source_path)
        try:
            if page_index < 0 or page_index >= doc.page_count:
                raise ValueError(
                    f'page_index {page_index} out of range for a '
                    f'{doc.page_count}-page PDF')
            pix = doc[page_index].get_pixmap(dpi=dpi)
            png_bytes = pix.tobytes('png')
        finally:
            doc.close()
        return Image.open(_io.BytesIO(png_bytes)).convert('RGB')

    return Image.open(source_path).convert('RGB')


# Adapter functions are imported lazily by name to avoid importing any engine
# at package import time.
def get_adapter(name: str):
    """Return the extract_to_file callable for a named engine, importing lazily."""
    name = name.lower()
    if name == 'tesseract':
        from .tesseract import extract_to_file
    elif name == 'pymupdf':
        from .pymupdf import extract_to_file
    elif name == 'easyocr':
        from .easyocr import extract_to_file
    else:
        raise ValueError(
            f"unknown adapter {name!r}; available: tesseract, pymupdf, easyocr")
    return extract_to_file


__all__ = ['SCHEMA_VERSION', 'build_document', 'write_document',
           'normalise_bbox', 'quad_to_bbox', 'load_raster', 'get_adapter']
