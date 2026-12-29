"""
ocr_render_verify.fonts
===========
Bundled font management for the ocr-render-verify library.

FONT_PATHS is the single list of font file paths used by all reconstruction
algorithms (GPA, GPA_BL, NMw, orientation detection) and by GCC voting.
It always points to the bundled fonts in ocr_render_verify/fonts/data/ — identical on
Linux, Windows, and macOS. System fonts are never used. Results are therefore
bit-for-bit reproducible across all platforms.

Font bundle contents (20 fonts, all open-source):
    DejaVu Sans       Regular, Bold, Oblique, BoldOblique
    DejaVu Serif      Regular, Bold, Italic, BoldItalic
    Liberation Sans   Regular, Bold, Italic, BoldItalic
    Liberation Serif  Regular, Bold, Italic, BoldItalic
    FreeSerif         Regular, Bold, Italic, BoldItalic

Note: 20 bundled fonts are a temporary measure. A purpose-built font set
for pharmaceutical documents is on the roadmap.

First-time setup (download once, fonts cached permanently after that):

    python -m ocr_render_verify.fonts.downloader

Or from Python:

    from ocr_render_verify.fonts.downloader import ensure_fonts
    ensure_fonts()
"""

from __future__ import annotations

import os
from typing import List

from ocr_render_verify.fonts.downloader import FONTS_DIR, EXPECTED_FONTS, ensure_fonts


# ---------------------------------------------------------------------------
# Canonical font order — identical on every platform.
# Ordered so diverse styles are sampled early when only a subset is used.
# ---------------------------------------------------------------------------

_ORDERED_NAMES: List[str] = [
    # DejaVu Sans — primary family (critical for sans-serif documents)
    'DejaVuSans.ttf',
    'DejaVuSans-Bold.ttf',
    'DejaVuSans-Oblique.ttf',
    'DejaVuSans-BoldOblique.ttf',
    # Liberation Sans  (≈ Arial metric-compatible)
    'LiberationSans-Regular.ttf',
    'LiberationSans-Bold.ttf',
    'LiberationSans-Italic.ttf',
    'LiberationSans-BoldItalic.ttf',
    # Liberation Serif  (≈ Times New Roman metric-compatible)
    'LiberationSerif-Regular.ttf',
    'LiberationSerif-Bold.ttf',
    'LiberationSerif-Italic.ttf',
    'LiberationSerif-BoldItalic.ttf',
    # DejaVu Serif
    'DejaVuSerif.ttf',
    'DejaVuSerif-Bold.ttf',
    'DejaVuSerif-Italic.ttf',
    'DejaVuSerif-BoldItalic.ttf',
    # FreeSerif  (≈ Times New Roman / Georgia)
    'FreeSerif.ttf',
    'FreeSerifBold.ttf',
    'FreeSerifItalic.ttf',
    'FreeSerifBoldItalic.ttf',
]


# ---------------------------------------------------------------------------
# Font verification
# ---------------------------------------------------------------------------

def _missing_fonts() -> List[str]:
    """Return names of bundled fonts that are not present on disk."""
    return [
        name for name in _ORDERED_NAMES
        if not os.path.exists(os.path.join(FONTS_DIR, name))
    ]


def verify_fonts() -> None:
    """
    Ensure all 20 bundled fonts are present in ocr_render_verify/fonts/data/.

    If any are missing, attempts to download the bundle automatically.
    Raises RuntimeError if the download fails or fonts are still missing
    after the attempt.

    Called automatically by get_font_paths() and at library startup.
    Never falls back to system fonts — results must be platform-identical.
    """
    missing = _missing_fonts()
    if not missing:
        return

    # Attempt automatic download
    try:
        ensure_fonts(verbose=True)
    except Exception as exc:
        raise RuntimeError(
            f"ocr_render_verify: font bundle download failed ({exc}).\n"
            f"  {len(missing)} font(s) missing from {FONTS_DIR}:\n"
            + ''.join(f"    {n}\n" for n in missing) +
            "  Run manually:  python -m ocr_render_verify.fonts.downloader\n"
            "  Or download from: https://packages.ubuntu.com/"
        ) from exc

    # Verify again after download attempt
    still_missing = _missing_fonts()
    if still_missing:
        raise RuntimeError(
            f"ocr_render_verify: font bundle incomplete after download attempt.\n"
            f"  {len(still_missing)} font(s) still missing from {FONTS_DIR}:\n"
            + ''.join(f"    {n}\n" for n in still_missing) +
            "  Run manually:  python -m ocr_render_verify.fonts.downloader"
        )


def get_font_paths() -> List[str]:
    """
    Return absolute paths to all 20 bundled fonts, in canonical order.

    Calls verify_fonts() first — downloads the bundle if not present.
    Safe to call multiple times; after the first successful call the
    fonts are on disk and subsequent calls are instant.

    Raises RuntimeError if fonts cannot be found or downloaded.
    """
    verify_fonts()
    return [os.path.join(FONTS_DIR, name) for name in _ORDERED_NAMES]


def _load_font_paths_no_download() -> List[str]:
    """
    Return font paths that already exist WITHOUT triggering any download.

    Called at module import time so that `import ocr_render_verify` is always instant.
    If fonts are missing, returns an empty list — the first call to
    reconstruct() or get_font_paths() will trigger verify_fonts().
    """
    if not os.path.isdir(FONTS_DIR):
        return []
    return [
        os.path.join(FONTS_DIR, name)
        for name in _ORDERED_NAMES
        if os.path.exists(os.path.join(FONTS_DIR, name))
    ]


# ---------------------------------------------------------------------------
# Module-level constant — imported by all modules that need fonts.
#
# Populated immediately if fonts already exist in ocr_render_verify/fonts/data/.
# If empty on import, the first call to reconstruct() triggers verify_fonts()
# which downloads the bundle and raises RuntimeError if that fails.
# ---------------------------------------------------------------------------

FONT_PATHS: List[str] = _load_font_paths_no_download()
