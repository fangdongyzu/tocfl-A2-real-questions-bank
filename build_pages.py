"""Build the self-contained GitHub Pages site in docs/."""

import argparse
import json
import shutil
from itertools import combinations
from pathlib import Path

from server import Bank, DEFAULT_BANK, ROOT, crop_question_page, render_question_page


def build(source, pdf_lib):
    library = pdf_lib / "dist" / "pdf-lib.min.js"
    license_file = pdf_lib / "LICENSE.md"
    if not (library.is_file() and license_file.is_file()):
        raise ValueError("Pass the pdf-lib package directory with --pdf-lib.")
    bank = Bank(source)
    output = ROOT / "docs"
    media = output / "media"
    vendor = output / "vendor"
    media.mkdir(parents=True, exist_ok=True)
    vendor.mkdir(exist_ok=True)

    web = ROOT / "web"
    index = (web / "index.html").read_text(encoding="utf-8")
    index = index.replace(
        '<script src="./app.js" defer></script>',
        '<script src="./pages.js" defer></script>\n  <script src="./app.js" defer></script>',
    )
    (output / "index.html").write_text(index, encoding="utf-8")
    (output / ".nojekyll").touch()
    for filename in ("app.js", "style.css", "pages.js"):
        shutil.copyfile(web / filename, output / filename)
    shutil.copyfile(library, vendor / library.name)
    shutil.copyfile(license_file, vendor / "pdf-lib-LICENSE.md")

    manifest = {}
    for question in bank.questions.values():
        manifest[question.id] = {
            "mode": question.mode,
            "part": question.part,
            "answers": question.answers,
            "choices": question.choices,
        }
        if question.audio:
            shutil.copyfile(question.audio, media / f"{question.id}.mp3")

        source_page = render_question_page(question)
        count = len(question.answers)
        for size in range(1, count + 1):
            for items in combinations(range(count), size):
                suffix = "-" + "".join(map(str, items)) if count > 1 else ""
                image = crop_question_page(question, items, source_page)
                image.save(media / f"{question.id}{suffix}.png", format="PNG")

    (output / "bank.json").write_text(
        json.dumps({"catalog": bank.catalog, "questions": manifest}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"Built {len(manifest)} question sets in {output}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, default=DEFAULT_BANK)
    parser.add_argument("--pdf-lib", type=Path, default=ROOT / "node_modules" / "pdf-lib")
    args = parser.parse_args()
    build(args.bank, args.pdf_lib)
