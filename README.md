# ocr-render-verify

[![tests](https://github.com/drkianmaleki/ocr-render-verify/actions/workflows/tests.yml/badge.svg)](https://github.com/drkianmaleki/ocr-render-verify/actions/workflows/tests.yml)
[![status: halted](https://img.shields.io/badge/status-halted%20July%202026-lightgrey.svg)](https://github.com/drkianmaleki/ocr-render-verify/blob/main/reasons_of_halt/project_halt.md)
[![python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://github.com/drkianmaleki/ocr-render-verify/blob/main/pyproject.toml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-green.svg)](https://github.com/drkianmaleki/ocr-render-verify/blob/main/LICENSE)

## Status

**Halted in July 2026. This is a research prototype. It is not maintained and it is not fit
for production use.**

Two things to know before reading further:

- **The central finding rests on one word on one page.** That page is a private vendor
  certificate and is not in this repository. On the synthetic page that *is* here, the
  finding does not repeat (see [What the public page shows](#what-the-public-page-shows)).
- **The pass threshold was never calibrated.** The library was designed to issue a verdict
  for each word, PASS or AMBIGUOUS. The threshold that would decide PASS was never set, so
  the code never issues a PASS. What it reports are measurements.

Why it stopped is written up in [`reasons_of_halt/project_halt.md`](reasons_of_halt/project_halt.md).

## What it is

A Python library that checks OCR output against the page image.

An OCR engine reports words and the boxes it found them in. For each word, the library
renders the claimed text into the box with known fonts and compares that rendering with the
pixels of the page. It reports how well they overlap (intersection over union, plus the ink
the rendering adds and the ink it misses).

A second step, the character check, looks at one letter at a time. For a letter that has a
look-alike, it renders both the letter and the look-alike in each of 20 fonts and counts
which one fits the page better. In the shipped configuration only one pair is switched on:
`G` and `C`.

The name states the method: take the **OCR** output, **render** it, **verify** it against
the page.

The library does not run OCR itself. Three small adapters (Tesseract, PyMuPDF, EasyOCR)
turn an engine's output into the input format.

## What it showed

These numbers were measured in June and July 2026 **on a private page that is not included
here**. They cannot be reproduced from this repository.

- On a vendor certificate, Tesseract read the printed word `LLC` as `LLG`.
- Rendered back onto the page, the misread `LLG` scored a word-level IoU of **0.677**; the
  true `LLC` scored **0.621**. The word-level score preferred the wrong reading.
- The character check compared `G` with `C` for the third letter. **18 of the 20 fonts**
  fitted the page better with `C`, the correct letter.

The project also left a written record: 51 design decisions
([`docs/decisions.md`](docs/decisions.md)) and 26 documented limitations
([`docs/limitations.md`](docs/limitations.md), two of them marked resolved).

## What it did not show

- **Not that the method works in general.** One word, one page, one font. There is no
  corpus, and no precision or recall figure.
- **Not a calibrated verdict.** The pass threshold was never set. The vote threshold of the
  character check (half the fonts) was chosen, not measured.
- **Not robustness.** The first run on a new document style found the tight-box step
  snapping to coloured highlights instead of letters. That defect is diagnosed and not
  fixed. `docs/limitations.md` lists the rest.
- **Not the same result on a second page.** See the next section.

## What the public page shows

`dev/generate_test_doc.py` writes a synthetic page: invented certificate-style text, 250
words, with small print, a dark block, rotated text and a row of look-alike words. The page
prints the word `LLG`. `dev/demo_character_check.py` checks two claims about that word, the
correct `LLG` and an injected misread `LLC`. This is the mirror image of the private case.

The page itself is at [`docs/synthetic_page/synthetic_page_150dpi.png`](docs/synthetic_page/synthetic_page_150dpi.png).

| Raster | Claim | Word IoU | Character check: fonts that prefer the other letter | Check says |
|---|---|---|---|---|
| 150 DPI | `LLG` (correct) | 0.759 | 4 of 20 | clean |
| 150 DPI | `LLC` (misread) | 0.642 | 15 of 20 | ambiguous |
| 200 DPI | `LLG` (correct) | 0.862 | 10 of 20 | ambiguous |
| 200 DPI | `LLC` (misread) | 0.755 | 10 of 20 | ambiguous |
| 300 DPI | `LLG` (correct) | 0.917 | 11 of 20 | ambiguous |
| 300 DPI | `LLC` (misread) | 0.829 | 8 of 20 | clean |
| 600 DPI | `LLG` (correct) | 0.936 | 9 of 20 | clean |
| 600 DPI | `LLC` (misread) | 0.814 | 10 of 20 | ambiguous |

Read plainly:

- **The word-level score ranks the correct reading first at every resolution.** On this
  page it is not fooled the way it was on the private page.
- **The character check changes its answer with the resolution.** At 150 DPI it is right
  both ways. At 300 DPI it is wrong both ways: it flags the correct reading and clears the
  misread.

A wider run at 300 DPI (`--sweep`) takes the 30 horizontal words that contain a `C` or a
`G` and swaps one such letter in each:

- The check reached a vote on 28 of the 30.
- It flagged 26 of the 28 swapped words. The two it missed are `LLG` and `GLYCOL`, the two
  words that start or end with a capital `G` at 12 pt.
- It flagged 2 of the 28 correct words, the same two.
- The correct reading had the higher word IoU in 29 of the 30 pairs. The exception is a
  word in the dark block, where both scores are near zero.

A certifier does not get to compare two readings. It sees one claim and a threshold, and
the threshold here was never calibrated.

The word inspector's report for `LLG` at 300 DPI, the case where the check flags a correct
reading (`python dev/word_inspector.py --doc test_doc --word-text LLG --gcc`):

<img src="docs/synthetic_page/inspect_LLG_300dpi.png" alt="Word inspector report for the word LLG at 300 DPI" width="760">

Measured in December 2026 on Linux with Python 3.10.12, Pillow 12.3.0 (FreeType 2.14.3),
NumPy 2.2.6 and PyMuPDF 1.28.2. Python 3.13.18 with Pillow 13.0.0, NumPy 2.6.0 and PyMuPDF
2.3 gave the same table. Other versions may move a vote by a font or two.

## How to run it

```bash
git clone https://github.com/drkianmaleki/ocr-render-verify
cd ocr-render-verify
python -m pip install -e ".[dev]"          # Python 3.10 or later (tested on 3.10 and 3.13)

python -m pytest                           # 290 tests, a few minutes
python dev/demo_character_check.py --sweep # the table above, about two minutes
```

Tesseract is optional. Without it, seven tests skip and say so. To install it:
`sudo apt install tesseract-ocr` on Debian or Ubuntu, `brew install tesseract` on macOS.

Using the library directly:

```python
from ocr_render_verify import reconstruct

# One claim: the text, and its box as fractions of the page width and height.
units = [{"text": "LLG", "bbox_norm": [0.0672, 0.3621, 0.1053, 0.3764]}]
result = reconstruct(units, "page.png", run_gcc=True, verbose=False)

word = result.words[0]
print(word.text, word.method_name, round(word.iou_tight.iou, 3))
for flag in result.gcc_results[0].flags:
    print(flag.original, "->", flag.substitute, flag.sub_wins, "of", flag.total_fonts, flag.verdict)
```

Other scripts in `dev/`, all of which run on the synthetic page:

| Script | What it does |
|---|---|
| `generate_test_doc.py` | Writes the synthetic page (PDF) and its ground truth (JSON). |
| `stage3_extract.py` | Rasterises the page at six resolutions and extracts words with PyMuPDF and Tesseract. |
| `stage3_crops.py` | Zoomed comparison panels and agreement per category and resolution. |
| `tbox_overlay.py` | Draws every engine box against the library's tight box on the full page. |
| `word_inspector.py` | A seven-panel report for one word, for example `--word-text LLG --gcc`. |
| `sort_words.py` | Ranks all words on the page from worst to best overlap. |

The scripts write to `dev/source/` and `dev/results/`, which git ignores. The tests write
to a temporary folder instead.

## What is in the repository, and what is not

```
ocr_render_verify/   the library
tests/               203 unit tests and 87 integration tests
dev/                 development scripts and the demo
docs/                project description, architecture, decisions, limitations, status
reasons_of_halt/     why the project stopped, with eleven evidence images
```

Left out on purpose:

- The two vendor certificates used as test pages, and every result file made from them.
  They belong to other people.
- The research notes and an early paper draft.
- The working source folder, including a larger synthetic master document.

The documents in `docs/` were written for the private working tree. Where they mention
`research/`, `dev/source/`, `source-2.png` or `sample-4.png`, they describe files that are
not here.

One more difference from the archived project: the synthetic page generator had carried
text copied from one of the vendor pages. That text was replaced with invented wording of
the same length, so the public page is close to, but not identical with, the page the
documents call "the synthetic document". The `CHANGELOG.md` entry for 0.16.20 lists every
change made for the public release.

## How it was built

The code and the documentation were written with AI coding assistants, under the direction
of the author, Kian Maleki, who set the goals, made the design decisions recorded in
`docs/decisions.md` and reviewed the results. The public release (the rename, the removal of
third-party material, the move of the tests to the synthetic page, this README) was
prepared the same way.

## Licence

The code and documentation are under the MIT licence, see [`LICENSE`](LICENSE).

The 20 bundled font files belong to other projects and keep their own licences: DejaVu
(Bitstream Vera licence), Liberation 1.07.4 (GPL v2 with exceptions) and GNU FreeFont
(GPL v3 or later with the font exception). See [`NOTICE.md`](NOTICE.md) and
[`ocr_render_verify/fonts/licenses/`](ocr_render_verify/fonts/licenses/).
