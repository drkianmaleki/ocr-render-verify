"""
matching.py
===========
Text-driven matching between two lists of TextUnits.

Why text-driven?
    Tesseract and PyMuPDF use incompatible coordinate spaces (different
    origins, scaling, and text-block groupings). Pure spatial matching
    produces near-zero IoU even when both extractors find the same words.
    Matching on text content first, then using spatial proximity as a
    tiebreaker, gives stable pairings across extractor types.

Algorithm
---------
1. Build a cost matrix C[i,j] for every (unit_a, unit_b) pair:
       cost = 1 - score(a, b)
       score = alpha_text * text_sim(a, b) + alpha_space * spatial_sim(a, b)
   where:
       text_sim    = normalised edit-distance similarity (0→1)
       spatial_sim = 2D Gaussian similarity on bbox centre distance (0→1)

2. Solve the linear sum assignment (Hungarian algorithm) on C.

3. Accept a match only if score >= MIN_MATCH_SCORE.

4. Return MatchResult containing matched pairs, unmatched units,
   match_rate, and a flag indicating whether metrics are computable.

Constants
---------
MIN_MATCH_SCORE  : float = 0.5   — minimum score to accept a pair
MIN_MATCH_RATE   : float = 0.20  — below this, flag metrics as unreliable
ALPHA_TEXT       : float = 0.80  — weight on text similarity
ALPHA_SPACE      : float = 0.20  — weight on spatial similarity
SPATIAL_SIGMA    : float = 0.10  — Gaussian sigma for spatial sim (normalised)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple, Optional

import numpy as np

from ocr_render_verify.types import TextUnit
from ocr_render_verify.config import CFG


# ---------------------------------------------------------------------------
# Pure Python linear sum assignment (Hungarian algorithm)
# Drop-in replacement for scipy.optimize.linear_sum_assignment.
# No external dependencies — works on any Python version.
#
# Algorithm: shortest augmenting path (Jonker–Volgenant style).
# Complexity: O(n · m²) — fast enough for typical OCR word counts (≤500).
# ---------------------------------------------------------------------------

def _linear_sum_assignment(cost_matrix: np.ndarray):
    """
    Solve the linear sum assignment problem.

    Parameters
    ----------
    cost_matrix : ndarray, shape (n, m)
        Cost of assigning row i to column j.

    Returns
    -------
    row_ind : ndarray, shape (k,)   k = min(n, m)
    col_ind : ndarray, shape (k,)
        Optimal assignment indices.
    """
    C = np.asarray(cost_matrix, dtype=np.float64)
    n, m = C.shape
    if n == 0 or m == 0:
        return np.zeros(0, dtype=int), np.zeros(0, dtype=int)

    # Algorithm requires n <= m; transpose if not.
    transposed = n > m
    if transposed:
        C = C.T
        n, m = C.shape

    INF = np.inf
    u    = np.zeros(n + 1)           # row potentials   (1-indexed)
    v    = np.zeros(m + 1)           # column potentials (1-indexed)
    p    = np.zeros(m + 1, dtype=int)  # p[j] = row assigned to col j; 0 = free
    way  = np.zeros(m + 1, dtype=int)

    for i in range(1, n + 1):
        p[0] = i
        j0   = 0
        dist = np.full(m + 1, INF)
        used = np.zeros(m + 1, dtype=bool)

        while True:
            used[j0] = True
            i0 = p[j0]
            j1 = -1
            delta = INF
            for j in range(1, m + 1):
                if not used[j]:
                    val = C[i0 - 1, j - 1] - u[i0] - v[j]
                    if val < dist[j]:
                        dist[j] = val
                        way[j]  = j0
                    if dist[j] < delta:
                        delta = dist[j]
                        j1    = j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j]    -= delta
                else:
                    dist[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break

        while j0:
            p[j0] = p[way[j0]]
            j0    = way[j0]

    # Extract assignment: p[j] holds the 1-indexed row for column j.
    col_ind = np.zeros(n, dtype=int)
    for j in range(1, m + 1):
        if 1 <= p[j] <= n:
            col_ind[p[j] - 1] = j - 1
    row_ind = np.arange(n, dtype=int)

    if transposed:
        return col_ind, row_ind
    return row_ind, col_ind

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

MIN_MATCH_SCORE : float = CFG.matching.min_match_score
MIN_MATCH_RATE  : float = CFG.matching.min_match_rate
ALPHA_TEXT      : float = CFG.matching.alpha_text
ALPHA_SPACE     : float = CFG.matching.alpha_space
SPATIAL_SIGMA   : float = CFG.matching.spatial_sigma


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class MatchedPair:
    unit_a    : TextUnit
    unit_b    : TextUnit
    score     : float          # combined similarity score [0,1]
    text_sim  : float          # text similarity component
    spatial_sim: float         # spatial similarity component


@dataclass
class MatchResult:
    pairs          : List[MatchedPair]
    unmatched_a    : List[TextUnit]   # units in A with no match
    unmatched_b    : List[TextUnit]   # units in B with no match
    match_rate     : float            # len(pairs) / max(len(A), len(B))
    metrics_valid  : bool             # False if match_rate < MIN_MATCH_RATE


# ---------------------------------------------------------------------------
# Similarity functions
# ---------------------------------------------------------------------------

def _edit_distance(s1: str, s2: str) -> int:
    """Standard Levenshtein edit distance."""
    s1, s2 = s1.lower(), s2.lower()
    m, n = len(s1), len(s2)
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev = dp[:]
        dp[0] = i
        for j in range(1, n + 1):
            if s1[i-1] == s2[j-1]:
                dp[j] = prev[j-1]
            else:
                dp[j] = 1 + min(prev[j], dp[j-1], prev[j-1])
    return dp[n]


def text_similarity(a: str, b: str) -> float:
    """Normalised edit-distance similarity in [0,1]. 1 = identical."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    max_len = max(len(a), len(b))
    return 1.0 - _edit_distance(a, b) / max_len


def _centre(bbox_norm: List[float]) -> Tuple[float, float]:
    x0, y0, x1, y1 = bbox_norm
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0


def spatial_similarity(a: TextUnit, b: TextUnit,
                       sigma: float = SPATIAL_SIGMA) -> float:
    """
    Gaussian similarity on normalised centre distance.
    Returns 1 when centres coincide, decays with distance.
    """
    cx_a, cy_a = _centre(a["bbox_norm"])
    cx_b, cy_b = _centre(b["bbox_norm"])
    dist_sq = (cx_a - cx_b) ** 2 + (cy_a - cy_b) ** 2
    return float(np.exp(-dist_sq / (2.0 * sigma ** 2)))


# ---------------------------------------------------------------------------
# Cost matrix
# ---------------------------------------------------------------------------

def _build_cost_matrix(units_a: List[TextUnit],
                       units_b: List[TextUnit],
                       alpha_text: float  = ALPHA_TEXT,
                       alpha_space: float = ALPHA_SPACE,
                       sigma: float       = SPATIAL_SIGMA) -> np.ndarray:
    """
    Returns cost matrix of shape (len_a, len_b).
    cost[i,j] = 1 - combined_score(a[i], b[j])
    """
    n, m = len(units_a), len(units_b)
    cost = np.ones((n, m), dtype=np.float64)

    for i, a in enumerate(units_a):
        for j, b in enumerate(units_b):
            ts = text_similarity(a["text"], b["text"])
            ss = spatial_similarity(a, b, sigma)
            score = alpha_text * ts + alpha_space * ss
            cost[i, j] = 1.0 - score

    return cost


# ---------------------------------------------------------------------------
# Main matching function
# ---------------------------------------------------------------------------

def match(units_a: List[TextUnit],
          units_b: List[TextUnit],
          alpha_text:   float = ALPHA_TEXT,
          alpha_space:  float = ALPHA_SPACE,
          sigma:        float = SPATIAL_SIGMA,
          min_score:    float = MIN_MATCH_SCORE,
          min_rate:     float = MIN_MATCH_RATE) -> MatchResult:
    """
    Match units_a to units_b using text-driven Hungarian assignment.

    Parameters
    ----------
    units_a, units_b : List[TextUnit]
        Extracted word lists from two sources (e.g. baseline vs perturbed,
        or Tesseract vs PyMuPDF).
    alpha_text   : weight on text similarity (default 0.80)
    alpha_space  : weight on spatial similarity (default 0.20)
    sigma        : spatial Gaussian sigma in normalised coords (default 0.10)
    min_score    : minimum combined score to accept a pair (default 0.50)
    min_rate     : minimum match_rate for metrics to be valid (default 0.20)

    Returns
    -------
    MatchResult
    """
    if not units_a or not units_b:
        return MatchResult(
            pairs=[], unmatched_a=list(units_a), unmatched_b=list(units_b),
            match_rate=0.0, metrics_valid=False
        )

    cost = _build_cost_matrix(units_a, units_b, alpha_text, alpha_space, sigma)
    row_idx, col_idx = _linear_sum_assignment(cost)

    pairs: List[MatchedPair] = []
    matched_a: set = set()
    matched_b: set = set()

    for i, j in zip(row_idx, col_idx):
        score = 1.0 - cost[i, j]
        if score >= min_score:
            ts = text_similarity(units_a[i]["text"], units_b[j]["text"])
            ss = spatial_similarity(units_a[i], units_b[j], sigma)
            pairs.append(MatchedPair(
                unit_a=units_a[i], unit_b=units_b[j],
                score=round(score, 4),
                text_sim=round(ts, 4),
                spatial_sim=round(ss, 4),
            ))
            matched_a.add(i)
            matched_b.add(j)

    unmatched_a = [units_a[i] for i in range(len(units_a)) if i not in matched_a]
    unmatched_b = [units_b[j] for j in range(len(units_b)) if j not in matched_b]

    match_rate = len(pairs) / max(len(units_a), len(units_b))

    return MatchResult(
        pairs=pairs,
        unmatched_a=unmatched_a,
        unmatched_b=unmatched_b,
        match_rate=round(match_rate, 4),
        metrics_valid=(match_rate >= min_rate),
    )
