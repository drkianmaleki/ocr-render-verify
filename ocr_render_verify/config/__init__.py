"""
ocr_render_verify.config
============
Configuration singletons for the ocr-render-verify library.

Exports
-------
CFG      : reconstruction pipeline configuration
GCC_CFG  : GCC (Glyph Confusability Check) configuration

Usage
-----
    from ocr_render_verify.config import CFG, GCC_CFG

    CFG.gpa.min_viable_score
    CFG.reconstruction.render_size_pt
    GCC_CFG.gcc.ambiguity_threshold
"""

from ocr_render_verify.config.recon import CFG
from ocr_render_verify.config.gcc import GCC_CFG

__all__ = ['CFG', 'GCC_CFG']
