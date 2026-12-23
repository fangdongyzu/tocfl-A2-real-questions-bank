"""Import the Traditional Chinese Band A mock bank into the Pages site."""

import argparse
import json
import math
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pypdfium2
from openpyxl import load_workbook
from PIL import Image

from server import ROOT, QUESTION_RENDER_SCALE


PARTS = {
    "listening": [
        ("l-picture", "Picture Description", "看圖回答", "ABC"),
        ("l-single", "Single-round Dialogue", "問答理解", "ABC"),
        ("l-multiple", "Multiple-round Dialogue", "對話理解", "ABC"),
        ("l-dialogue", "Dialogue", "對話", "ABCD"),
    ],
    "reading": [
        ("r-sentence", "Sentence Comprehension", "單句理解", "ABC"),
        ("r-picture", "Picture Description", "看圖釋義", "ABC"),
        ("r-gap", "Gap Filling", "選詞填空", "ABC"),
        ("r-paragraph", "Paragraph Completion", "完成段落", "ABCDEF"),
        ("r-comprehension", "Reading Comprehension", "閱讀理解", "ABCD"),
    ],
}
CODE = re.compile(r"[QD]\d{8}")


def answer_keys(path):
    workbook = load_workbook(path, read_only=True, data_only=True)
    records = {}
    current = None
    try:
        for code, answer in workbook.active.iter_rows(min_row=2, min_col=2, max_col=3, values_only=True):
            if isinstance(code, str) and CODE.fullmatch(code):
                current = code
                if current in records:
                    raise ValueError(f"Duplicate answer key {current} in {path}.")
                records[current] = ""
            if current and isinstance(answer, str):
                records[current] += answer.strip().upper()
    finally:
        workbook.close()
    return records


def render_sheet(source, output, allow_text_only=False, find_number=False):
    number_box = None
    with pypdfium2.PdfDocument(source) as document:
        with closing(document[0]) as page, closing(page.get_textpage()) as text_page:
            content = text_page.get_text_bounded().strip()
            content = re.sub(r"^1\.[ \t]*(?:\n|$)", "", content.replace("\r\n", "\n")).strip()
            if allow_text_only and content:
                return content, None
            if find_number:
                with closing(text_page.search("1.")) as search:
                    match = search.get_next()
                    if match is None or search.get_next() is not None:
                        raise ValueError(f"Expected one question number in {source}.")
                boxes = [text_page.get_charbox(index) for index in range(match[0], match[0] + match[1])]
                number_box = (
                    min(box[0] for box in boxes), min(box[1] for box in boxes),
                    max(box[2] for box in boxes), max(box[3] for box in boxes),
                )
                page_width, page_height = page.get_size()
            with closing(page.render(scale=QUESTION_RENDER_SCALE)) as bitmap:
                image = bitmap.to_pil().convert("RGB")

    ink = image.convert("L").point(lambda value: 255 if value < 230 else 0)
    box = ink.getbbox()
    if not box:
        raise ValueError(f"Could not find question content in {source}.")
    left, top, right, bottom = box
    padding = 12
    crop = (max(0, left - padding), max(0, top - padding),
            min(image.width, right + padding), min(image.height, bottom + padding))
    if number_box:
        _, number_bottom, number_right, number_top = number_box
        scale_x, scale_y = image.width / page_width, image.height / page_height
        number_box = [
            0, max(0, math.floor((page_height - number_top) * scale_y - crop[1]) - 2),
            math.ceil(number_right * scale_x - crop[0]) + 2,
            math.ceil((page_height - number_bottom) * scale_y - crop[1]) + 2,
        ]
    image = image.crop(crop)
    image.quantize(colors=96, method=Image.Quantize.MEDIANCUT).save(output, optimize=True)
    return content, number_box


def export_audio(source, destination, ffmpeg):
    if ffmpeg is None:
        shutil.copyfile(source, destination)
        return
    subprocess.run([
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
        "-vn", "-map_metadata", "-1", "-ac", "1", "-ar", "24000", "-b:a", "40k",
        str(destination),
    ], check=True)


def build(source, ffmpeg=None, metadata=None):
    output = ROOT / "docs"
    media = output / "media" / "band-a"
    media.mkdir(parents=True, exist_ok=True)
    path = output / "bank-band-a.json"
    previous = json.loads(path.read_text(encoding="utf-8"))["questions"] if path.exists() else {}
    metadata = metadata or {}
    catalog = {}
    questions = {}
    audio_jobs = []
    for mode, parts in PARTS.items():
        skill_parts = []
        catalog[mode] = {"title": mode.title(), "parts": skill_parts}
        prefix = mode[0]
        for part, title, chinese, choices in parts:
            folder = source / f"{prefix.upper()}_{title}"
            sheets = {file.stem: file for file in (folder / "T").rglob("*.pdf")}
            tracks = {file.stem: file for file in (folder / "MP3").rglob("*.mp3")}
            scripts = {file.stem: file for file in (folder / "Listening Script").rglob("*.pdf")}
            keys = answer_keys(folder / "Answer.xlsx")
            available = sets = 0
            missing = []
            for code, answers in keys.items():
                if code not in sheets:
                    missing.append(code)
                    continue
                expected_count = 5 if part in {"r-gap", "r-paragraph"} else 1
                if len(answers) != expected_count or any(answer not in choices for answer in answers):
                    raise ValueError(f"Invalid answers for {title} {code}.")
                question_id = f"{prefix}-{code}"
                if question_id in questions:
                    raise ValueError(f"Duplicate question {question_id}.")
                if mode == "listening" and (code not in tracks or code not in scripts):
                    raise ValueError(f"Missing audio or listening script for {title} {code}.")
                question = {"mode": mode, "part": part, "answers": answers, "choices": choices}
                embedded, number_box = render_sheet(
                    sheets[code], media / f"{question_id}.png", find_number=part == "r-comprehension",
                )
                if number_box:
                    question["numberBox"] = number_box
                content = embedded or metadata.get(question_id, {}).get("text") or previous.get(question_id, {}).get("text")
                if content:
                    question["text"] = content
                if mode == "listening":
                    audio_jobs.append((tracks[code], media / f"{question_id}.mp3", ffmpeg))
                    transcript, _ = render_sheet(scripts[code], media / f"{question_id}-script.png", allow_text_only=True)
                    if transcript:
                        question["transcript"] = transcript
                    else:
                        question["transcriptImage"] = True
                questions[question_id] = question
                available += len(answers)
                sets += 1
            if not sets:
                raise ValueError(f"No Traditional Chinese question sheets found in {folder / 'T'}.")
            if missing:
                print(f"{title}: source is missing {len(missing)} Traditional Chinese sheets.", flush=True)
            skill_parts.append({"id": part, "title": title, "chinese": chinese, "available": available, "sets": sets})
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(export_audio, *job) for job in audio_jobs]
        for future in futures:
            future.result()
    path.write_text(
        json.dumps({"catalog": catalog, "questions": questions}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"Imported {len(questions)} Band A question sheets.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Folder with the extracted official Band A archives.")
    parser.add_argument("--ffmpeg", help="Optional ffmpeg executable for compact speech audio.")
    parser.add_argument("--metadata", type=Path, help="Optional supplementary question text indexed by media ID.")
    args = parser.parse_args()
    metadata = json.loads(args.metadata.read_text(encoding="utf-8")) if args.metadata else None
    build(args.source, args.ffmpeg, metadata)
