"""
types.py
========
All data structures for the recon library.
No logic here — only type definitions.
"""

from __future__ import annotations
from typing import Dict, List, Optional, Any, NamedTuple, Tuple
import numpy as np
from PIL import Image


# ---------------------------------------------------------------------------
# Core unit type
# ---------------------------------------------------------------------------

# TextUnit: minimal contract
# Required:  text (str), bbox_norm ([x0,y0,x1,y1] normalised [0,1])
# Optional:  conf (float), region (str)
# Added by ocr_render_verify: tbox ([x0,y0,x1,y1])  — computed tight bounding box
TextUnit = Dict[str, Any]


# ---------------------------------------------------------------------------
# Per-character x-positioning type
# ---------------------------------------------------------------------------

class CharPositions(NamedTuple):
    """
    Per-character x-spans for one word, produced by either positioning method.
    Both column_profile (GPA) and baseline_x produce this same type so that
    downstream consumers (reconstruction, cross-check, GCC) work against one
    interface regardless of which method was used.

    word_text    : the word string these spans belong to.
    spans        : one entry per character in word_text.
                   (x_start, x_end) inclusive column indices in the tight crop.
                   None for floating characters (-, deg, >, TM) that have no
                   baseline contact and no column-profile run.
    method       : 'column_profile' | 'baseline_x'
    baseline_row : the pixel row used for detection (baseline_x only; None
                   for column_profile).
    """
    word_text:    str
    spans:        List[Optional[Tuple[int, int]]]
    method:       str
    baseline_row: Optional[int]


# ---------------------------------------------------------------------------
# Metric types
# ---------------------------------------------------------------------------

class IouTriple(NamedTuple):
    """
    A single IoU measurement reported as five numbers.

    iou      : intersection / union  [0,1]  — higher is better
    surplus  : recon-only / union    [0,1]  — lower is better
               recon has ink, source does not
    deficit  : source-only / union   [0,1]  — lower is better
               source has ink, recon does not

    Identity: iou + surplus + deficit = 1 always.
    This means the three values fully partition the union into
    matched, over-rendered, and under-rendered pixels.

    Diagnostic patterns:
      high surplus only  → over-rendering (recon adds too much)
      high deficit only  → under-rendering (recon misses too much)
      high both          → misaligned (right amount, wrong position)

    red_fraction : source-only / source_ink  (legacy, kept for compat)
    blue_fraction: recon-only  / recon_ink   (legacy, kept for compat)
    """
    iou:           float
    surplus:       float
    deficit:       float
    red_fraction:  float
    blue_fraction: float

    def __repr__(self):
        return (f"IouTriple(iou={self.iou:.4f}, "
                f"surplus={self.surplus:.4f}, "
                f"deficit={self.deficit:.4f})")


ZERO_IOU = IouTriple(iou=0.0, surplus=0.0, deficit=0.0,
                     red_fraction=0.0, blue_fraction=0.0)


# ---------------------------------------------------------------------------
# GCC types
# ---------------------------------------------------------------------------

class GccFlag:
    """
    One (original_character, substitute) comparison result from GCC.
    """
    def __init__(self,
                 char_idx:   int,
                 original:   str,
                 substitute: str,
                 sub_wins:   int,
                 orig_wins:  int,
                 tied:       int,
                 total_fonts: int,
                 fraction:   float,
                 verdict:    str):
        self.char_idx   = char_idx
        self.original   = original
        self.substitute = substitute
        self.sub_wins   = sub_wins
        self.orig_wins  = orig_wins
        self.tied       = tied
        self.total_fonts = total_fonts
        self.fraction   = fraction
        self.verdict    = verdict   # 'AMBIGUOUS' | 'CLEAN'

    def to_dict(self) -> dict:
        return {
            'char_idx':   self.char_idx,
            'original':   self.original,
            'substitute': self.substitute,
            'sub_wins':   self.sub_wins,
            'orig_wins':  self.orig_wins,
            'tied':       self.tied,
            'total_fonts': self.total_fonts,
            'fraction':   self.fraction,
            'verdict':    self.verdict,
        }


class GccWordResult:
    """
    GCC result for a single word.  Always present in ReconResult.gcc_results
    when GCC was run, even if flags is empty.
    """
    def __init__(self,
                 word_idx:       int,
                 text:           str,
                 bbox_norm:      List[float],
                 tbox: List[float],
                 flags:          List['GccFlag'],
                 ran:            bool):
        self.word_idx        = word_idx
        self.text            = text
        self.bbox_norm       = bbox_norm
        self.tbox = tbox
        self.flags           = flags
        self.ran             = ran

    @property
    def is_ambiguous(self) -> bool:
        """True if at least one flag has verdict AMBIGUOUS."""
        return any(f.verdict == 'AMBIGUOUS' for f in self.flags)

    @property
    def ambiguous_flags(self) -> List['GccFlag']:
        """Only the flags with verdict AMBIGUOUS."""
        return [f for f in self.flags if f.verdict == 'AMBIGUOUS']

    def to_dict(self) -> dict:
        return {
            'ran':   self.ran,
            'flags': [f.to_dict() for f in self.flags],
        }


# ---------------------------------------------------------------------------
# Per-word result
# ---------------------------------------------------------------------------

class WordResult:
    """
    Reconstruction result for a single extracted word.
    """
    def __init__(self,
                 text:            str,
                 bbox_norm:       List[float],
                 tbox: List[float],
                 iou_bbox:        IouTriple,
                 iou_tight:       IouTriple,
                 weight:          str,
                 line_idx:        int,
                 orientation_deg: int = 0,
                 method_name:     str = ''):
        self.text            = text
        self.bbox_norm       = bbox_norm
        self.tbox = tbox
        self.iou_bbox        = iou_bbox
        self.iou_tight       = iou_tight
        self.weight          = weight
        self.line_idx        = line_idx
        self.orientation_deg = orientation_deg
        self.method_name     = method_name    # 'NM' | 'GPA' | 'NMw'

    def to_dict(self) -> dict:
        return {
            'text':            self.text,
            'bbox_norm':       self.bbox_norm,
            'tbox': self.tbox,
            'iou_bbox':        self.iou_bbox._asdict(),
            'iou_tight':       self.iou_tight._asdict(),
            'weight':          self.weight,
            'line_idx':        self.line_idx,
            'orientation_deg': self.orientation_deg,
            'method_name':     self.method_name,
        }


# ---------------------------------------------------------------------------
# Per-region result
# ---------------------------------------------------------------------------

class RegionResult:
    """
    Reconstruction result for a named document region.
    """
    def __init__(self,
                 name:      str,
                 bbox_norm: List[float],
                 iou:       IouTriple,
                 words:     Optional[List[WordResult]] = None):
        self.name      = name
        self.bbox_norm = bbox_norm
        self.iou       = iou
        self.words     = words or []

    def to_dict(self) -> dict:
        return {
            'name':      self.name,
            'bbox_norm': self.bbox_norm,
            'iou':       self.iou._asdict(),
            'words':     [w.to_dict() for w in self.words],
        }


# ---------------------------------------------------------------------------
# Full reconstruction result
# ---------------------------------------------------------------------------

class ReconResult:
    """
    Complete result of a reconstruct() call.

    Attributes
    ----------
    all_units   : List[Unit]       — every Unit supplied, in input order, including
                                     those that abstained at the door with an
                                     A-code and were never examined. This is the
                                     denominator for recall: recall is units
                                     certified PASS divided by units supplied.
    page_iou    : IouTriple        — full-page metric
    page_recon  : np.ndarray       — full-page bool reconstruction mask
    source_arr  : np.ndarray       — original source image (H,W,3)
    regions     : Dict[str, RegionResult]
    words       : List[WordResult]  — per-word reconstruction results
    units       : List[TextUnit]    — original units with tbox added
    gcc_results : List[GccWordResult] — empty if GCC was not run (run_gcc=False)
    """

    def __init__(self,
                 all_units:   list,
                 page_iou:    IouTriple,
                 page_recon:  np.ndarray,
                 source_arr:  np.ndarray,
                 regions:     Optional[Dict[str, RegionResult]] = None,
                 words:       Optional[List[WordResult]] = None,
                 units:       Optional[List[TextUnit]] = None,
                 dark_bg_mask: Optional[np.ndarray] = None,
                 gcc_results: Optional[List['GccWordResult']] = None):
        self.all_units    = all_units
        self.page_iou     = page_iou
        self.page_recon   = page_recon
        self.source_arr   = source_arr
        self.regions      = regions or {}
        self.words        = words or []
        self.units        = units or []
        self.dark_bg_mask = (dark_bg_mask if dark_bg_mask is not None
                             else np.zeros(source_arr.shape[:2], dtype=bool))
        self.gcc_results  = gcc_results or []

    def image_output(self,
                     panels:         List[str],
                     format:         str = 'png',
                     path:           Optional[str] = None,
                     threshold_spec: str = '0.5,0.25,0.25') -> Image.Image:
        """
        Render selected panels side by side.

        Available panels
        ----------------
        'source'          original source image
        'recon'           reconstruction on white canvas
        'overlay'         source blended with recon (45% recon)
        'diff'            red/blue/black pixel diff
        'diff_word_iou'   diff annotated with (IoU/Surplus/Deficit) per word
        'diff_page_iou'   diff annotated with full-page IoU
        'diff_region_iou' diff annotated with per-region IoU
        'boxes_original'  source with original extractor bboxes
        'boxes_tight'     source with tight bboxes
        'diff_gcc'        source with boxes around GCC-flagged words

        threshold_spec
        --------------
        Controls box colours in diff_word_iou.
        Format: 'iou_min,surplus_max,deficit_max'  e.g. '0.5,0.25,0.25'
        Append * to any value to draw only failing boxes: '0.3*,0.1*,0.2*'
        """
        from ocr_render_verify.output.visualise import image_output as _image_output
        return _image_output(self, panels, format=format, path=path,
                             threshold_spec=threshold_spec)

    def to_json(self, path: Optional[str] = None) -> str:
        """
        Serialise full result to JSON.
        Returns JSON string; also saves to path if provided.
        """
        from ocr_render_verify.output.export import to_json as _to_json
        return _to_json(self, path=path)


# ---------------------------------------------------------------------------
# Unit — a single extracted text unit (Step 1 input contract, D-033)
# ---------------------------------------------------------------------------

class Unit:
    """
    One extracted text unit: a claim and a location.

    THE CONTRACT
    ------------
    A caller supplies exactly two things per unit:

        text       the string the extraction engine claims is there. May contain
                   spaces. ocr-render-verify does not know or care whether it is a character,
                   a word, a phrase, or a whole line, and never splits it.
        bbox_norm  where to look: [x0, y0, x1, y1], normalised to [0,1].

    Every other key a caller supplies is dropped, silently and by design, so that
    a caller cannot disturb ocr-render-verify by including extra fields.

    "bbox_norm is the question, text is the claim." No question means ocr-render-verify does
    not know where to look, so the unit cannot be examined at all. No claim means
    there is somewhere to look but the engine asserted nothing about it — ocr-render-verify
    can still look, and still answers.

    FROZEN vs COMPUTED
    ------------------
    `text` and `bbox_norm` are the caller's claim. They are read-only after
    construction: ocr-render-verify reads them and must never rewrite them. They are exposed
    as properties with no setters.

    Everything else is ocr-render-verify's own working state and is mutable. Each is None
    until the pipeline stage that computes it has run. That is deliberate: a
    half-filled Unit is a trace of how far the pipeline got. A unit with
    verdict=AMBIGUOUS, reason='A2', tbox=None, method=None says plainly that it
    abstained at the door and nothing downstream ever ran on it.

    Note the contrast with the historical `u.get('tbox', u['bbox_norm'])` pattern
    that this class replaces. That fallback silently substituted the loose bbox
    when the tight one had not been computed, producing a wrong-but-plausible
    number with no error. `self.tbox = None` fails loudly instead.

    VALIDATION IS THE CONSTRUCTOR
    -----------------------------
    A Unit validates itself at construction and there is no way to make one
    without doing so. Content problems do NOT raise: they set an AMBIGUOUS
    verdict with an A-code, because a unit ocr-render-verify cannot certify is exactly what
    the AMBIGUOUS class exists for. See ocr_render_verify/codes.py.

    Checks run in a fixed order and the first failure wins; a Unit carries
    exactly one reason. bbox_norm is checked before text because a unit with no
    usable location cannot be examined at all, whereas empty text is a legitimate
    input meaning the engine claimed nothing.
    """

    __slots__ = ('_text', '_bbox_norm', '_raw_bbox', 'tbox', 'orientation_deg',
                 'method', 'sd', 'verdict', 'reason', 'dark_background')

    def __init__(self, text, bbox_norm):
        self._raw_bbox = bbox_norm          # kept verbatim for diagnostics
        self._text = text
        self._bbox_norm = None

        # ocr-render-verify's working state — None means "not computed yet"
        self.tbox = None
        self.orientation_deg = None
        self.method = None
        self.sd = None
        self.verdict = None
        self.reason = None
        # Per-unit background polarity, from detect_background (decision D-049):
        #   True  -> dark background, light ink
        #   False -> light background, dark ink
        #   None  -> not computed yet
        # Stored so the polarity is decided once and reused, rather than
        # recomputed at each site that needs it (the tbox and orientation passes
        # currently each recompute it). Like tbox and orientation_deg, this is
        # populated once the pipeline stage runs on Unit objects directly; the
        # current dict-based stages carry the parallel value on their own dicts.
        self.dark_background = None

        code = self._check(text, bbox_norm)
        # A valid box is retained even when the unit abstains on a text code
        # (A1/A10/A11): those mean the claim is absent, not the location.
        if code is None or code in ('A1', 'A10', 'A11'):
            self._bbox_norm = tuple(float(v) for v in bbox_norm)
        if code is not None:
            self.verdict = 'AMBIGUOUS'
            self.reason = code

    @staticmethod
    def _check(text, bbox_norm):
        """Return the A-code of the first failed check, or None if the unit is usable."""
        import math as _math

        _MISSING = Unit._MISSING

        # -- bbox_norm: the question. Checked first; without it nothing can be examined.
        if bbox_norm is _MISSING:
            return 'A2'
        if bbox_norm is None:
            return 'A3'
        if isinstance(bbox_norm, (str, bytes)) or not hasattr(bbox_norm, '__len__'):
            return 'A4'
        if len(bbox_norm) != 4:
            return 'A4'
        for v in bbox_norm:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return 'A5'
            if not _math.isfinite(v):
                return 'A5'
        x0, y0, x1, y1 = (float(v) for v in bbox_norm)
        if x0 >= x1:
            return 'A6'
        if y0 >= y1:
            return 'A7'
        if any(v < 0.0 or v > 1.0 for v in (x0, y0, x1, y1)):
            return 'A9'

        # -- text: the claim.
        if text is _MISSING:
            return 'A10'
        if not isinstance(text, str):
            return 'A11'
        if text.strip() == '':
            return 'A1'

        return None

    # sentinel distinguishing "key absent" from "key present and null"
    class _MissingType:
        def __repr__(self):
            return '<missing>'
    _MISSING = _MissingType()

    # -- the caller's claim: read-only ------------------------------------
    @property
    def text(self):
        return self._text

    @property
    def bbox_norm(self):
        """The validated box, or None if this unit abstained on a bbox A-code."""
        return self._bbox_norm

    @property
    def raw_bbox(self):
        """Whatever the caller actually supplied, verbatim. For diagnostics."""
        return self._raw_bbox

    # -- helpers ----------------------------------------------------------
    @property
    def certifiable(self):
        """True if no gate has concluded a verdict yet, so examination can proceed."""
        return self.verdict is None

    def abstain(self, code):
        """Record an AMBIGUOUS verdict. First gate wins; a later gate never overwrites."""
        if self.verdict is None:
            self.verdict = 'AMBIGUOUS'
            self.reason = code
        return self

    @classmethod
    def from_raw(cls, raw):
        """
        Build a Unit from one caller-supplied mapping.

        Reads exactly two keys and ignores every other key present — this single
        expression is the drop rule, the copy rule, and the validator at once.
        """
        return cls(raw.get('text', cls._MISSING), raw.get('bbox_norm', cls._MISSING))

    def to_dict(self):
        """
        The two contract fields as a plain dict.

        Used by the transitional shim in reconstruct(): the pipeline still reads
        units as dicts at 81 sites, and these dicts are freshly minted and owned
        by ocr-render-verify, so the pipeline writing onto them cannot touch caller data.
        """
        return {'text': self._text, 'bbox_norm': list(self._bbox_norm or [])}

    def __repr__(self):
        v = f' {self.verdict}/{self.reason}' if self.verdict else ''
        return f'<Unit {self._text!r} {self._bbox_norm}{v}>'
