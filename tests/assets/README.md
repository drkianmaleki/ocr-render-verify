# tests/assets/ — frozen test-asset folder

This folder holds the input files that the test suite pins to. It exists so that regression
tests have a stable, dedicated home for their inputs that is **never touched by day-to-day
work**. The working document folder `dev/source/` changes freely (new samples, cleanups,
re-exports); this folder does not.

## The rule

- Test assets live here and here only. A test must load its inputs from `tests/assets/`, not
  from `dev/source/` (which is a working folder and is git-ignored).
- Files here are **frozen**: once a test depends on a file in this folder, that file is not
  edited or removed. If a new variant is needed, add a new file rather than changing an
  existing one.
- Unlike `dev/source/`, this folder **is committed to git** — the assets are part of the
  tests and must travel with them.

## How assets arrive here

The workflow is problem-driven. When analysis of a working document (e.g. `dev/source/Syn_01.pdf`)
surfaces a genuine ocr-render-verify defect — a case where the library produces a wrong or unsafe result —
that specific file (or a minimal crop of it) is copied into this folder and a test is written
that pins the corrected behaviour to it. That way every fixed bug keeps a permanent, named
regression guarding it, and the exact input that exposed it can never drift.

Input quirks that are **not** ocr-render-verify defects (e.g. a PDF that was exported without a text layer,
or an OCR engine hallucinating a stray character on whitespace) do not, by themselves, earn an
asset here — the library handled them correctly. An asset is added when the *library's* response
to an input is what needs to be locked down.

## Layout

Group by the concern each asset exercises, one concern per subfolder as the suite grows, e.g.:

    tests/assets/
      tbox/        # inputs pinning tight-bbox behaviour
      loading/     # inputs pinning the input-contract loader
      ...

(The folder starts empty except for this README; subfolders are added as the first test in
each area is written.)
