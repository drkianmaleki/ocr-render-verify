# ocr-render-verify — Project Description

**Created:** June 2026
**Last updated:** July 2026, v0.16.19 (PROJECT HALTED — see reasons_of_halt/project_halt.md)
**Scope:** What ocr-render-verify is, why it exists, what problem it solves, what its output means,
and what it does not do. Self-contained — no prior context required.

---

## What ocr-render-verify is

ocr-render-verify is a Python library that takes a document image and the text extracted from it by an
OCR (Optical Character Recognition) engine, and produces a quality certification verdict
for each word on the page.

OCR (Optical Character Recognition) is software that reads text from images. Common OCR
engines include Tesseract (open-source) and PyMuPDF (for PDF-native text extraction).
ocr-render-verify does not run OCR. It accepts OCR output from any engine and verifies it.

The verification answers one question for each word: does the text the OCR engine
extracted actually match what is printed in the source document?

---

## What problem ocr-render-verify solves

OCR engines report a confidence score for each word they extract. A confidence of 78%
means the engine estimates 78% probability that it read the word correctly. This is useful
but insufficient for quality-critical documents such as pharmaceutical certificates, because:

1. A confidence score does not tell you whether the word is correct. A word can have 78%
   confidence and be wrong. A word can have 95% confidence and be wrong.

2. Pixel-level reconstruction metrics (such as IoU — Intersection over Union — which
   measures how well a rendered version of the extracted text overlaps the source image)
   also fail to detect certain classes of error. Specifically, single-character
   substitutions between visually similar characters (G→C, 0→O, 1→l) can produce
   reconstruction scores that are equal to or higher than the correct word's score at
   the word level.

The canonical demonstration of this failure: the word "LLC" in a pharmaceutical certificate
was read by Tesseract as "LLG" with 78% confidence. When "LLG" was rendered back over the
source image and compared pixel-for-pixel with "LLC", "LLG" scored higher on IoU (0.677
vs 0.621). Every word-level pixel metric tested failed to detect the error. This is the
problem ocr-render-verify is designed to address.

---

## What ocr-render-verify's output means

ocr-render-verify produces a three-class verdict for every word:

**PASS:** The library is confident that the extracted text matches the source. The
reconstruction fits so tightly that no wrong text could have produced it. A word in PASS
is guaranteed to be correct.

**AMBIGUOUS:** The library cannot certify the word either way. The reconstruction is
plausible but not conclusive. Human review is required.

**FLAG:** The library has detected a strong signal of an OCR error or a bounding box
problem. The extracted text is likely wrong.

The hard constraint governing this output is: **Precision on the PASS class equals 1.0.**
Zero false passes, ever. A word must not receive a PASS verdict unless it is certainly
correct. A high AMBIGUOUS rate is the acceptable cost of this conservatism.

---

## What ocr-render-verify is not

ocr-render-verify is not a quality measurer. It does not produce a continuous score between 0 and 1
that indicates "how well" the OCR did. The reason this framing was rejected is that a
continuous score of 0.677 (which "LLG" achieved) conveys nothing about whether the word
is correct. The certifier framing — PASS / AMBIGUOUS, where every AMBIGUOUS verdict
carries the reason certification was withheld (two classes since July 2026, D-021;
originally three classes including FLAG, removed because the library cannot certify
*wrongness* at the standard it certifies correctness) — forces the library to make
explicit claims rather than produce numbers that can be misinterpreted.

ocr-render-verify is not an OCR engine. It does not extract text from documents. The caller is
responsible for running an OCR engine and providing its output to ocr-render-verify.

ocr-render-verify is not a document parser. It does not understand document structure, field labels,
or semantic relationships between words. It operates on words in isolation.

---

## How ocr-render-verify detects errors that pixel metrics miss

ocr-render-verify's core technique for detecting character substitution errors is the GCC (Glyph
Confusability Check). GCC operates at the character level rather than the word level.

For the "LLG" example: GCC isolates the column range of the third character in the source
image binary (the 15-pixel-wide strip where the third glyph lives), then renders both "G"
and "C" into that same column range using each of 20 bundled fonts. It counts how many
fonts produce a better fit for "C" than for "G". In the "LLG" case, 18 of 20 fonts prefer
"C". The word is flagged AMBIGUOUS.

This works because character-level isolation removes the scale interaction that makes "LLG"
score higher than "LLC" at the word level. At character level, the source binary for that
column clearly shows ink only on the left side (C's shape) and not the right side crossbar
(G's distinguishing feature).

---

## Target domain

ocr-render-verify is designed for pharmaceutical quality documents: certificates of analysis,
certificates of quality, certificates of conformance, and similar regulated documents where
OCR errors have safety implications. The content of these documents includes lot numbers,
product codes, regulatory strings, unit strings (e.g., "121°C/15min"), and pharmaceutical
jargon. The font sizes are often small (8–12pt). The character accuracy requirements are
effectively 100%.

The library is general-purpose and can be applied to other document types, but the
confusable character groups, threshold calibration, and font bundle were designed with
pharmaceutical documents as the primary use case.

---

## Target venue

The primary academic contribution is being prepared for submission to IJDAR (International
Journal on Document Analysis and Recognition). The headline contributions are:

1. The conservative two-class certifier framework (PASS / AMBIGUOUS, every AMBIGUOUS
   carrying the reason certification was withheld) with a hard Precision=1.0 constraint
   on PASS. (Two classes since July 2026, D-021; originally three including FLAG.)

2. GCC (Glyph Confusability Check) — the character-level isolation and multi-font voting
   approach that detects errors invisible to all word-level pixel metrics.

3. The empirical demonstration that word-level pixel metrics (IoU, Surplus, Deficit,
   rp (row profile) correlation, cp (column profile) correlation, F1, Recall, Precision, and combinations)
   all fail to detect the G→C substitution in the LLG/LLC case, while GCC detects it
   with 18/20 fonts preferring the correct character.

---

## The name

The name states the method in the order it runs: take the **OCR** output, **render** the
claimed text back into an image with known fonts, and **verify** that rendering against the
pixels of the source page. A reading is trusted only when the page itself agrees with it.

---

## Project identity

- **Library name:** ocr-render-verify
- **Python package name:** `ocr_render_verify`
- **Current version:** 0.16.20 (the public release; development stopped at 0.16.19 — project
  halted, see reasons_of_halt/project_halt.md)
- **Python requirement:** ≥ 3.10
- **Primary developer:** Kian Maleki
- **Repository root:** `ocr-render-verify/`
- **Library package:** `ocr-render-verify/ocr_render_verify/`
- **Language:** Python
- **Dependencies:** pillow, numpy, pyyaml
- **Platform:** Identical results on Linux, Windows, macOS (enforced by bundled-font policy)
