"""ocr_render_verify.metrics — pixel-level scoring."""
from ocr_render_verify.metrics.pixel import (
    page_iou, compute_region_metrics, compute_word_metrics,
    compute_profiles, InkProfiles, word_iou, region_iou,
)
from ocr_render_verify.metrics.matching import match, MatchResult, MatchedPair

__all__ = [
    'page_iou', 'compute_region_metrics', 'compute_word_metrics',
    'compute_profiles', 'InkProfiles', 'word_iou', 'region_iou',
    'match', 'MatchResult', 'MatchedPair',
]
