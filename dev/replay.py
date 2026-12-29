"""
dev/replay.py
=============
Replay the source-2.png reconstruction using saved Tesseract TextUnits.
Tesseract is NOT required — the TextUnits were saved from a previous run.

LOCAL-ONLY: source-2.png is a third-party page and is not distributed with this
repository, nor is its saved extraction. Without those two files the script stops with a
message. The public equivalents are dev/demo_character_check.py and the test suite, which
run on the synthetic page.

Produces:
    dev/results/replay_output.json       — full reconstruction result
    dev/results/replay_source.png        — source document panel
    dev/results/replay_method_map.png    — method colour map (GPA/GPA_BL/NMw/NM)
    dev/results/replay_boxes.png         — tbox overlay on source

Usage (from ocr-render-verify/ directory):
    python dev/replay.py
    python dev/replay.py --no-panels     # skip image generation, print metrics only
    python dev/replay.py --gcc           # also run GCC (adds ~5 minutes)

Baseline (post Stage 0 + 0b):
    Page IoU : 0.651402
    Words    : 220
    Methods  : GPA=138, GPA_BL=3, NM=37, NMw=42
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup — works whether run from ocr-render-verify/ or dev/
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent

# Add ocr-render-verify to path so `import ocr_render_verify` works without pip install -e .
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

_SOURCE_PNG  = _ROOT / 'dev' / 'source' / 'source-2.png'
_REF_JSON    = _ROOT / 'dev' / 'results' / 'source-2_tesseract_word.json'
_RESULTS_DIR = _ROOT / 'dev' / 'results'


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def _check_inputs():
    missing = []
    if not _SOURCE_PNG.exists():
        missing.append(str(_SOURCE_PNG))
    if not _REF_JSON.exists():
        missing.append(str(_REF_JSON))
    if missing:
        print("ERROR: Required files not found:")
        for m in missing:
            print(f"  {m}")
        print("\nPlace source-2.png in dev/source/ and "
              "source-2_tesseract_word.json in dev/results/")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description='Replay source-2.png reconstruction using saved TextUnits.'
    )
    parser.add_argument('--no-panels', action='store_true',
                        help='Skip image panel generation (metrics only)')
    parser.add_argument('--gcc', action='store_true',
                        help='Also run GCC (adds ~5 minutes)')
    args = parser.parse_args()

    _check_inputs()
    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # ── Load TextUnits ────────────────────────────────────────────────────
    print(f"Loading TextUnits from {_REF_JSON.name}...")
    # encoding is explicit and mandatory: without it, Python on Windows reads
    # this UTF-8 file through the locale codepage (cp1252) and every non-ASCII
    # word arrives mojibake — a 5-character word ending in '™' comes to end in 'â„¢', 7 characters.
    # ocr-render-verify then faithfully reconstructs the wrong string. This produced a fake
    # 'Windows platform baseline' of 0.6483 for months. See limitation L-025.
    with open(_REF_JSON, encoding='utf-8') as f:
        ref = json.load(f)
    units = [
        {'text': w['text'], 'bbox_norm': w['bbox_norm']}
        for w in ref['words']
    ]
    print(f"  {len(units)} words loaded")

    # ── Load source image ─────────────────────────────────────────────────
    from PIL import Image
    source_img = Image.open(_SOURCE_PNG)
    print(f"  Source image: {source_img.size[0]}×{source_img.size[1]} px")

    # ── Run reconstruction ────────────────────────────────────────────────
    from ocr_render_verify import reconstruct

    print("\nRunning reconstruction...")
    print("  Methods: GPA + GPA_BL + NMw  |  Line: NM")
    if args.gcc:
        print("  GCC: ON (this takes several minutes)")

    t0 = time.perf_counter()
    result = reconstruct(
        units, source_img,
        line_method='NM',
        word_methods=['GPA', 'GPA_BL', 'NMw'],
        run_gcc=args.gcc,
        verbose=True,
    )
    elapsed = time.perf_counter() - t0

    # ── Print metrics ─────────────────────────────────────────────────────
    methods = {}
    for w in result.words:
        methods[w.method_name] = methods.get(w.method_name, 0) + 1

    print(f"\n{'─'*50}")
    print(f"  Time         : {elapsed:.1f}s")
    print(f"  Page IoU     : {result.page_iou.iou:.6f}  "
          f"(baseline 0.651402)")
    print(f"  Surplus      : {result.page_iou.surplus:.4f}")
    print(f"  Deficit      : {result.page_iou.deficit:.4f}")
    print(f"  Words        : {len(result.words)}  (baseline 220)")
    print(f"  Methods      : {dict(sorted(methods.items()))}")
    print(f"  (baseline    : GPA=138, GPA_BL=3, NM=37, NMw=42)")

    if args.gcc:
        n_amb = sum(1 for g in result.gcc_results if g.is_ambiguous)
        print(f"  GCC flags    : {n_amb} ambiguous words")

    # ── Baseline checks ───────────────────────────────────────────────────
    baseline_ok = True
    if abs(result.page_iou.iou - 0.651402) > 1e-4:
        print(f"\n  WARNING: page IoU deviation from baseline "
              f"({result.page_iou.iou:.6f} vs 0.651402)")
        baseline_ok = False
    if len(result.words) != 220:
        print(f"\n  WARNING: word count {len(result.words)} != baseline 220")
        baseline_ok = False
    if dict(sorted(methods.items())) != {'GPA': 138, 'GPA_BL': 3, 'NM': 37, 'NMw': 42}:
        print(f"\n  WARNING: method distribution differs from baseline")
        baseline_ok = False

    if baseline_ok:
        print(f"\n  ✓ All metrics match baseline")
    print(f"{'─'*50}")

    # ── Export JSON ───────────────────────────────────────────────────────
    json_path = _RESULTS_DIR / 'replay_output.json'
    from ocr_render_verify.output.export import to_json
    to_json(result, path=str(json_path))
    print(f"\nJSON saved  → {json_path.name}")

    # ── Generate panels ───────────────────────────────────────────────────
    if not args.no_panels:
        print("Generating image panels...")

        # Panel 1: source document
        p1 = _RESULTS_DIR / 'replay_source.png'
        result.image_output(['source'], path=str(p1))
        print(f"  Source panel  → {p1.name}")

        # Panel 2: method map (the main Stage 1 dev visual)
        # Blue = NM line, Green = GPA, Purple = GPA_BL, teal = NMw
        p2 = _RESULTS_DIR / 'replay_method_map.png'
        result.image_output(['diff_word_iou_method'], path=str(p2))
        print(f"  Method map    → {p2.name}")

        # Panel 3: tbox overlay — confirms tbox rename is working visually
        p3 = _RESULTS_DIR / 'replay_boxes.png'
        result.image_output(['boxes_tight'], path=str(p3))
        print(f"  tbox overlay  → {p3.name}")

        if args.gcc:
            p4 = _RESULTS_DIR / 'replay_gcc.png'
            result.image_output(['diff_gcc'], path=str(p4))
            print(f"  GCC panel     → {p4.name}")

        print(f"\nOpen the method map in dev/results/replay_method_map.png")
        print("Visual check: every word should have a coloured box.")
        print("  Blue   = NM line method won")
        print("  Green  = GPA won")
        print("  Purple = GPA_BL won")
        print("  Teal   = NMw won")
        print("No blank regions, no crashes = Stage 1 dev visual PASS.")


if __name__ == '__main__':
    main()
