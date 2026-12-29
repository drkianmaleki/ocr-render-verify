"""
font_downloader.py
==================
Download the recon font bundle into recon/fonts/.

All fonts are open-source: DejaVu under the Bitstream Vera licence, Liberation 1.07.4 under
the GPL v2 with exceptions, GNU FreeFont under the GPL v3 or later with the font exception.
The licence texts are in ocr_render_verify/fonts/licenses/.
Source: Ubuntu package archive (stable, versioned, always available).

Usage
-----
From Python:
    from ocr_render_verify.fonts.downloader import ensure_fonts
    ensure_fonts()          # downloads only what is missing; silent if complete

From the command line:
    python -m ocr_render_verify.fonts.downloader          # download all fonts
    python -m ocr_render_verify.fonts.downloader --check  # report what is missing

Design
------
Downloaded once, used everywhere.  The recon/fonts/ directory is the
single source of truth for FONT_PATHS on every platform (Linux, Windows,
macOS).  No platform-specific font detection is needed.

Eventually recon will ship its own curated font bundle and this downloader
will no longer be needed.  For now it fetches from Ubuntu's package archive
because:
  - Ubuntu packages are versioned, stable, and free
  - The .deb format (ar + tar) is handled by Python's stdlib (io, tarfile)
  - No external dependencies required
  - The same URLs work from any operating system
"""

from __future__ import annotations

import os
import sys
from typing import Dict, List

# NOTE: io, tarfile, and urllib.request are imported lazily inside the
# functions that use them.  Importing urllib.request at module level
# triggers the import chain
#   urllib.request → http.client → email.parser → email.feedparser → email.errors
# On Python 3.14 / Windows the frozen-importlib bootstrap for email.errors
# raises KeyboardInterrupt during module loading.  Deferring the import to
# call-time (inside download_fonts / _extract_ttfs_from_deb) avoids this.

# ── Directory where fonts are stored (inside the recon package) ──────────────
FONTS_DIR: str = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')

# ── Package definitions ───────────────────────────────────────────────────────
# Each entry describes one .deb package and which TTF files to extract from it.
# Filenames are matched by basename only (path inside the archive is ignored).

_PACKAGES: List[Dict] = [
    {
        'name': 'DejaVu Sans + Serif core (Regular, Bold)',
        'url':  ('http://archive.ubuntu.com/ubuntu/pool/main/f/fonts-dejavu/'
                 'fonts-dejavu-core_2.37-2build1_all.deb'),
        'fonts': [
            'DejaVuSans.ttf',
            'DejaVuSans-Bold.ttf',
            'DejaVuSerif.ttf',
            'DejaVuSerif-Bold.ttf',
        ],
    },
    {
        'name': 'DejaVu Sans + Serif extra (Oblique, Italic variants)',
        'url':  ('http://archive.ubuntu.com/ubuntu/pool/main/f/fonts-dejavu/'
                 'fonts-dejavu-extra_2.37-2build1_all.deb'),
        'fonts': [
            'DejaVuSans-Oblique.ttf',
            'DejaVuSans-BoldOblique.ttf',
            'DejaVuSerif-Italic.ttf',
            'DejaVuSerif-BoldItalic.ttf',
        ],
    },
    {
        'name': 'Liberation Sans & Serif (8 variants)',
        'url':  ('http://archive.ubuntu.com/ubuntu/pool/main/f/fonts-liberation/'
                 'fonts-liberation_1.07.4-11_all.deb'),
        'fonts': [
            'LiberationSans-Regular.ttf',
            'LiberationSans-Bold.ttf',
            'LiberationSans-Italic.ttf',
            'LiberationSans-BoldItalic.ttf',
            'LiberationSerif-Regular.ttf',
            'LiberationSerif-Bold.ttf',
            'LiberationSerif-Italic.ttf',
            'LiberationSerif-BoldItalic.ttf',
        ],
    },
    {
        'name': 'FreeFont Serif (4 variants)',
        'url':  ('http://archive.ubuntu.com/ubuntu/pool/main/f/fonts-freefont/'
                 'fonts-freefont-ttf_20120503-10_all.deb'),
        'fonts': [
            'FreeSerif.ttf',
            'FreeSerifBold.ttf',
            'FreeSerifItalic.ttf',
            'FreeSerifBoldItalic.ttf',
        ],
    },
]

# Flat list of every font filename expected in recon/fonts/
EXPECTED_FONTS: List[str] = [f for pkg in _PACKAGES for f in pkg['fonts']]


# ── .deb extraction helpers ───────────────────────────────────────────────────

def _parse_ar(data: bytes) -> Dict[str, bytes]:
    """
    Parse a .deb (ar archive) into {member_name: bytes}.

    The ar format is simple:
      - 8-byte magic '!<arch>\\n'
      - Repeated 60-byte headers followed by file data
    Python's stdlib has no ar module, so we parse it directly.
    """
    if not data.startswith(b'!<arch>\n'):
        raise ValueError('Not a valid ar archive (bad magic bytes)')
    members: Dict[str, bytes] = {}
    pos = 8
    while pos + 60 <= len(data):
        name   = data[pos      : pos + 16].rstrip().decode('ascii', errors='replace').rstrip('/')
        size   = int(data[pos + 48 : pos + 58].rstrip())
        pos   += 60
        members[name] = data[pos : pos + size]
        pos   += size + (size % 2)          # ar pads members to even byte boundaries
    return members


def _extract_ttfs_from_deb(deb_bytes: bytes, wanted: List[str]) -> Dict[str, bytes]:
    """
    Extract specific TTF files from a .deb package.

    Parameters
    ----------
    deb_bytes : raw bytes of the .deb file
    wanted    : list of font basenames to extract (e.g. ['DejaVuSans.ttf'])

    Returns
    -------
    dict mapping filename → file bytes for every found font.
    Silently skips fonts not present in the archive.
    """
    import io        # lazy – avoids module-level urllib chain on Python 3.14
    import tarfile   # lazy – same reason

    ar = _parse_ar(deb_bytes)

    # Locate the data.tar.* member (may be .gz, .bz2, .xz, or .zst)
    data_key = next((k for k in ar if k.startswith('data.tar')), None)
    if data_key is None:
        raise ValueError('No data.tar member found in .deb archive')

    ext = data_key.split('data.tar')[-1].lstrip('.')
    if ext == 'zst':
        # zstd is not in Python stdlib — decompress with the zstandard package
        # if available; otherwise fall back gracefully
        try:
            import zstandard as zstd          # type: ignore
            dctx = zstd.ZstdDecompressor()
            raw  = dctx.decompress(ar[data_key], max_output_size=200 * 1024 * 1024)
            tf_fileobj = io.BytesIO(raw)
            mode = 'r:'
        except ImportError:
            raise RuntimeError(
                'This .deb uses zstd compression (Ubuntu 22.04+) but the '
                "'zstandard' package is not installed.  "
                "Run: pip install zstandard"
            )
    else:
        tf_fileobj = io.BytesIO(ar[data_key])
        mode = {'gz': 'r:gz', 'bz2': 'r:bz2', 'xz': 'r:xz'}.get(ext, 'r:*')

    found: Dict[str, bytes] = {}
    wanted_set = set(wanted)
    with tarfile.open(fileobj=tf_fileobj, mode=mode) as tf:
        for member in tf.getmembers():
            basename = os.path.basename(member.name)
            if basename in wanted_set:
                fobj = tf.extractfile(member)
                if fobj is not None:
                    found[basename] = fobj.read()
    return found


# ── Public API ────────────────────────────────────────────────────────────────

def fonts_ready() -> bool:
    """Return True if every expected font file exists in recon/fonts/."""
    return all(
        os.path.exists(os.path.join(FONTS_DIR, f))
        for f in EXPECTED_FONTS
    )


def missing_fonts() -> List[str]:
    """Return list of font filenames not yet downloaded."""
    return [f for f in EXPECTED_FONTS
            if not os.path.exists(os.path.join(FONTS_DIR, f))]


def download_fonts(verbose: bool = True) -> List[str]:
    """
    Download all recon fonts into recon/fonts/.

    Safe to call multiple times — already-present fonts are skipped.
    Returns list of absolute paths to all font files (present + downloaded).

    Parameters
    ----------
    verbose : print progress to stdout
    """
    os.makedirs(FONTS_DIR, exist_ok=True)

    import urllib.request   # lazy – avoids Python 3.14 frozen-email crash at import time

    for pkg in _PACKAGES:
        needed = [f for f in pkg['fonts']
                  if not os.path.exists(os.path.join(FONTS_DIR, f))]

        if not needed:
            if verbose:
                print(f'  ✓  {pkg["name"]}')
            continue

        if verbose:
            print(f'  ↓  {pkg["name"]} …', end='  ', flush=True)

        req = urllib.request.Request(
            pkg['url'],
            headers={'User-Agent': 'recon-font-downloader/1.0'},
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            deb_bytes = r.read()

        extracted = _extract_ttfs_from_deb(deb_bytes, needed)

        for fname, fdata in extracted.items():
            dest = os.path.join(FONTS_DIR, fname)
            with open(dest, 'wb') as fh:
                fh.write(fdata)

        if verbose:
            found = list(extracted.keys())
            missing_still = [f for f in needed if f not in extracted]
            print(f'{len(found)} saved', end='')
            if missing_still:
                print(f'  (not found in archive: {missing_still})', end='')
            print()

    paths = [os.path.join(FONTS_DIR, f) for f in EXPECTED_FONTS
             if os.path.exists(os.path.join(FONTS_DIR, f))]
    return paths


def ensure_fonts(verbose: bool = False) -> List[str]:
    """
    Ensure all recon fonts are present, downloading any that are missing.

    This is the function called by font_config.py on first use.
    verbose=False by default so normal recon runs stay quiet unless fonts
    are actually being downloaded for the first time.

    Returns list of absolute paths to all available font files.
    """
    if fonts_ready():
        return [os.path.join(FONTS_DIR, f) for f in EXPECTED_FONTS]

    missing = missing_fonts()
    print(f'ocr_render_verify: downloading {len(missing)} font(s) to {FONTS_DIR}')
    print(f'       (this happens once; fonts are reused on subsequent runs)')
    paths = download_fonts(verbose=True)
    print(f'ocr_render_verify: font bundle ready — {len(paths)} fonts in ocr_render_verify/fonts/data/')
    return paths


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description='Download the bundled font set')
    ap.add_argument('--check', action='store_true',
                    help='Report missing fonts without downloading')
    ap.add_argument('--force', action='store_true',
                    help='Re-download all fonts even if already present')
    args = ap.parse_args()

    print(f'ocr_render_verify font bundle  →  {FONTS_DIR}')
    print()

    if args.check:
        missing = missing_fonts()
        if not missing:
            print('All fonts present ✓')
        else:
            print(f'Missing ({len(missing)}):')
            for f in missing:
                print(f'  {f}')
        sys.exit(0 if not missing else 1)

    if args.force:
        import shutil
        if os.path.isdir(FONTS_DIR):
            shutil.rmtree(FONTS_DIR)
        print('Cleared existing fonts (--force)\n')

    paths = download_fonts(verbose=True)
    print(f'\n✓ {len(paths)}/{len(EXPECTED_FONTS)} fonts ready')
