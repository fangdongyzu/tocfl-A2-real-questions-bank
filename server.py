"""Local TOCFL mock-exam server."""

import argparse
import json
import re
import secrets
import shutil
import socket
import threading
import webbrowser
from contextlib import closing
from copy import copy
from dataclasses import dataclass
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from ipaddress import IPv4Address
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pypdfium2
from openpyxl import load_workbook
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import RectangleObject
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parent
DEFAULT_BANK = Path.home() / "Desktop" / "TOCFL A2 Questions Base"
INDEX_LEVEL = "入門級"
EXAM_BAND = "A"
MODES = {"listening": "Listening", "reading": "Reading"}
PARTS = {
    "listening": [
        ("l-picture", "Picture Description", "看圖回答", "L", 3),
        ("l-single", "Single-round Dialogue", "問答理解", "L", 3),
        ("l-multiple", "Multiple-round Dialogue", "對話理解", "L", 3),
    ],
    "reading": [
        ("r-sentence", "Sentence Comprehension", "單句理解", "R", 3),
        ("r-picture", "Picture Description", "看圖釋義", "R", 3),
        ("r-gap", "Gap Filling", "選詞填空", "R", 3),
        ("r-comprehension", "Reading Comprehension", "短文閱讀", "R", 4),
    ],
}
# Row boundaries measured on 495px-high previews of the supplied gap-filling pages.
# The area before the first boundary contains the shared illustration.
GAP_BANDS = {
    "Q00005800": (140, 193, 246, 298, 351, 402),
    "Q00029300": (141, 194, 247, 299, 352, 405),
    "Q00077100": (165, 217, 270, 322, 375, 429),
    "Q00275200": (167, 219, 272, 324, 377, 430),
    "Q00330200": (146, 198, 251, 304, 356, 411),
    "Q00813100": (129, 181, 234, 286, 339, 393),
    "Q00945600": (122, 174, 239, 292, 344, 398),
}
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/pages.js": ("pages.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/bank.json": ("bank.json", "application/json; charset=utf-8"),
    "/bank-band-a.json": ("bank-band-a.json", "application/json; charset=utf-8"),
    "/vendor/pdf-lib.min.js": ("vendor/pdf-lib.min.js", "text/javascript; charset=utf-8"),
}
RENDER_LOCK = threading.Lock()
QUESTION_RENDER_SCALE = 2.3


@dataclass(frozen=True)
class Question:
    id: str
    mode: str
    part: str
    pdf: Path
    audio: Path | None
    answers: str
    choices: str


class Bank:
    def __init__(self, source):
        self.questions = {}
        self.pools = {}
        self.catalog = {}
        self.part_names = {}
        self.random = secrets.SystemRandom()

        for mode, definitions in PARTS.items():
            pools_by_format = {}
            parts = []
            for part_id, name, chinese, prefix, option_count in definitions:
                pool = []
                self.pools[part_id] = pool
                self.part_names[part_id] = name
                pools_by_format[name] = (part_id, prefix, "ABCD"[:option_count])
                parts.append({"id": part_id, "title": name, "chinese": chinese})

            with (source / f"{MODES[mode]}_Index.xlsx").open("rb") as index:
                book = load_workbook(index, read_only=True, data_only=True)
                try:
                    for _, name, code, answers in book[INDEX_LEVEL].iter_rows(
                        min_row=2, max_col=4, values_only=True
                    ):
                        if name not in pools_by_format or not isinstance(code, str):
                            continue
                        part_id, prefix, choices = pools_by_format[name]
                        pdf = source / f"{prefix}_{name}" / f"{code}.pdf"
                        audio = source / "L_MP3" / f"{code}.mp3" if mode == "listening" else None
                        if not pdf.is_file() or (audio is not None and not audio.is_file()):
                            raise ValueError(f"Missing question material for {mode} {code}.")
                        answers = str(answers).strip().upper()
                        if len(answers) != (5 if part_id == "r-gap" else 1) or any(
                            answer not in choices for answer in answers
                        ):
                            raise ValueError(f"Invalid answer key for {mode} {code}.")
                        if part_id == "r-gap" and code not in GAP_BANDS:
                            raise ValueError(f"Gap filling layout is unavailable for {code}.")
                        question_id = f"{prefix.lower()}-{code}"
                        if question_id in self.questions:
                            raise ValueError(f"Duplicate question identifier {question_id}.")
                        question = Question(question_id, mode, part_id, pdf, audio, answers, choices)
                        self.questions[question_id] = question
                        self.pools[part_id].append(question)
                finally:
                    book.close()

            for part in parts:
                pool = self.pools[part["id"]]
                part["available"] = sum(len(question.answers) for question in pool)
                part["sets"] = len(pool)
            self.catalog[mode] = {"title": MODES[mode], "parts": parts}

    def draw(self, request):
        mode = request.get("mode")
        if not isinstance(mode, str) or mode not in self.catalog:
            raise ValueError("Choose Listening or Reading.")
        counts = request.get("counts")
        if not isinstance(counts, dict):
            raise ValueError("Set the number of questions for each part.")
        parts = self.catalog[mode]["parts"]
        if counts.keys() - {part["id"] for part in parts}:
            raise ValueError("Choose parts from the selected skill.")

        selected = []
        for part in parts:
            count = counts.get(part["id"], 0)
            if type(count) is not int or not 0 <= count <= part["available"]:
                raise ValueError(f"Choose 0 to {part['available']} questions for {part['title']}.")
            pool = self.pools[part["id"]]
            group_size = 5 if part["id"] == "r-gap" else 1
            groups = self.random.sample(pool, (count + group_size - 1) // group_size)
            for question in groups:
                size = min(count, group_size)
                items = sorted(self.random.sample(range(group_size), size))
                selected.append(self.describe(question, items))
                count -= size

        if not selected:
            raise ValueError("Select at least one question.")
        return {"mode": mode, "entries": selected}

    def describe(self, question, items):
        return {
            "id": question.id,
            "part": question.part,
            "items": items,
            "choices": question.choices,
            "grouped": len(question.answers) > 1,
            "audio": f"/media/{question.id}.mp3" if question.audio else None,
            "image": f"/media/{question.id}.png?items={','.join(map(str, items))}&v=2",
        }

    def lookup(self, query):
        match = re.fullmatch(r"(?:(L|R)-)?Q?([0-9]{1,8})", query.strip().upper())
        if not match:
            raise ValueError("Enter a question code such as Q00092200.")

        prefix, digits = match.groups()
        code = f"Q{digits.zfill(8)}"
        results = []
        for skill in (prefix.lower(),) if prefix else ("l", "r"):
            question = self.questions.get(f"{skill}-{code}")
            if question:
                results.append({
                    **self.describe(question, list(range(len(question.answers)))),
                    "code": code,
                    "skill": MODES[question.mode],
                    "partTitle": self.part_names[question.part],
                    "answers": list(question.answers),
                })
        return results

    def validate_selection(self, entries):
        if not isinstance(entries, list) or not 1 <= len(entries) <= len(self.questions):
            raise ValueError("Generate an exam first.")
        selected = []
        seen = set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("The question selection is invalid.")
            question_id = entry.get("id")
            question = self.questions.get(question_id) if isinstance(question_id, str) else None
            if question is None or question_id in seen:
                raise ValueError("The question selection is invalid.")
            if selected and selected[0][0].mode != question.mode:
                raise ValueError("Choose questions from one exam skill.")
            selected.append((question, validate_items(question, entry.get("items"))))
            seen.add(question_id)
        return selected

    def grade(self, request):
        selected = self.validate_selection(request.get("entries"))
        responses = request.get("responses")
        if not isinstance(responses, dict):
            raise ValueError("The answers are invalid.")

        results = {}
        correct = 0
        answered = 0
        for question, items in selected:
            for index in items:
                key = f"{question.id}:{index}"
                response = responses.get(key)
                if response is not None and (
                    not isinstance(response, str) or len(response) != 1 or response not in question.choices
                ):
                    raise ValueError("One answer choice is invalid.")
                solution = question.answers[index]
                results[key] = solution
                answered += response is not None
                correct += response == solution
        return {"correct": correct, "answered": answered, "total": len(results), "answers": results}


def validate_items(question, items):
    if (
        not isinstance(items, list)
        or not 1 <= len(items) <= len(question.answers)
        or any(type(item) is not int or not 0 <= item < len(question.answers) for item in items)
        or sorted(set(items)) != items
    ):
        raise ValueError("The question selection is invalid.")
    return tuple(items)


def slices(question, items, height):
    bands = GAP_BANDS[question.pdf.stem]
    return [(0, bands[0] * height / 495)] + [
        (bands[item] * height / 495, bands[item + 1] * height / 495) for item in items
    ]


def source_number_box(image):
    """Locate the standalone number above a supplied listening question."""
    scale_x, scale_y = image.width / 595, image.height / 842
    start_x, start_y = round(48 * scale_x), round(68 * scale_y)
    # Restrict detection to the top margin, above the option labels.
    search = image.crop((start_x, start_y, round(225 * scale_x), round(94 * scale_y)))
    ink = ImageOps.grayscale(search).point(lambda pixel: 255 if pixel < 164 else 0)
    columns = [x for x, occupied in enumerate(ink.getprojection()[0]) if occupied]
    if not columns:
        return None

    left = right = columns[0]
    period_start = None
    for x in columns[1:]:
        gap = x - right - 1
        if gap > round(4.5 * scale_x):
            break
        if gap:
            period_start = x
        right = x
    right += 1
    if period_start is None or not 4 <= (right - left) / scale_x <= 18:
        return None

    _, top, _, bottom = ink.crop((left, 0, right, ink.height)).getbbox()
    _, period_top, _, period_bottom = ink.crop((period_start, 0, right, ink.height)).getbbox()
    if (
        not 6 <= (bottom - top) / scale_y <= 13
        or period_bottom - period_top > round(3.5 * scale_y)
        or period_top < bottom - round(4 * scale_y)
    ):
        return None

    padding = round(1.7 * scale_x)
    return (
        start_x + left - padding, start_y + top - padding,
        start_x + right + padding, start_y + bottom + padding,
    )


def render_question_page(question):
    with RENDER_LOCK, pypdfium2.PdfDocument(question.pdf) as document:
        with closing(document[0]) as page, closing(page.render(scale=QUESTION_RENDER_SCALE)) as bitmap:
            image = bitmap.to_pil().convert("RGB")

    if question.mode == "listening":
        number = source_number_box(image)
        if number:
            image.paste("white", number)
    return image


def crop_question_page(question, items, image):
    if len(items) != len(question.answers):
        bands = [(round(top), round(bottom)) for top, bottom in slices(question, items, image.height)]
        stacked = Image.new("RGB", (image.width, sum(bottom - top for top, bottom in bands)), "white")
        y = 0
        for top, bottom in bands:
            stacked.paste(image.crop((0, top, image.width, bottom)), (0, y))
            y += bottom - top
        image = stacked

    ink = ImageOps.grayscale(image).point(lambda pixel: 255 if pixel < 209 else 0)
    bounds = ink.getbbox()
    if bounds:
        left, top, right, bottom = bounds
        margin = 22
        image = image.crop((
            max(0, left - margin), max(0, top - margin),
            min(image.width, right + margin), min(image.height, bottom + margin),
        ))
    return image


@lru_cache(maxsize=64)
def question_image(question, items):
    output = BytesIO()
    crop_question_page(question, items, render_question_page(question)).save(output, format="PNG")
    return output.getvalue()


@lru_cache(maxsize=640)
def print_regions(question, items):
    """Measure the visible content of each retained strip in page coordinates."""
    pages = []
    with RENDER_LOCK, pypdfium2.PdfDocument(question.pdf) as document:
        for index in range(len(document)):
            remove_number = question.mode == "listening" and index == 0
            scale = QUESTION_RENDER_SCALE if remove_number else 1
            with closing(document[index]) as page, closing(page.render(scale=scale)) as bitmap:
                gray = ImageOps.grayscale(bitmap.to_pil())

            number = source_number_box(gray) if remove_number else None
            ink = gray.point(lambda pixel: 255 if pixel < 245 else 0)
            width, height = ink.size
            if number:
                ink.paste(0, number)

            bands = [(0, height)] if len(items) == len(question.answers) else slices(question, items, height)
            # This source carries a standalone page number near the bottom of the sheet.
            if question.pdf.stem == "Q00488600" and index == 0:
                bands = [(0, height * 0.9)]
            rows = []
            padding = round(3 * scale)
            for start, end in bands:
                start, end = round(start), round(end)
                bounds = ink.crop((0, start, width, end)).getbbox()
                if bounds:
                    left, top, right, bottom = bounds
                    rows.append((
                        max(0, left - padding), max(start, start + top - padding),
                        min(width, right + padding), min(end, start + bottom + padding),
                    ))

            # Use one horizontal crop to keep the illustration and its blanks aligned.
            left = min((row[0] for row in rows), default=0) / width
            right = max((row[2] for row in rows), default=width) / width
            pages.append(tuple((left, 1 - bottom / height, right, 1 - top / height) for _, top, _, bottom in rows))
    return tuple(pages)


def print_page_header(labels, width, height, margin, mode, page_number):
    labels.setFillColorRGB(0.12, 0.15, 0.24)
    labels.setFont("Helvetica-Bold", 11)
    labels.drawString(margin, height - 29, f"TOCFL {EXAM_BAND}  /  {MODES[mode]} Mock Exam")
    labels.setStrokeColorRGB(0.47, 0.50, 0.58)
    labels.setLineWidth(0.5)
    labels.line(margin, height - 37, width - margin, height - 37)
    labels.setFont("Helvetica", 8)
    labels.drawRightString(width - margin, 18, f"Page {page_number}")
    if mode == "listening":
        labels.drawString(margin, 18, "Play the matching audio tracks in the mock exam.")


def exam_pdf(selected, part_names):
    width, height = A4
    margin = 32
    page_top, page_bottom = height - 50, 34
    label_height, question_gap, strip_gap = 17, 8, 4
    mode = selected[0][0].mode
    writer = PdfWriter()
    writer.add_metadata({"/Title": f"TOCFL {EXAM_BAND} {MODES[mode]} Mock Exam"})
    labels_file = BytesIO()
    labels = canvas.Canvas(labels_file, pagesize=A4)
    sheet = None
    pen = page_top
    first = 1

    for question, items in selected:
        source = PdfReader(question.pdf)
        last = first + len(items) - 1
        label = f"Question {first}" if first == last else f"Questions {first}-{last}"
        for original, regions in zip(source.pages, print_regions(question, items), strict=True):
            if original.rotation:
                original.transfer_rotation_to_content()
            box = original.cropbox
            strips = [
                RectangleObject((
                    float(box.left) + left * float(box.width),
                    float(box.bottom) + bottom * float(box.height),
                    float(box.left) + right * float(box.width),
                    float(box.bottom) + top * float(box.height),
                ))
                for left, bottom, right, top in regions
            ]
            content_height = sum(float(strip.height) for strip in strips) + max(0, len(strips) - 1) * strip_gap
            scale = 1
            if strips:
                scale = min(
                    1,
                    (width - 2 * (margin + 4)) / float(strips[0].width),
                    (page_top - page_bottom - label_height) / content_height,
                )

            if sheet is None or pen - label_height - content_height * scale < page_bottom:
                if sheet is not None:
                    labels.showPage()
                sheet = writer.add_blank_page(width=width, height=height)
                print_page_header(labels, width, height, margin, mode, len(writer.pages))
                pen = page_top
            else:
                labels.setStrokeColorRGB(0.79, 0.81, 0.85)
                labels.line(margin, pen + 3, width - margin, pen + 3)

            labels.setFont("Helvetica-Bold", 10)
            labels.drawString(margin, pen - 8, f"{label} | {question.pdf.stem}")
            labels.setFont("Helvetica", 9)
            labels.drawRightString(width - margin, pen - 8, part_names[question.part])
            pen -= label_height

            for bounds in strips:
                strip = copy(original)
                strip.cropbox = bounds
                transform = Transformation().scale(scale).translate(
                    margin + 4 - float(bounds.left) * scale,
                    pen - float(bounds.top) * scale,
                )
                sheet.merge_transformed_page(strip, transform)
                pen -= (float(bounds.height) + strip_gap) * scale
            pen -= question_gap - (strip_gap * scale if strips else 0)

        first = last + 1

    labels.save()
    for sheet, overlay in zip(writer.pages, PdfReader(labels_file).pages, strict=True):
        sheet.merge_page(overlay)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class RequestHandler(BaseHTTPRequestHandler):
    def respond(self, status, content, content_type, headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def send_json(self, value, status=HTTPStatus.OK):
        self.respond(status, json.dumps(value).encode(), "application/json; charset=utf-8")

    def send_audio(self, path):
        size = path.stat().st_size
        begin, end = 0, size - 1
        requested = self.headers.get("Range")
        if requested:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested)
            if not match or not any(match.groups()):
                self.respond(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, b"", "audio/mpeg",
                             {"Content-Range": f"bytes */{size}"})
                return
            start, finish = match.groups()
            if start:
                begin = int(start)
                end = min(end, int(finish)) if finish else end
            else:
                begin = max(0, size - int(finish))
            if begin > end:
                self.respond(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, b"", "audio/mpeg",
                             {"Content-Range": f"bytes */{size}"})
                return

        self.send_response(HTTPStatus.PARTIAL_CONTENT if requested else HTTPStatus.OK)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - begin + 1))
        if requested:
            self.send_header("Content-Range", f"bytes {begin}-{end}/{size}")
        self.end_headers()
        if self.command != "HEAD":
            with path.open("rb") as audio:
                audio.seek(begin)
                if requested:
                    remaining = end - begin + 1
                    while remaining:
                        chunk = audio.read(min(remaining, 65536))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                else:
                    shutil.copyfileobj(audio, self.wfile)

    def do_GET(self):
        route = urlsplit(self.path)
        bank = self.server.bank
        try:
            if bank is not None and route.path == "/api/catalog":
                self.send_json(bank.catalog)
                return
            if bank is not None and route.path == "/api/lookup":
                matches = bank.lookup(parse_qs(route.query).get("code", [""])[0])
                if matches:
                    self.send_json({"matches": matches})
                else:
                    self.send_json({"error": "No question matched that code. Check the code and try again."},
                                   HTTPStatus.NOT_FOUND)
                return
            if route.path in STATIC_FILES:
                name, content_type = STATIC_FILES[route.path]
                if bank is not None and name == "bank.json":
                    self.send_json(self.server.a1_manifest)
                    return
                content = (ROOT / "docs" / name).read_bytes()
                if bank is not None and name == "index.html":
                    content = content.replace(b'<script src="./pages.js', b'<script data-local-bank src="./pages.js')
                self.respond(HTTPStatus.OK, content, content_type)
                return
            if route.path == "/favicon.ico":
                self.respond(HTTPStatus.NO_CONTENT, b"", "image/x-icon")
                return
            media = re.fullmatch(r"/media/([lr]-Q\d{8})\.(mp3|png)", route.path)
            if bank is not None and media:
                question = bank.questions.get(media[1])
                if question and media[2] == "mp3" and question.audio:
                    self.send_audio(question.audio)
                    return
                if question and media[2] == "png":
                    raw_items = parse_qs(route.query).get("items", ["0"])[0]
                    items = validate_items(question, [int(index) for index in raw_items.split(",")])
                    self.respond(HTTPStatus.OK, question_image(question, items), "image/png",
                                 {"Cache-Control": "private, max-age=3600"})
                    return
            if re.fullmatch(r"/media/(?:band-a/)?[lr]-[DQ]\d{8}(?:-(?:[0-4]+|script))?\.(?:mp3|png)", route.path):
                path = ROOT / "docs" / route.path.lstrip("/")
                if path.is_file():
                    if path.suffix == ".mp3":
                        self.send_audio(path)
                    else:
                        self.respond(HTTPStatus.OK, path.read_bytes(), "image/png")
                    return
            self.send_json({"error": "Page not found."}, HTTPStatus.NOT_FOUND)
        except ValueError as error:
            self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    do_HEAD = do_GET

    def do_POST(self):
        route = urlsplit(self.path).path
        if self.server.bank is None or route not in {"/api/draw", "/api/grade", "/api/pdf"}:
            self.send_json({"error": "Page not found."}, HTTPStatus.NOT_FOUND)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size <= 0 or size > 128_000:
                raise ValueError("The exam request is empty or too large.")
            body = self.rfile.read(size).decode("utf-8")
            if route == "/api/pdf":
                body = parse_qs(body).get("selection", ["{}"])[0]
            request = json.loads(body)
            if not isinstance(request, dict):
                raise ValueError("The exam request is invalid.")
            bank = self.server.bank
            if route == "/api/draw":
                self.send_json(bank.draw(request))
            elif route == "/api/grade":
                self.send_json(bank.grade(request))
            else:
                selected = bank.validate_selection(request.get("entries"))
                mode = selected[0][0].mode
                self.respond(HTTPStatus.OK, exam_pdf(selected, bank.part_names), "application/pdf",
                             {"Content-Disposition": f'inline; filename="tocfl-{EXAM_BAND.lower()}-{mode}-mock.pdf"'})
        except ValueError as error:
            self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def is_private_adapter(address):
    ip = IPv4Address(address)
    return ip.is_private and not (ip.is_loopback or ip.is_link_local or ip.is_unspecified)


def local_manifest(bank):
    published = json.loads((ROOT / "docs" / "bank.json").read_text(encoding="utf-8"))["questions"]
    questions = {}
    for question_id, question in bank.questions.items():
        entry = {
            "mode": question.mode,
            "part": question.part,
            "answers": question.answers,
            "choices": question.choices,
        }
        reference = published.get(question_id, {})
        for field in ("text", "transcript", "transcriptKind"):
            if field in reference:
                entry[field] = reference[field]
        questions[question_id] = entry
    return {"catalog": bank.catalog, "questions": questions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, help="Override the bundled A1 question bank with a source folder.")
    parser.add_argument("--port", type=int, default=8765, help="Local port. Use 0 for an available port.")
    parser.add_argument("--open", action="store_true", help="Open the exam site in your browser.")
    parser.add_argument("--lan", nargs="?", const="", metavar="IP",
                        help="Bind to a private local IPv4 address for phones and tablets.")
    args = parser.parse_args()
    try:
        host = "127.0.0.1"
        if args.lan is not None:
            addresses = [args.lan] if args.lan else socket.gethostbyname_ex(socket.gethostname())[2]
            host = next((address for address in addresses if is_private_adapter(address)), None)
            if host is None:
                raise ValueError("Connect the PC to Wi-Fi with a private IPv4 address, then start Wi-Fi mode again.")
        bank_path = args.bank or (DEFAULT_BANK if DEFAULT_BANK.is_dir() else None)
        bank = Bank(bank_path) if bank_path else None
        a1_manifest = local_manifest(bank) if bank else None
        server = ThreadingHTTPServer((host, args.port), RequestHandler)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not start TOCFL Practice. {error}\n")
    with server:
        server.bank = bank
        server.a1_manifest = a1_manifest
        url = f"http://{host}:{server.server_port}/"
        print(f"TOCFL Practice is ready at {url}. Press Ctrl+C to stop.", flush=True)
        if args.lan is not None:
            print("Open the same address on a phone connected to the PC's Wi-Fi network.", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
