# Bundled fonts: licences and notice

The 20 TrueType files in `ocr_render_verify/fonts/data/` are third-party works. They are
redistributed here unmodified: each file is byte-identical to the copy in the Ubuntu package
it came from (`fonts-dejavu` 2.37-2build1, `fonts-liberation` 1.07.4-11, `fonts-freefont-ttf`
20120503-10; checked in December 2026). They are **not** covered by this repository's MIT
licence. Each family keeps its own licence:

| Files | Family and version | Licence | Licence text in this folder |
|---|---|---|---|
| `DejaVuSans*.ttf` (4), `DejaVuSerif*.ttf` (4) | DejaVu fonts 2.37 | Bitstream Vera licence, with the Arev licence for glyphs taken from Arev; DejaVu's own changes are public domain | `DejaVu-LICENSE.txt` |
| `LiberationSans-*.ttf` (4), `LiberationSerif-*.ttf` (4) | Liberation fonts 1.07.4 | GNU GPL version 2 with the exceptions in Red Hat's Liberation licence agreement | `Liberation-1.07.4-License.txt`, `GPL-2.0.txt` |
| `FreeSerif*.ttf` (4) | GNU FreeFont, release 20120503 | GNU GPL version 3 or later, with the font-embedding exception | `GNU-FreeFont-LICENSE.txt`, `GPL-3.0.txt` |

## What each licence asks of someone who passes the files on

**DejaVu.** The fonts may be copied and redistributed, alone or inside a larger package,
as long as the copyright notices, the trademark notice and the permission notice travel with
them. `DejaVu-LICENSE.txt` is that text. A modified font must be renamed so that its name
contains neither "Bitstream" nor "Vera" (nor "Arev" or "Tavmjong Bah" for the Arev glyphs).
The fonts may not be sold by themselves.

**Liberation 1.07.4.** Version 1.x of the Liberation fonts is licensed under the GNU GPL
version 2 with two exceptions: embedding the font in a document does not put the document
under the GPL, and a physical product that ships the fonts must let its owner replace them.
"Liberation" is a trademark of Red Hat, Inc.; a modified font must be renamed and must not
use the mark. (Liberation 2.x moved to the SIL Open Font License. The files here are 1.07.4,
so the GPL terms are the ones that apply.)

**GNU FreeFont.** GNU GPL version 3 or any later version, with the same document-embedding
exception.

## Source code of the GPL-licensed fonts

The GPL asks that the source of a work be available to whoever receives it. For these fonts
the source is the set of FontForge `.sfd` files published by each project:

- Liberation 1.07.4: <https://github.com/liberationfonts/liberation-1.7-fonts> (directory `src/`)
- GNU FreeFont 20120503: `freefont-src-20120503.tar.gz` at <https://ftp.gnu.org/gnu/freefont/>

No font file in this repository has been modified.

## Where these statements come from

- DejaVu: <https://dejavu-fonts.github.io/License.html> and the `LICENSE` file of
  <https://github.com/dejavu-fonts/dejavu-fonts>.
- Liberation: `License.txt` of <https://github.com/liberationfonts/liberation-1.7-fonts>;
  the same agreement is named in each font file (name record 13 points to
  <https://fedoraproject.org/wiki/Licensing/LiberationFontLicense>).
- GNU FreeFont: <https://www.gnu.org/software/freefont/license.html> and the licence
  statement inside each font file.

This notice is a plain description, not legal advice.
