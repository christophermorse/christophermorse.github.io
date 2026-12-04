"""Build a cover letter PDF in the CV's printed design.

  python scripts/build_letter.py variants/<letter>.yaml

The letter file gives `output`, `date`, `recipient` (lines), `salutation`,
`paragraphs`, `closing` and `signature`, and may name a CV `variant` whose
`person` block (position, photo) the letterhead takes on. Like the CV, the
PDF carries private contact details, so keep letters in gitignored variants/.
"""

import argparse
import html
import sys
from datetime import date
from pathlib import Path

from build_cv import BRASS, PRIVATE_FILE, ROOT, contact_links, print_to_pdf
from cv_common import load_cv, load_yaml, markdown

LETTER_CSS = """
<style>
  @page { @bottom-left { content: none; } @bottom-right { content: none; } }
  body { font-size: 10.3pt; line-height: 1.4; }
  .dateline { margin: 0 0 5mm; color: var(--faded); }
  .recipient { margin: 0 0 5mm; }
  .letter p { margin: 0 0 3.2mm; text-align: left; hyphens: manual; }
  .letter .salutation { margin-bottom: 3.6mm; }
  .closing { margin-top: 4.5mm; }
  .signature { font: 400 15pt/1.2 var(--display); margin-top: 2mm; }
</style>
"""


def us_date(value):
    if not isinstance(value, date):
        value = date.fromisoformat(str(value))
    return f"{value:%B} {value.day}, {value.year}"


def letterhead(person):
    name = f'{person["first_name"]} {person["last_name"]}'
    if person.get("suffix"):
        name += f', {person["suffix"]}'
    ornament = (
        f'<svg viewBox="0 0 52 10"><path d="M26 .5L30.5 5L26 9.5L21.5 5Z" fill="{BRASS}"/>'
        f'<circle cx="15" cy="5" r="1.2" fill="{BRASS}"/>'
        f'<circle cx="37" cy="5" r="1.2" fill="{BRASS}"/></svg>'
    )
    return (
        f'<header><div class="ident"><div><h1>{html.escape(name)}</h1>'
        f'<p class="position">{markdown(person["position"])}</p>'
        f'{contact_links(person)}</div></div>'
        f'<div class="flourish"><i></i>{ornament}<i></i></div></header>'
    )


def render_letter(letter, person):
    paragraphs = letter["paragraphs"]
    body = "".join(f"<p>{markdown(p)}</p>" for p in paragraphs)
    recipient = "<br />".join(markdown(line) for line in letter.get("recipient", []))
    return (
        LETTER_CSS
        + letterhead(person)
        + f'<p class="dateline">{us_date(letter["date"])}</p>'
        + (f'<p class="recipient">{recipient}</p>' if recipient else "")
        + '<div class="letter">'
        + f'<p class="salutation">{markdown(letter["salutation"])}</p>'
        + body
        + f'<p class="closing">{markdown(letter.get("closing", "Sincerely,"))}</p>'
        + f'<p class="signature">{markdown(letter["signature"])}</p>'
        + "</div>"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("letter", type=Path)
    args = parser.parse_args()

    letter = load_yaml(args.letter)
    cv = load_cv()
    private = (load_yaml(PRIVATE_FILE) if PRIVATE_FILE.exists() else None) or {}
    person = {**cv["person"], **private.get("person", {})}
    if letter.get("variant"):
        person.update(load_yaml(args.letter.parent / letter["variant"]).get("person", {}))
    if "output" not in letter:
        sys.exit(f"{args.letter}: give the PDF's file name as `output`")

    author = f'{person["first_name"]} {person["last_name"]}'
    template = (ROOT / "site" / "cv_print.html").read_text(encoding="utf-8")
    document = (
        template.replace("/*TITLE*/", f"{author}: Cover Letter")
        .replace("/*AUTHOR*/", author)
        .replace("/*BODY*/", render_letter(letter, person))
    )
    output = (args.letter.parent / letter["output"]).resolve()
    print_to_pdf(document, output)
    print(f"Built {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
