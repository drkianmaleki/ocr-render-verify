"""
dev/demo_character_check.py
===========================
Public demo: what the word-level score and the character check (GCC) give on the
synthetic page written by dev/generate_test_doc.py.

The page prints the word 'LLG'. The demo certifies two claims about that word:

    'LLG'   the correct reading
    'LLC'   an injected misread (C for G)

and prints, for each raster resolution, the word-level IoU of the best reconstruction
and the per-font vote of the character check.

This is the mirror image of the case the project started from. On a private vendor page
(not in this repository) the page printed 'LLC' and an OCR engine read 'LLG'; there the
misread scored a higher word IoU (0.677) than the true reading (0.621), and 18 of the 20
bundled fonts preferred 'C' at the character level. This script shows what the same two
measurements give on a page anyone can regenerate.

Usage (from the repository root):
    python dev/demo_character_check.py                 # the LLG/LLC case at 150/200/300/600 DPI
    python dev/demo_character_check.py --sweep         # also: every word with a C or a G, at 300 DPI
    python dev/demo_character_check.py --json out.json # save the numbers

Requires: reportlab (to write the page) and pymupdf (to rasterise it).
"""

import argparse
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# ORV_DEV_SOURCE redirects the working folder (the test suite points it at a temporary directory).
_SRC = os.environ.get('ORV_DEV_SOURCE') or os.path.join(_HERE, 'source')
PDF_PATH = os.path.join(_SRC, 'test_doc_v1.pdf')
GT_PATH = os.path.join(_SRC, 'test_doc_v1_ground_truth.json')

DEFAULT_DPIS = [150, 200, 300, 600]
WORD_METHODS = ['GPA', 'GPA_BL', 'NMw']
SWAP = {'C': 'G', 'G': 'C'}


def ensure_page():
    """Write the synthetic page if it is not there yet; return its ground-truth words."""
    if not (os.path.exists(PDF_PATH) and os.path.exists(GT_PATH)):
        subprocess.run([sys.executable, os.path.join(_HERE, 'generate_test_doc.py')],
                       check=True, stdout=subprocess.DEVNULL)
    with open(GT_PATH, encoding='utf-8') as f:
        return json.load(f)['words']


def rasterise(dpi):
    """Render page 1 of the synthetic PDF at `dpi` and return a PIL RGB image."""
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    from PIL import Image
    doc = fitz.open(PDF_PATH)
    try:
        pix = doc[0].get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), colorspace=fitz.csRGB)
        return Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    finally:
        doc.close()


def certify(img, text, bbox_norm):
    """
    Run the library on one claim. Returns a dict with the word-level triple, the winning
    method and the character-check votes, or None when the unit abstained at the loader.
    """
    from ocr_render_verify import reconstruct
    r = reconstruct([{'text': text, 'bbox_norm': bbox_norm}], img, line_method='NM',
                    word_methods=WORD_METHODS, run_gcc=True, verbose=False)
    if not r.words:
        return None
    w = r.words[0]
    g = r.gcc_results[0] if r.gcc_results else None
    flags = []
    if g is not None:
        for f in g.flags:
            flags.append({'char_idx': f.char_idx, 'claimed': f.original, 'substitute': f.substitute,
                          'substitute_wins': f.sub_wins, 'claimed_wins': f.orig_wins, 'tied': f.tied,
                          'fonts': f.total_fonts, 'verdict': f.verdict})
    return {'claim': text, 'method': w.method_name,
            'iou': round(w.iou_tight.iou, 4), 'surplus': round(w.iou_tight.surplus, 4),
            'deficit': round(w.iou_tight.deficit, 4),
            'gcc_ran': bool(g is not None and g.ran),
            'gcc_ambiguous': bool(g is not None and g.is_ambiguous), 'flags': flags}


def swap_first_cg(text):
    """Return `text` with its first C or G replaced by the other letter, or None."""
    for i, ch in enumerate(text):
        if ch in SWAP:
            return text[:i] + SWAP[ch] + text[i + 1:]
    return None


def _vote(res):
    if res is None:
        return 'abstained at the loader'
    if not res['flags']:
        return 'character check did not run' if not res['gcc_ran'] else 'no confusable pair evaluated'
    f = res['flags'][0]
    return "%2d of %d fonts prefer '%s' over the claimed '%s'  ->  %s" % (
        f['substitute_wins'], f['fonts'], f['substitute'], f['claimed'], f['verdict'])


def llg_case(words, dpis):
    target = next(w for w in words if w['text'] == 'LLG')
    rows = []
    print("The page prints 'LLG' (%s, %s pt)." % (target['font'], target['size_pt']))
    print()
    print("  DPI  claim                     word IoU  method  character check")
    print("  " + "-" * 100)
    for dpi in dpis:
        img = rasterise(dpi)
        for claim, label in (('LLG', 'correct'), ('LLC', 'injected misread')):
            res = certify(img, claim, target['bbox_norm'])
            rows.append({'dpi': dpi, 'kind': label, **(res or {'claim': claim})})
            print("  %3d  %-4s %-20s %8s  %-6s  %s" % (
                dpi, claim, '(' + label + ')', '%.3f' % res['iou'] if res else '-',
                res['method'] if res else '-', _vote(res)))
        print()
    return rows


def sweep(words, dpi):
    """Every horizontal word containing a C or a G: the correct claim and one C/G swap."""
    img = rasterise(dpi)
    cand = [w for w in words if swap_first_cg(w['text']) and w['orientation_deg'] == 0]
    out = []
    n_ok_flag = n_bad_flag = n_ran_ok = n_ran_bad = n_iou_true_higher = n_pairs = 0
    for w in cand:
        good = certify(img, w['text'], w['bbox_norm'])
        bad = certify(img, swap_first_cg(w['text']), w['bbox_norm'])
        if good is None or bad is None:
            continue
        n_pairs += 1
        n_ran_ok += good['gcc_ran'] and bool(good['flags'])
        n_ran_bad += bad['gcc_ran'] and bool(bad['flags'])
        n_ok_flag += good['gcc_ambiguous']
        n_bad_flag += bad['gcc_ambiguous']
        n_iou_true_higher += good['iou'] > bad['iou']
        out.append({'word_id': w['word_id'], 'correct': good, 'misread': bad})
    print("Sweep at %d DPI over the %d horizontal words that contain a C or a G" % (dpi, n_pairs))
    print("  correct reading : character check flagged %d (vote taken on %d)" % (n_ok_flag, n_ran_ok))
    print("  one C/G swapped : character check flagged %d (vote taken on %d)" % (n_bad_flag, n_ran_bad))
    print("  word IoU of the correct reading is the higher of the two for %d of %d words" % (
        n_iou_true_higher, n_pairs))
    return {'dpi': dpi, 'words': n_pairs,
            'correct_flagged': int(n_ok_flag), 'correct_voted': int(n_ran_ok),
            'misread_flagged': int(n_bad_flag), 'misread_voted': int(n_ran_bad),
            'word_iou_prefers_correct': int(n_iou_true_higher), 'detail': out}


def main():
    ap = argparse.ArgumentParser(description='Character-check demo on the synthetic page.')
    ap.add_argument('--dpi', type=int, nargs='+', default=DEFAULT_DPIS, help='raster resolutions to test')
    ap.add_argument('--sweep', action='store_true', help='also run every word that contains a C or a G')
    ap.add_argument('--sweep-dpi', type=int, default=300)
    ap.add_argument('--json', help='write the numbers to this file')
    args = ap.parse_args()

    words = ensure_page()
    result = {'llg_case': llg_case(words, args.dpi)}
    if args.sweep:
        result['sweep'] = sweep(words, args.sweep_dpi)
        print()
    print("For comparison, on the private page (not in this repository): the misread 'LLG' on a")
    print("printed 'LLC' scored word IoU 0.677 against 0.621 for the true reading, and 18 of 20")
    print("fonts preferred 'C'. The vote threshold (0.5) and the pass threshold were never calibrated.")
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2)
        print("Saved -> %s" % args.json)
    return result


if __name__ == '__main__':
    main()
