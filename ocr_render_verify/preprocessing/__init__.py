"""ocr_render_verify.preprocessing — OCR output preparation."""
from ocr_render_verify.preprocessing.tight_bbox import add_tight_bboxes, resolve_bbox_overlaps, detect_overlaps
from ocr_render_verify.preprocessing.line_grouping import group_lines
from ocr_render_verify.preprocessing.orientation import add_orientations, split_by_orientation

__all__ = [
    'add_tight_bboxes', 'resolve_bbox_overlaps', 'detect_overlaps',
    'group_lines',
    'add_orientations', 'split_by_orientation',
]
