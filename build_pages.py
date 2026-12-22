"""Build the self-contained GitHub Pages site in docs/."""

import argparse
import json
import shutil
from contextlib import closing
from itertools import combinations
from pathlib import Path

import pypdfium2

from server import Bank, DEFAULT_BANK, ROOT, crop_question_page, render_question_page


def publish_site(pdf_lib=None):
    output = ROOT / "docs"
    output.mkdir(exist_ok=True)
    (output / ".nojekyll").touch()
    index = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    (output / "index.html").write_text(index, encoding="utf-8", newline="\r\n")
    for filename in ("app.js", "style.css", "pages.js"):
        shutil.copyfile(ROOT / "web" / filename, output / filename)
    if pdf_lib is not None:
        library = pdf_lib / "dist" / "pdf-lib.min.js"
        license_file = pdf_lib / "LICENSE.md"
        if not (library.is_file() and license_file.is_file()):
            raise ValueError("Pass the pdf-lib package directory with --pdf-lib.")
        vendor = output / "vendor"
        vendor.mkdir(exist_ok=True)
        shutil.copyfile(library, vendor / library.name)
        shutil.copyfile(license_file, vendor / "pdf-lib-LICENSE.md")


def build(source, metadata=None):
    bank = Bank(source)
    output = ROOT / "docs"
    media = output / "media"
    media.mkdir(parents=True, exist_ok=True)
    path = output / "bank.json"
    previous = json.loads(path.read_text(encoding="utf-8"))["questions"] if path.exists() else {}
    metadata = metadata or {}
    manifest = {}
    for question in bank.questions.values():
        entry = {
            "mode": question.mode,
            "part": question.part,
            "answers": question.answers,
            "choices": question.choices,
        }
        manifest[question.id] = entry
        old = previous.get(question.id, {})
        extra = metadata.get(question.id, {})
        with pypdfium2.PdfDocument(question.pdf) as document:
            with closing(document[0]) as page, closing(page.get_textpage()) as text_page:
                text = text_page.get_text_bounded().strip()
        for field, value in {"text": text, "transcript": None, "transcriptKind": None}.items():
            value = value or extra.get(field) or old.get(field)
            if value:
                entry[field] = value
        if question.audio:
            shutil.copyfile(question.audio, media / f"{question.id}.mp3")

        source_page = render_question_page(question)
        count = len(question.answers)
        for size in range(1, count + 1):
            for items in combinations(range(count), size):
                suffix = "-" + "".join(map(str, items)) if count > 1 else ""
                image = crop_question_page(question, items, source_page)
                image.save(media / f"{question.id}{suffix}.png", format="PNG")

    path.write_text(
        json.dumps({"catalog": bank.catalog, "questions": manifest}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"Built {len(manifest)} question sets in {output}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, default=DEFAULT_BANK)
    parser.add_argument("--pdf-lib", type=Path, help="Replace the bundled pdf-lib with this package directory.")
    parser.add_argument("--metadata", type=Path, help="Supplementary A1 text and transcripts indexed by media ID.")
    parser.add_argument("--site-only", action="store_true", help="Update the web files without rebuilding question media.")
    args = parser.parse_args()
    publish_site(args.pdf_lib)
    if not args.site_only:
        metadata = json.loads(args.metadata.read_text(encoding="utf-8")) if args.metadata else None
        build(args.bank, metadata)
