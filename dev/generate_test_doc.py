"""
dev/generate_test_doc.py
========================
Stage 2 — Synthetic document generator.

Generates:
    dev/source/test_doc_v1.pdf          — A4 pharmaceutical-style test document
    dev/source/test_doc_v1_ground_truth.json  — paired ground truth

Set ORV_DEV_SOURCE to write to another folder (the test suite does this).

This document is distributable. Every name, number and sentence on it is invented;
no text is taken from a real certificate.
All fonts are from the ocr-render-verify bundled font set (ocr_render_verify/fonts/data/).

Run from the ocr-render-verify/ directory:
    python dev/generate_test_doc.py

The document covers:
  - Pharmaceutical jargon (certificates, lot numbers, regulatory strings)
  - Deliberate confusable-character cases (GCC test targets)
  - Typographic variation (regular/bold/italic/bold-italic, sans/serif, 8-14pt)
  - Background variation (white, dark, light gray)
  - All four orientations (0°, 90°, 180°, 270°)
  - Word-length stress tests (single letters, Roman numerals, long words)
  - Tight inter-line spacing (tests line_grouping)
"""

import sys
import os
import json
import math

# ---------------------------------------------------------------------------
# reportlab install check
# ---------------------------------------------------------------------------
try:
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.pdfmetrics import stringWidth
except ImportError:
    print("reportlab not installed — installing now...")
    import subprocess
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'reportlab', '-q'])
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.pdfmetrics import stringWidth

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_HERE  = os.path.dirname(os.path.abspath(__file__))
_ROOT  = os.path.dirname(_HERE)
_FONTS = os.path.join(_ROOT, 'ocr_render_verify', 'fonts', 'data')
_OUT   = os.environ.get('ORV_DEV_SOURCE') or os.path.join(_HERE, 'source')

PDF_PATH = os.path.join(_OUT, 'test_doc_v1.pdf')
GT_PATH  = os.path.join(_OUT, 'test_doc_v1_ground_truth.json')

os.makedirs(_OUT, exist_ok=True)

# ---------------------------------------------------------------------------
# Page constants
# ---------------------------------------------------------------------------
PAGE_W = 595.275
PAGE_H = 841.890
MARGIN = 40.0

# ---------------------------------------------------------------------------
# Font registration
# Use name aliases to avoid collisions with any reportlab built-ins
# ---------------------------------------------------------------------------
FONT_MAP = {
    'DS':   ('DejaVuSans',               'DejaVuSans.ttf'),
    'DSB':  ('DejaVuSans-Bold',          'DejaVuSans-Bold.ttf'),
    'DSI':  ('DejaVuSans-Oblique',       'DejaVuSans-Oblique.ttf'),
    'DSBI': ('DejaVuSans-BoldOblique',   'DejaVuSans-BoldOblique.ttf'),
    'LS':   ('LiberationSerif',          'LiberationSerif-Regular.ttf'),
    'LSB':  ('LiberationSerif-Bold',     'LiberationSerif-Bold.ttf'),
    'LSI':  ('LiberationSerif-Italic',   'LiberationSerif-Italic.ttf'),
    'LSBI': ('LiberationSerif-BoldItalic', 'LiberationSerif-BoldItalic.ttf'),
}
# Map alias → reportlab name
ALIAS = {alias: rl_name for alias, (rl_name, _) in FONT_MAP.items()}


def register_fonts():
    for alias, (rl_name, filename) in FONT_MAP.items():
        path = os.path.join(_FONTS, filename)
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Bundled font missing: {path}\n"
                f"Run: python -m ocr_render_verify.fonts.downloader"
            )
        pdfmetrics.registerFont(TTFont(rl_name, path))


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------
def wwidth(text, alias, size):
    """Word width in points."""
    return stringWidth(text, ALIAS[alias], size)


def face_metrics(alias, size):
    """Return (ascent, descent) in points. descent is negative."""
    face = pdfmetrics.getFont(ALIAS[alias]).face
    return face.ascent * size / 1000.0, face.descent * size / 1000.0


def rotated_bbox(word, alias, size, pivot_x, pivot_y, angle_ccw_deg):
    """
    Axis-aligned page-space PDF bounding box for a word drawn at
    (pivot_x, pivot_y) with the given CCW rotation in degrees.
    Returns (pdf_x0, pdf_y0, pdf_x1, pdf_y1).
    """
    w = wwidth(word, alias, size)
    asc, desc = face_metrics(alias, size)
    corners_local = [(0, desc), (w, desc), (w, asc), (0, asc)]
    rad = math.radians(angle_ccw_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    page = [
        (pivot_x + lx * ca - ly * sa,
         pivot_y + lx * sa + ly * ca)
        for lx, ly in corners_local
    ]
    xs = [p[0] for p in page]
    ys = [p[1] for p in page]
    return min(xs), min(ys), max(xs), max(ys)


def pdf_to_norm(pdf_x0, pdf_y0, pdf_x1, pdf_y1):
    """
    Convert PDF coordinates (pts, y-up, bottom-left origin) to
    ocr-render-verify normalised coordinates (fraction, y-down, top-left origin).
    Values are NOT clipped — words at the page edge may legitimately
    have bbox coordinates slightly outside [0, 1], and those cases are
    intentional test conditions (e.g. QUALITY in the 90° orientation
    block extends ~8pt below the bottom margin).
    """
    return [
        pdf_x0 / PAGE_W,
        (PAGE_H - pdf_y1) / PAGE_H,
        pdf_x1 / PAGE_W,
        (PAGE_H - pdf_y0) / PAGE_H,
    ]


def ocr_render_verify_orientation(angle_ccw_deg):
    """
    Convert reportlab CCW angle to ocr-render-verify orientation_deg.
    ocr-render-verify convention: orientation_deg is CW rotation from horizontal.
      0   → normal horizontal (left to right)
      90  → text reads top-to-bottom
      180 → text upside-down (right to left)
      270 → text reads bottom-to-top

    Mapping (CCW angle → ocr-render-verify deg):
      0°  CCW → 0°   ocr-render-verify
      270° CCW (= -90° CCW) → 90°  ocr-render-verify  (top-to-bottom)
      180° CCW → 180° ocr-render-verify
      90°  CCW → 270° ocr-render-verify (bottom-to-top)
    """
    # Normalise to [0, 360) to handle negative angles (-90 → 270)
    a = int(angle_ccw_deg) % 360
    mapping = {0: 0, 270: 90, 180: 180, 90: 270}
    return mapping.get(a, 0)


# ---------------------------------------------------------------------------
# Document builder
# ---------------------------------------------------------------------------
class Builder:
    """
    Thin wrapper around the reportlab canvas.
    Tracks every drawn word with its exact page-space bounding box,
    then produces the ground-truth JSON.
    """

    def __init__(self, c):
        self.c = c
        self.words = []
        self._id  = 0
        self.y    = PAGE_H - MARGIN   # current baseline y (PDF y-up)

    # ── internal ───────────────────────────────────────────────────────────

    def _record(self, word, alias, size, pivot_x, pivot_y,
                angle=0, dark_bg=False, section='', tags=None,
                gcc_info=None):
        """Render one word and store its ground truth entry."""
        # Render
        self.c.saveState()
        self.c.setFont(ALIAS[alias], size)
        self.c.translate(pivot_x, pivot_y)
        if angle:
            self.c.rotate(angle)
        self.c.drawString(0, 0, word)
        self.c.restoreState()

        # Bounding box
        bpdf = rotated_bbox(word, alias, size, pivot_x, pivot_y, angle)
        bnorm = pdf_to_norm(*bpdf)

        entry = {
            'word_id':       self._id,
            'text':          word,
            'bbox_norm':     [round(v, 6) for v in bnorm],
            'bbox_pdf_pts':  [round(v, 3) for v in bpdf],
            'font':          ALIAS[alias],
            'size_pt':       size,
            'dark_background': dark_bg,
            'orientation_deg': ocr_render_verify_orientation(angle),
            'section':       section,
            'tags':          tags or [],
        }
        if gcc_info:
            entry['gcc_test'] = gcc_info

        self.words.append(entry)
        self._id += 1
        return wwidth(word, alias, size)

    # ── public drawing helpers ─────────────────────────────────────────────

    def gap(self, pts):
        """Move current y down by pts."""
        self.y -= pts

    def hline(self, text, alias, size, x=None, y=None,
              dark_bg=False, section='', tags=None,
              space_override=None, gcc_infos=None):
        """
        Draw space-separated words left-to-right.
        If y is None, uses and advances self.y.
        Returns the x position after the last word.
        """
        if x is None:
            x = MARGIN
        auto_y = (y is None)
        if auto_y:
            y = self.y

        words  = text.split()
        space  = space_override if space_override is not None else wwidth(' ', alias, size)
        cx = x
        for i, word in enumerate(words):
            gi = gcc_infos[i] if gcc_infos and i < len(gcc_infos) else None
            self._record(word, alias, size, cx, y,
                         dark_bg=dark_bg, section=section,
                         tags=tags, gcc_info=gi)
            cx += wwidth(word, alias, size) + space

        if auto_y:
            asc, desc = face_metrics(alias, size)
            # advance to next line (1.4× leading by default)
            self.y -= size * 1.4
        return cx

    def hline_tight(self, text, alias, size, x=None, leading_mul=1.1,
                    dark_bg=False, section='', tags=None):
        """Draw a line and advance y with tight leading."""
        if x is None:
            x = MARGIN
        y = self.y
        words = text.split()
        space = wwidth(' ', alias, size)
        cx = x
        for word in words:
            self._record(word, alias, size, cx, y,
                         dark_bg=dark_bg, section=section, tags=tags)
            cx += wwidth(word, alias, size) + space
        self.y -= size * leading_mul
        return cx

    def vline_90(self, words_list, alias, size, pivot_x, y_start,
                 section='', gap=5.0, tags=None):
        """
        Draw words in 90° orientation (top-to-bottom reading).
        Each word is placed below the previous in page space.
        pivot_x: x-coordinate of the rotation pivot (the narrow axis).
        y_start: page y where the first word's "top" is placed.
        """
        # angle_ccw=-90 gives ocr-render-verify orientation_deg=90 (top-to-bottom)
        py = y_start
        for word in words_list:
            w = wwidth(word, alias, size)
            self._record(word, alias, size, pivot_x, py,
                         angle=-90, section=section, tags=tags)
            py -= (w + gap)

    def vline_270(self, words_list, alias, size, pivot_x, y_start,
                  section='', gap=5.0, tags=None):
        """
        Draw words in 270° orientation (bottom-to-top reading).
        Each word is placed above the previous in page space.
        pivot_x: x-coordinate of the rotation pivot.
        y_start: page y where the first word's "bottom" is placed.
        """
        # angle_ccw=90 gives ocr-render-verify orientation_deg=270 (bottom-to-top)
        py = y_start
        for word in words_list:
            w = wwidth(word, alias, size)
            self._record(word, alias, size, pivot_x, py,
                         angle=90, section=section, tags=tags)
            py += (w + gap)

    def hline_180(self, text, alias, size, pivot_x, pivot_y,
                  section='', tags=None):
        """
        Draw words in 180° orientation (upside-down, right-to-left).
        Words are placed from right (pivot_x) moving left.
        """
        # angle_ccw=180 gives ocr-render-verify orientation_deg=180 (upside-down)
        words = text.split()
        space = wwidth(' ', alias, size)
        # For 180°, local +x maps to page -x, so words go left.
        # We draw them at increasing local x (normal string spacing).
        self._record_180_line(words, alias, size, pivot_x, pivot_y,
                              section=section, tags=tags)

    def _record_180_line(self, words, alias, size, pivot_x, pivot_y,
                         section='', tags=None):
        """Helper: 180° words drawn as a single rotated string."""
        space = wwidth(' ', alias, size)
        cx_local = 0
        for word in words:
            # pivot_x is where local x=0 maps to in page space.
            # For the second word, we need local cx_local offset.
            # We render each word separately at pivot offset.
            self.c.saveState()
            self.c.setFont(ALIAS[alias], size)
            self.c.translate(pivot_x, pivot_y)
            self.c.rotate(180)
            self.c.drawString(cx_local, 0, word)
            self.c.restoreState()

            # Compute page bbox: (a, b) → (px - a, py - b) for 180°
            w = wwidth(word, alias, size)
            asc, desc = face_metrics(alias, size)
            # Local corners of this word: (cx_local, desc) to (cx_local+w, asc)
            # Page: x ∈ [pivot_x - (cx_local+w), pivot_x - cx_local]
            #        y ∈ [pivot_y - asc,           pivot_y - desc]
            bpdf = (
                pivot_x - (cx_local + w),
                pivot_y - asc,
                pivot_x - cx_local,
                pivot_y - desc,
            )
            bnorm = pdf_to_norm(*bpdf)
            entry = {
                'word_id':       self._id,
                'text':          word,
                'bbox_norm':     [round(v, 6) for v in bnorm],
                'bbox_pdf_pts':  [round(v, 3) for v in bpdf],
                'font':          ALIAS[alias],
                'size_pt':       size,
                'dark_background': False,
                'orientation_deg': 180,
                'section':       section,
                'tags':          tags or [],
            }
            self.words.append(entry)
            self._id += 1
            cx_local += w + space

    # ── background helpers ─────────────────────────────────────────────────

    def fill_rect(self, x0, y0, x1, y1, r, g, b):
        """Fill a rectangle with RGB color (values 0-1)."""
        self.c.saveState()
        self.c.setFillColorRGB(r, g, b)
        self.c.rect(x0, y0, x1 - x0, y1 - y0, fill=1, stroke=0)
        self.c.restoreState()

    def set_fill(self, r, g, b):
        self.c.setFillColorRGB(r, g, b)

    def reset_fill(self):
        self.c.setFillColorRGB(0, 0, 0)

    # ── ground truth output ────────────────────────────────────────────────

    def ground_truth(self):
        """Build and return the complete ground truth dictionary."""
        tags_index = {}
        fonts_used = set()
        sizes_used = set()
        orientations = set()

        for w in self.words:
            fonts_used.add(w['font'])
            sizes_used.add(w['size_pt'])
            orientations.add(w['orientation_deg'])
            for tag in w['tags']:
                tags_index.setdefault(tag, []).append(w['word_id'])

        return {
            'document':        'test_doc_v1',
            'version':         1,
            'created':         'June 2026',
            'page_width_pt':   PAGE_W,
            'page_height_pt':  PAGE_H,
            'margin_pt':       MARGIN,
            'total_words':     len(self.words),
            'words':           self.words,
            'validation_summary': {
                'total_words':              len(self.words),
                'orientations_present':     sorted(orientations),
                'fonts_used':               sorted(fonts_used),
                'sizes_used_pt':            sorted(sizes_used),
                'has_dark_background':      any(w['dark_background'] for w in self.words),
                'has_gray_background':      any('gray_background' in w['tags'] for w in self.words),
                'has_gcc_positive_test':    any('gcc_positive' in w['tags'] for w in self.words),
                'has_single_letter_upper':  any('single_letter_upper' in w['tags'] for w in self.words),
                'has_single_letter_lower':  any('single_letter_lower' in w['tags'] for w in self.words),
                'has_roman_numeral_upper':  any('roman_upper' in w['tags'] for w in self.words),
                'has_roman_numeral_lower':  any('roman_lower' in w['tags'] for w in self.words),
                'has_confusable_chars':     any('confusable' in w['tags'] for w in self.words),
                'has_tight_spacing':        any('tight_spacing' in w['tags'] for w in self.words),
                'has_long_words':           any('long_word' in w['tags'] for w in self.words),
                'tag_counts':               {k: len(v) for k, v in sorted(tags_index.items())},
            },
        }


# ---------------------------------------------------------------------------
# Document generation
# ---------------------------------------------------------------------------

def generate():
    print(f"Generating {PDF_PATH} ...")
    c = rl_canvas.Canvas(PDF_PATH, pagesize=(PAGE_W, PAGE_H))
    b = Builder(c)

    x0 = MARGIN   # left margin
    xr = PAGE_W - MARGIN  # right boundary

    # ── Section 1: Title ──────────────────────────────────────────────────
    c.setFillColorRGB(0, 0, 0)
    b.y = PAGE_H - MARGIN - 4
    b.hline('OCR Synthetic Test Document v1', 'DSB', 14,
            section='title', tags=['title'])
    b.gap(6)

    # ── Section 2: Certificate fields ────────────────────────────────────
    fields = [
        ('Product:',          'SynthMix Buffer Assembly With Inserts'),
        ('Lot Number:',       'LOT-2024-SYN-001'),
        ('Catalogue Number:', '12-3456-78'),
        ('Date Manufacture:', '2024-01-15'),
        ('Expiration Date:',  '2026-01-15'),
        ('Country Origin:',   'United States of America'),
    ]
    for label, value in fields:
        b.hline(f'{label} {value}', 'DS', 10,
                section='cert_fields', tags=['field'])
    b.gap(8)

    # ── Section 3: Body paragraph ─────────────────────────────────────────
    body_lines = [
        'This page is one synthetic test fixture and it describes no real',
        'product. Every name, number and date printed here was invented for',
        'checking OCR output and the sample kit was never made or sold.',
    ]
    for line in body_lines:
        b.hline(line, 'DS', 10, section='body', tags=['body'])
    b.gap(8)

    # ── Section 4: Technical specifications ──────────────────────────────
    specs = [
        ('DS',   8,  'Autoclave: 121\u00b0C/15min Pass'),
        ('DS',   10, 'Gamma Irradiation: 27.5-45.0 kGy Confirmed'),
        ('DSB',  12, 'Bioburden: Class VI USP <88>'),
        ('DSI',  10, 'Regulatory: EMA/410/01 Compliance Confirmed'),
        ('LSB',  10, 'Quality: ISO 9001 Certified Management System'),
        ('LS',   8,  'Sterility: USP <71> Bioburden Limits Pass'),
    ]
    for alias, size, text in specs:
        b.hline(text, alias, size, section='tech_specs', tags=['spec'])
    b.gap(8)

    # ── Section 5: Confusable character test block ────────────────────────
    b.hline('— CONFUSABLE CHARACTER TEST CASES —', 'DSB', 8,
            section='confusable_header', tags=['section_label'])
    b.gap(2)

    # GCC positive target: LLG rendered, correct text = LLC
    gcc_pos = {
        'is_positive':        True,
        'correct_text':       'LLC',
        'confusable_char':    'G',
        'expected_substitute': 'C',
        'expected_verdict':   'AMBIGUOUS',
        'notes': (
            'G rendered where C is correct. GCC should flag G->C as AMBIGUOUS '
            'because G and C share an open-right arc; G loses its crossbar at small sizes.'
        ),
    }
    # Draw the five confusable words on one line
    confusable_words = [
        ('LLG',      ['gcc_positive', 'confusable'], gcc_pos),
        ('GLYCOL',   ['confusable'],                 None),
        ('L0T-001',  ['confusable'],                 None),
        ('1SO-9001', ['confusable'],                 None),
        ('S5ULFATE', ['confusable'],                 None),
    ]
    cx = x0
    space = wwidth(' ', 'DS', 12)
    for word, tags, gi in confusable_words:
        b._record(word, 'DS', 12, cx, b.y,
                  section='confusable', tags=tags, gcc_info=gi)
        cx += wwidth(word, 'DS', 12) + space * 2
    b.y -= 12 * 1.6
    b.gap(8)

    # ── Section 6: Word length stress test ───────────────────────────────
    b.hline('— WORD LENGTH STRESS TEST —', 'DSB', 8,
            section='word_length_header', tags=['section_label'])
    b.gap(2)

    # Single uppercase letters embedded in pharmaceutical context.
    # Punctuation attaches to surrounding words, never to the single letter,
    # so each letter is a standalone token for bounding-box testing.
    # Punctuation used: comma , semicolon ; colon : period . single-quote ' double-quote "
    b.hline(
        "Analyte, A 'Bioburden'; B Colony: C Inoculation. I \"Viability\"; V Xenobiotic. X",
        'DS', 12, section='word_length', tags=['single_letter_upper'])
    # Single lowercase letters — same structure, lowercase pharma terms
    b.hline(
        "analyte, a 'bioburden'; b colony: c inoculation. i \"viability\"; v xenobiotic. x",
        'DS', 12, section='word_length', tags=['single_letter_lower'])
    # Roman numerals uppercase — clinical trial phases and quality grades
    b.hline(
        "Phase, I 'Trial'; II \"Grade\": III Class. IV Section, VI Stage; VIII Article. XI",
        'DS', 12, section='word_length', tags=['roman_upper'])
    # Roman numerals lowercase — same structure, lowercase context
    b.hline(
        "phase, i 'trial'; ii \"grade\": iii class. iv section, vi stage; viii article. xi",
        'DS', 12, section='word_length', tags=['roman_lower'])
    # Short words and long words on same line
    b.hline('pH UV ml Pharmacopoeia Chromatography Spectrophotometry', 'DS', 12,
            section='word_length',
            tags=['short_word', 'short_word', 'short_word',
                  'long_word', 'long_word', 'long_word'])
    b.gap(8)

    # ── Section 7: Tight inter-line spacing ──────────────────────────────
    b.hline('— TIGHT LINE SPACING TEST —', 'DSB', 8,
            section='tight_header', tags=['section_label'])
    b.gap(2)
    tight_lines = [
        'Description Limits Result Status',
        'Autoclave Pass/Fail Pass Approved',
        'Sterility <10CFU 0CFU Pass',
        'Bioburden <100 5 Pass',
        'Endotoxin <0.5EU 0.1EU Pass',
    ]
    for line in tight_lines:
        b.hline_tight(line, 'DS', 8, leading_mul=1.1,
                      section='tight_spacing', tags=['tight_spacing'])
    b.gap(5)

    # ── Section 8: Gray background ────────────────────────────────────────
    # Box bounds derived from font metrics: ascent above first baseline,
    # descent below second baseline, plus padding on all sides.
    _asc8, _desc8 = face_metrics('DS', 10)
    _lead8 = 10 * 1.4
    _pad8  = 5
    _box8_top = b.y + _asc8 + _pad8          # above first-line ascender
    _box8_bot = b.y - _lead8 + _desc8 - _pad8 # below second-line descender
    b.fill_rect(x0 - 4, _box8_bot, xr + 4, _box8_top, 0.93, 0.93, 0.93)
    b.set_fill(0.1, 0.1, 0.1)
    b.hline('ISO 9001 Certified Sample Management Record', 'DS', 10,
            dark_bg=False, section='gray_bg', tags=['gray_background'])
    b.hline('Country of Origin: United States of America', 'DS', 10,
            dark_bg=False, section='gray_bg', tags=['gray_background'])
    b.reset_fill()
    b.y = _box8_bot - _pad8  # continue below the box
    b.gap(14)

    # ── Section 9: Dark background ────────────────────────────────────────
    _asc9, _desc9 = face_metrics('DSB', 12)
    _lead9 = 12 * 1.4
    _pad9  = 5
    _box9_top = b.y + _asc9 + _pad9
    _box9_bot = b.y - _lead9 + _desc9 - _pad9
    b.fill_rect(x0 - 4, _box9_bot, xr + 4, _box9_top, 0.1, 0.16, 0.29)
    b.set_fill(1, 1, 1)  # white text
    b.hline('Synthetic Certificate Quality Dark Section', 'DSB', 12,
            dark_bg=True, section='dark_bg', tags=['dark_background'])
    b.hline('LOT-SYN-2024-001 APPROVED STERILE', 'DSB', 12,
            dark_bg=True, section='dark_bg', tags=['dark_background'])
    b.reset_fill()
    b.y = _box9_bot - _pad9  # continue below the box
    b.gap(14)

    # ── Section 10: Serif body text ───────────────────────────────────────
    b.hline('Each invented value on this page follows an ISO 9001', 'LS', 10,
            section='serif_body', tags=['serif'])
    b.hline('style layout chosen only to exercise serif text.', 'LS', 10,
            section='serif_body', tags=['serif'])
    b.gap(10)

    # ── Section 11: Orientation blocks ───────────────────────────────────
    # Available space: y from 40 to b.y
    orient_top = b.y
    orient_bot = MARGIN
    orient_h   = orient_top - orient_bot   # available height

    # Horizontal division: left | center | right
    strip_w = (xr - x0) / 3.0
    x_90_pivot  = x0 + strip_w * 0.5                 # center of left strip
    x_180_pivot = x0 + strip_w * 1.5 + strip_w * 0.5 # center of middle strip
    x_270_pivot = x0 + strip_w * 2.5                 # center of right strip

    # Background tints to make blocks visible
    b.fill_rect(x0, orient_bot, x0 + strip_w, orient_top, 0.96, 0.98, 1.0)
    b.fill_rect(x0 + strip_w, orient_bot, x0 + strip_w * 2, orient_top, 1.0, 0.98, 0.96)
    b.fill_rect(x0 + strip_w * 2, orient_bot, xr, orient_top, 0.96, 1.0, 0.97)

    # Labels (0° orientation, small, at top of each strip)
    label_y = orient_top - 2
    for lbl, lx in [('90° block', x0 + 4),
                     ('180° block', x0 + strip_w + 4),
                     ('270° block', x0 + strip_w * 2 + 4)]:
        b._record(lbl, 'DS', 7, lx, label_y,
                  section='orient_label', tags=['orientation_label'])
    label_y -= 10

    # 90° block — top-to-bottom reading (orientation_deg=90)
    words_90 = ['CERTIFIED', 'STERILE', 'APPROVED', 'QUALITY']
    b.vline_90(words_90, 'DS', 10, x_90_pivot, label_y,
               section='orientation_90', tags=['orientation_90'], gap=6)

    # 180° block — upside-down text (orientation_deg=180)
    # Two lines of 180° text at different heights
    mid_y_180 = (orient_top + orient_bot) / 2.0
    b.hline_180('Example Laboratories AB', 'DS', 10,
                x0 + strip_w * 2 - 4, mid_y_180 + 16,
                section='orientation_180', tags=['orientation_180'])
    b.hline_180('31415 SYN APPROVED', 'DS', 10,
                x0 + strip_w * 2 - 4, mid_y_180 - 2,
                section='orientation_180', tags=['orientation_180'])

    # 270° block — bottom-to-top reading (orientation_deg=270)
    words_270 = ['Certificate', 'of', 'Quality', 'Global']
    b.vline_270(words_270, 'DS', 10, x_270_pivot, orient_bot + 5,
                section='orientation_270', tags=['orientation_270'], gap=6)

    # ── Finish ─────────────────────────────────────────────────────────────
    c.save()
    print(f"  PDF written: {PDF_PATH}")

    # ── Ground truth JSON ──────────────────────────────────────────────────
    gt = b.ground_truth()
    with open(GT_PATH, 'w', encoding='utf-8') as f:
        json.dump(gt, f, indent=2, ensure_ascii=False)
    print(f"  JSON written: {GT_PATH}")

    return gt


# ---------------------------------------------------------------------------
# Validation report
# ---------------------------------------------------------------------------

def report(gt):
    vs = gt['validation_summary']
    print(f"\n{'─'*55}")
    print(f"  Total words       : {vs['total_words']}")
    print(f"  Orientations      : {vs['orientations_present']}")
    print(f"  Fonts used        : {len(vs['fonts_used'])} families")
    print(f"  Sizes used (pt)   : {vs['sizes_used_pt']}")
    print(f"  Dark background   : {vs['has_dark_background']}")
    print(f"  Gray background   : {vs['has_gray_background']}")
    print(f"  GCC positive test : {vs['has_gcc_positive_test']}")
    print(f"  Single letters ↑  : {vs['has_single_letter_upper']}")
    print(f"  Single letters ↓  : {vs['has_single_letter_lower']}")
    print(f"  Roman numerals ↑  : {vs['has_roman_numeral_upper']}")
    print(f"  Roman numerals ↓  : {vs['has_roman_numeral_lower']}")
    print(f"  Long words        : {vs['has_long_words']}")
    print(f"  Tight spacing     : {vs['has_tight_spacing']}")
    print(f"\n  Tag counts:")
    for tag, count in vs['tag_counts'].items():
        if not tag.startswith('section_label') and not tag == 'orientation_label':
            print(f"    {tag:30s}: {count}")
    print(f"{'─'*55}")
    print(f"\nDev visual: open {PDF_PATH}")
    print("Check: orientations, legibility at 8pt, dark/gray backgrounds,")
    print("       single letters, Roman numerals, confusable test words.")


if __name__ == '__main__':
    register_fonts()
    gt = generate()
    report(gt)
