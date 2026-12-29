"""
config.py
=========
Global configuration loader for the recon library.

The recon package is self-contained: recon_config.yaml ships inside the
recon/ directory and is always available as the library default.

Config file search order (first found wins):
  1. Path in environment variable RECON_CONFIG  — explicit override
  2. ./recon_config.yaml in the current working directory — project override
  3. <recon_package_dir>/recon_config.yaml — library default (always present)

The result: the library works out of the box with no external files.
Projects that want to tune parameters place a recon_config.yaml in their
working directory. Advanced users point RECON_CONFIG at any path.

Usage
-----
    from ocr_render_verify.config import CFG

    CFG.gpa.min_viable_score          # float
    CFG.reconstruction.render_size_pt  # int
    CFG.tight_bbox.bg_phase2_threshold # int

Reloading at runtime
--------------------
    CFG._reload()                      # re-read same file
    CFG._reload('/path/to/other.yaml') # switch file
"""

from __future__ import annotations
import copy
import os
import warnings
from typing import Any


# ---------------------------------------------------------------------------
# Hardcoded defaults
# These mirror the original code values exactly.
# They are used when no YAML file can be located.
# ---------------------------------------------------------------------------
_DEFAULTS: dict = {
    'tight_bbox': {
        'pad_px':                  2,
        'bg_inconclusive_ratio':   1.05,
        'bg_phase2_threshold':     128,
        'overlap_max_iterations':  10,
    },
    'orientation': {
        'steps':                  4,
        'gap_detector_threshold': 0.01,
        'min_band_px':            2,
        'phase2_iou_margin':      0.02,
        'min_classify_chars':     3,
    },
    'line_grouping': {
        'threshold_scale':  0.5,
        'max_height_ratio': 2.0,
    },
    'reconstruction': {
        'render_size_pt':              69,
        'render_threshold':            128,
        'source_binarise_threshold':   180,
        'baseline_density_threshold':  0.3,
        'render_baseline_density':     0.3,
    },
    'nelder_mead': {
        'xatol':   0.3,
        'fatol':   0.5,
        'maxiter': 10000,
    },
    'gpa': {
        'gap_threshold_frac':   0.10,
        'min_gap_runs':         3,
        'min_gap_cols':         2,
        'min_viable_score':     0.60,
        'min_ink_frac':         0.30,
        'min_char_width_ratio': 0.5,
        'max_char_width_ratio': 1.5,
        'threshold_steps':      8,
        'threshold_range':      [0.05, 0.40],
    },
    'hybrid': {
        'use_hybrid':                    True,
        'misalignment_penalty_threshold': None,
        'triple_reject_threshold':        0.5,
    },
    'matching': {
        'min_match_score': 0.50,
        'min_match_rate':  0.20,
        'alpha_text':      0.80,
        'alpha_space':     0.20,
        'spatial_sigma':   0.10,
    },
    'metrics': {
        'source_mask_threshold': 180,
    },
    'visualise': {
        'label_height_px':          28,
        'panel_gap_px':             6,
        'overlay_alpha':            0.45,
        'default_iou_threshold':    0.50,
        'default_surplus_threshold': 0.25,
        'default_deficit_threshold': 0.25,
    },
}


# ---------------------------------------------------------------------------
# Namespace helper
# ---------------------------------------------------------------------------

class _Namespace:
    """Simple nested namespace providing dot-access to config sections."""

    def __init__(self, d: dict):
        for k, v in d.items():
            setattr(self, k, _Namespace(v) if isinstance(v, dict) else v)

    def __repr__(self) -> str:
        return f"Namespace({vars(self)})"


# ---------------------------------------------------------------------------
# File search
# ---------------------------------------------------------------------------

def _find_config_file() -> str | None:
    """
    Return path of first recon_config.yaml found, or None.

    Search order:
      1. RECON_CONFIG environment variable (explicit override)
      2. Current working directory (project-level override)
      3. recon package directory (library default — always present)
    """
    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = []

    env = os.environ.get('RECON_CONFIG')
    if env:
        candidates.append(env)

    candidates.append(os.path.join(os.getcwd(), 'recon_config.yaml'))
    candidates.append(os.path.join(pkg_dir, 'recon_config.yaml'))

    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------

def _load_data(path: str | None) -> dict:
    """
    Load YAML from path (or _find_config_file() if path is None).
    Deep-merges with _DEFAULTS so missing keys always have a fallback.
    Returns a plain dict.
    """
    data = copy.deepcopy(_DEFAULTS)

    resolved = path or _find_config_file()

    if resolved is None:
        warnings.warn(
            "ocr_render_verify: recon_config.yaml not found. "
            "Using built-in defaults. Place recon_config.yaml in the "
            "working directory to customise.",
            UserWarning, stacklevel=4,
        )
        return data

    try:
        import yaml                         # PyYAML
        with open(resolved, 'r', encoding='utf-8') as fh:
            file_data = yaml.safe_load(fh) or {}

        # Merge: YAML values override defaults key by key within each section
        for section, values in file_data.items():
            if isinstance(values, dict) and section in data:
                data[section].update(values)
            elif values is not None:
                data[section] = values

        return data

    except ImportError:
        warnings.warn(
            "ocr_render_verify: PyYAML not installed (pip install pyyaml). "
            "Using built-in defaults.",
            UserWarning, stacklevel=4,
        )
        return data

    except Exception as exc:
        warnings.warn(
            f"ocr_render_verify: Failed to load {resolved} ({exc}). "
            "Using built-in defaults.",
            UserWarning, stacklevel=4,
        )
        return data


# ---------------------------------------------------------------------------
# Config singleton
# ---------------------------------------------------------------------------

class _Config:
    """
    Global configuration object.  Imported by all recon modules as CFG.

    Attribute access
    ----------------
        CFG.gpa.min_viable_score
        CFG.reconstruction.render_size_pt
        CFG.tight_bbox.bg_phase2_threshold

    Runtime reload
    --------------
        CFG._reload()                      # re-read the same file
        CFG._reload('/path/to/other.yaml') # switch to a different file
    """

    def __init__(self):
        self._path: str | None = None
        self._reload()

    def _reload(self, path: str | None = None) -> None:
        if path is not None:
            self._path = path
        data = _load_data(self._path)
        # Record where the file was actually found
        if self._path is None:
            self._path = _find_config_file()
        for section, values in data.items():
            setattr(self,
                    section,
                    _Namespace(values) if isinstance(values, dict) else values)

    def __repr__(self) -> str:
        sections = [k for k in vars(self) if not k.startswith('_')]
        return f"Config(sections={sections})"


# Module-level singleton — the only object other modules should import
CFG = _Config()
