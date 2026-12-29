"""
gcc_config.py
=============
Configuration loader for the GCC (Glyph Confusability Check) module.

Mirrors the pattern of config.py but loads gcc_config.yaml.

Config file search order (first found wins):
  1. Path in environment variable RECON_GCC_CONFIG  — explicit override
  2. ./gcc_config.yaml in the current working directory — project override
  3. <recon_package_dir>/gcc_config.yaml — library default (always present)

Usage
-----
    from ocr_render_verify.config import GCC_CFG

    GCC_CFG.gcc.ambiguity_threshold    # float
    GCC_CFG.gcc.panel_high_threshold   # float
    GCC_CFG.gcc.fonts                  # List[str]
    GCC_CFG.gcc.confusable_groups      # List[dict]
    GCC_CFG.gcc.multi_char_groups      # List[dict]

Reloading
---------
    GCC_CFG._reload()
    GCC_CFG._reload('/path/to/other.yaml')
"""

from __future__ import annotations
import copy
import os
import warnings
from typing import Any


# ---------------------------------------------------------------------------
# Hardcoded defaults — mirror gcc_config.yaml exactly
# ---------------------------------------------------------------------------

_DEFAULTS: dict = {
    'gcc': {
        'fonts': [
            'DejaVuSans.ttf',
            'DejaVuSans-Bold.ttf',
            'DejaVuSans-Oblique.ttf',
            'DejaVuSans-BoldOblique.ttf',
            'LiberationSans-Regular.ttf',
            'LiberationSans-Bold.ttf',
            'LiberationSans-Italic.ttf',
            'LiberationSans-BoldItalic.ttf',
            'LiberationSerif-Regular.ttf',
            'LiberationSerif-Bold.ttf',
            'LiberationSerif-Italic.ttf',
            'LiberationSerif-BoldItalic.ttf',
            'DejaVuSerif.ttf',
            'DejaVuSerif-Bold.ttf',
            'DejaVuSerif-Italic.ttf',
            'DejaVuSerif-BoldItalic.ttf',
            'FreeSerif.ttf',
            'FreeSerifBold.ttf',
            'FreeSerifItalic.ttf',
            'FreeSerifBoldItalic.ttf',
        ],
        'ambiguity_threshold':   0.50,
        'panel_high_threshold':  0.85,
        'min_char_width_px':     4,
        'min_char_height_px':    8,
        'confusable_groups': [
            {'name': 'vertical_stroke',    'chars': ['1', 'l', 'I', 'i', '|', '!']},
            {'name': 'open_arc_gc',        'chars': ['G', 'C']},
            {'name': 'circular',           'chars': ['O', '0', 'Q']},
            {'name': 'double_bump',        'chars': ['B', '8']},
            {'name': 'circle_ascender',    'chars': ['b', '6']},
            {'name': 'rotation_69',        'chars': ['6', '9']},
            {'name': 's_curve',            'chars': ['S', '5']},
            {'name': 'period_comma',       'chars': ['.', ',']},
            {'name': 'period_middledot',   'chars': ['.', '\u00b7']},
            {'name': 'quote_family',       'chars': ["'", '`', '\u2018', '\u2019']},
            {'name': 'colon_semicolon',    'chars': [':', ';']},
            {'name': 'degree_symbol',      'chars': ['\u00b0', 'o', '0']},
            {'name': 'dash_family',        'chars': ['-', '\u2013', '\u2014', '_']},
            {'name': 'bracket_open',       'chars': ['(', '[', '{']},
            {'name': 'bracket_close',      'chars': [')', ']', '}']},
            {'name': 'angle_bracket_open', 'chars': ['<', '(', '\u00ab']},
            {'name': 'angle_bracket_close','chars': ['>', ')', '\u00bb']},
            {'name': 'slash_backslash',    'chars': ['/', '\\', '|']},
            {'name': 'v_u_shape',          'chars': ['V', 'v', 'U', 'u']},
            {'name': 'z_two',              'chars': ['Z', '2']},
            {'name': 'd_q_mirror',         'chars': ['d', 'q']},
            {'name': 'p_q_mirror',         'chars': ['p', 'q']},
            {'name': 'n_m_compress',       'chars': ['N', 'M']},
            {'name': 'f_p_e_bars',         'chars': ['F', 'P', 'E']},
            {'name': 'currency_s',         'chars': ['$', 'S']},
            {'name': 'at_a',              'chars': ['@', 'a']},
            {'name': 'tilde_hyphen',       'chars': ['~', '-']},
            {'name': 'caret_apostrophe',   'chars': ['^', "'"]},
            {'name': 'hash_h',             'chars': ['#', 'H']},
            {'name': 'percent_slash',      'chars': ['%', '/']},
            {'name': 'trademark_r',        'chars': ['\u00ae', 'R']},
            {'name': 'copyright_c',        'chars': ['\u00a9', 'C']},
            {'name': 'euro_e',             'chars': ['\u20ac', 'E']},
            {'name': 'l_t_plus',           'chars': ['l', 't', '+']},
            {'name': 'seven_one',          'chars': ['7', '1']},
            {'name': 'two_z',              'chars': ['2', 'z']},
        ],
        'multi_char_groups': [
            {'name': 'rn_m',                'pairs': [['rn', 'm']]},
            {'name': 'li_h',                'pairs': [['li', 'h']]},
            {'name': 'cl_d',                'pairs': [['cl', 'd']]},
            {'name': 'ri_n',                'pairs': [['ri', 'n']]},
            {'name': 'nn_m',                'pairs': [['nn', 'm']]},
            {'name': 'vv_w',                'pairs': [['VV', 'W'], ['vv', 'w']]},
            {'name': 'trademark_sequence',  'pairs': [['TM', '\u2122']]},
            {'name': 'copyright_sequence',  'pairs': [['(c)', '\u00a9'], ['(C)', '\u00a9']]},
            {'name': 'registered_sequence', 'pairs': [['(r)', '\u00ae'], ['(R)', '\u00ae']]},
            {'name': 'll_u',                'pairs': [['ll', 'u']]},
            {'name': 'fi_ligature',         'pairs': [['\ufb01', 'fi']]},
            {'name': 'fl_ligature',         'pairs': [['\ufb02', 'fl']]},
        ],
    },
}


# ---------------------------------------------------------------------------
# Namespace helper (same as config.py, but handles lists-of-dicts correctly)
# ---------------------------------------------------------------------------

class _Namespace:
    def __init__(self, d: dict):
        for k, v in d.items():
            # lists of dicts stay as lists (confusable_groups, multi_char_groups, fonts)
            if isinstance(v, dict):
                setattr(self, k, _Namespace(v))
            else:
                setattr(self, k, v)

    def __repr__(self):
        return f"Namespace({vars(self)})"


# ---------------------------------------------------------------------------
# File search
# ---------------------------------------------------------------------------

def _find_gcc_config() -> str | None:
    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = []

    env = os.environ.get('RECON_GCC_CONFIG')
    if env:
        candidates.append(env)

    candidates.append(os.path.join(os.getcwd(), 'gcc_config.yaml'))
    candidates.append(os.path.join(pkg_dir, 'gcc_config.yaml'))

    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------

def _load_gcc_data(path: str | None) -> dict:
    data = copy.deepcopy(_DEFAULTS)
    resolved = path or _find_gcc_config()

    if resolved is None:
        warnings.warn(
            "ocr_render_verify GCC: gcc_config.yaml not found. Using built-in defaults.",
            UserWarning, stacklevel=4,
        )
        return data

    try:
        import yaml
        with open(resolved, 'r', encoding='utf-8') as fh:
            file_data = yaml.safe_load(fh) or {}

        for section, values in file_data.items():
            if isinstance(values, dict) and section in data:
                data[section].update(values)
            elif values is not None:
                data[section] = values

        return data

    except ImportError:
        warnings.warn(
            "ocr_render_verify GCC: PyYAML not installed. Using built-in defaults.",
            UserWarning, stacklevel=4,
        )
        return data
    except Exception as exc:
        warnings.warn(
            f"ocr_render_verify GCC: Failed to load {resolved} ({exc}). Using defaults.",
            UserWarning, stacklevel=4,
        )
        return data


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

class _GccConfig:
    def __init__(self):
        self._path: str | None = None
        self._reload()

    def _reload(self, path: str | None = None) -> None:
        if path is not None:
            self._path = path
        data = _load_gcc_data(self._path)
        if self._path is None:
            self._path = _find_gcc_config()
        for section, values in data.items():
            setattr(self, section,
                    _Namespace(values) if isinstance(values, dict) else values)

    def __repr__(self):
        return f"GccConfig(path={self._path})"


GCC_CFG = _GccConfig()
