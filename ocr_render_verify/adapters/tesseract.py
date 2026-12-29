"""
Tesseract adapter — word-level, axis-aligned rectangles.

Runs Tesseract via subprocess (no pytesseract, no pandas), parses its TSV output,
and writes a schema-v1 ocr-render-verify input file. The subprocess approach is deliberate:
it avoids the pandas/pyarrow dependency chain and works on Python 3.14, where
some of pytesseract's dependencies lag.

This is the reference adapter. Tesseract emits word-level boxes that are already
axis-aligned rectangles, so it exercises the simplest shape of the contract.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple, Union

from . import normalise_bbox, write_document, load_raster, _is_pdf


def _find_tesseract(tesseract_cmd: Optional[str] = None) -> str:
    """Locate the tesseract executable: explicit arg, env var, or PATH."""
    if tesseract_cmd:
        return tesseract_cmd
    env = os.environ.get('TESSERACT_CMD')
    if env:
        return env
    # Common Windows install location, else rely on PATH.
    win = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
    if os.name == 'nt' and os.path.exists(win):
        return win
    return 'tesseract'


def extract(source_path: Union[str, Path],
            tesseract_cmd: Optional[str] = None,
            dpi: int = 300,
            page_index: int = 0) -> Tuple[List[dict], int, int]:
    """
    Run Tesseract on an image OR a PDF and return (units, W, H).

    units are {text, bbox_norm} dicts. W, H are the source pixel dimensions used
    for normalisation. Empty-text and negative-confidence rows are dropped here
    because they are not extractions; genuinely empty units are ocr-render-verify's concern
    at load time, not something to invent.

    Both input types are accepted (decision D-048). A PDF page is rasterised at
    `dpi` via the shared `load_raster` helper before OCR; an image is opened
    unchanged, so behaviour on an image is byte-for-byte what it was before PDF
    support was added (no baseline shift). `page_index` selects the PDF page and
    is ignored for images.
    """
    from PIL import Image  # lazy: keep `import ocr_render_verify.adapters` engine-free

    tess = _find_tesseract(tesseract_cmd)

    if _is_pdf(source_path):
        # We rendered this raster ourselves, so its DPI is known and trustworthy.
        img = load_raster(source_path, dpi=dpi, page_index=page_index).convert('RGB')
        W, H = img.size
        tess_dpi, use_dpi_flag = dpi, True
    else:
        img = Image.open(source_path).convert('RGB')
        W, H = img.size

        # DPI handling, preserved from the proven dev extractor: only pass --dpi
        # when the image carries explicit, trustworthy DPI metadata. Passing
        # --dpi 300 to a ~200 DPI image miscalibrates Tesseract's character-size
        # model and degrades recognition (small symbols, degree signs,
        # superscripts all suffer). With no trustworthy metadata, omit --dpi and
        # let Tesseract auto-detect.
        try:
            dpi_raw = img.info.get('dpi')
            jfif_unit = img.info.get('jfif_unit', 0)   # 0=none, 1=DPI, 2=DPCM
            if dpi_raw is not None and jfif_unit == 1:
                raw = dpi_raw[0] if isinstance(dpi_raw, (tuple, list)) else dpi_raw
                tess_dpi, use_dpi_flag = max(70, int(raw)), True
            elif dpi_raw is not None and jfif_unit == 2:
                raw = dpi_raw[0] if isinstance(dpi_raw, (tuple, list)) else dpi_raw
                tess_dpi, use_dpi_flag = max(70, int(raw * 2.54)), True
            else:
                tess_dpi, use_dpi_flag = 300, False
        except (TypeError, ValueError):
            tess_dpi, use_dpi_flag = 300, False

    tmp_fd, tmp_path = tempfile.mkstemp(suffix='.tiff')
    os.close(tmp_fd)
    try:
        img.save(tmp_path, format='TIFF', dpi=(tess_dpi, tess_dpi))

        cmd = [tess, tmp_path, 'stdout']
        if use_dpi_flag:
            cmd += ['--dpi', str(tess_dpi)]
        cmd += ['-l', 'eng', '--oem', '3', '--psm', '3', 'tsv']

        try:
            result = subprocess.run(
                cmd, capture_output=True,
                encoding='utf-8',   # Tesseract emits UTF-8; Windows default is cp1252
                errors='replace',
                check=True,
            )
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f'Tesseract failed:\n{e.stderr}') from e
        except FileNotFoundError as e:
            raise RuntimeError(
                f'Tesseract executable not found at {tess!r}. Install Tesseract, or '
                f'set TESSERACT_CMD, or pass tesseract_cmd=.') from e
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    tsv = result.stdout.strip()
    if not tsv:
        return [], W, H

    rows = tsv.split('\n')
    header = rows[0].split('\t')
    units = []
    for line in rows[1:]:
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
            x = int(row['left']); y = int(row['top'])
            w = int(row['width']); h = int(row['height'])
        except (KeyError, ValueError):
            continue
        units.append({'text': text, 'bbox_norm': normalise_bbox(x, y, x + w, y + h, W, H)})

    return units, W, H


def extract_to_file(source_path: Union[str, Path],
                    out_path: Union[str, Path],
                    tesseract_cmd: Optional[str] = None,
                    dpi: int = 300,
                    page_index: int = 0) -> Path:
    """Run Tesseract on `source_path` (image or PDF) and write a schema-v1 file to `out_path`."""
    units, _, _ = extract(source_path, tesseract_cmd=tesseract_cmd,
                          dpi=dpi, page_index=page_index)
    return write_document(units, out_path)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: python -m ocr_render_verify.adapters.tesseract <source_image> <out.json>')
    p = extract_to_file(sys.argv[1], sys.argv[2])
    print(f'wrote {p}')
