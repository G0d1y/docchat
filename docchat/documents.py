"""Turns a file into small pieces of clean text that remember their page."""
import io
import re
import zipfile
from pathlib import PurePath

MAX_BYTES = 5 * 1024 * 1024
MAX_UNPACKED = 50 * 1024 * 1024
MAX_CHUNKS = 400
CHUNK_SIZE = 800  # letters: about one long paragraph

_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "\u00a0": " ", "\u0640": None, "\x00": None}
                         | {chr(0x660 + i): str(i) for i in range(10)} | {chr(0x6F0 + i): str(i) for i in range(10)})


class UnreadableDocument(Exception):
    pass


def clean(text: str) -> str:
    """One spelling for the same word, so "كتاب ۵" and "کتاب 5" find each other."""
    text = text.translate(_LETTERS)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r" ?\n ?", "\n", text).strip()


def read(name: str, data: bytes) -> list[tuple[int | None, str]]:
    """Returns (page, text) pairs. Only PDF files have pages."""
    kind = PurePath(name).suffix.lower()
    try:
        if kind == ".pdf":
            from pypdf import PdfReader
            pages = [(i, page.extract_text()) for i, page in enumerate(PdfReader(io.BytesIO(data)).pages, 1)]
        elif kind == ".docx":
            from docx import Document
            # A docx file is a zip. A few megabytes can unpack to gigabytes.
            if sum(entry.file_size for entry in zipfile.ZipFile(io.BytesIO(data)).infolist()) > MAX_UNPACKED:
                raise UnreadableDocument("این فایل بیش از حد بزرگ است")
            document = Document(io.BytesIO(data))
            rows = [" | ".join(cell.text for cell in row.cells) for table in document.tables for row in table.rows]
            pages = [(None, "\n\n".join([p.text for p in document.paragraphs] + rows))]
        elif kind in (".txt", ".md"):
            pages = [(None, data.decode("utf-8-sig"))]
        else:
            raise UnreadableDocument("فقط فایل PDF، Word (docx)، txt و md")
    except UnreadableDocument:
        raise
    except Exception as error:  # broken files fail in many different ways inside these libraries
        raise UnreadableDocument("این فایل باز نشد") from error
    pages = [(page, clean(text)) for page, text in pages]
    if not any(text for _, text in pages):
        raise UnreadableDocument("متنی در این فایل پیدا نشد؛ شاید عکس اسکن‌شده است")
    return pages


def split(pages: list[tuple[int | None, str]]) -> list[tuple[int | None, str]]:
    """Joins whole paragraphs up to CHUNK_SIZE. Only a paragraph that is too long by itself is cut, at a sentence."""
    chunks = []
    for page, text in pages:
        current = ""
        for paragraph in re.split(r"\n\s*\n", text):
            for part in _short_parts(paragraph.strip()):
                if current and len(current) + len(part) > CHUNK_SIZE:
                    chunks.append((page, current))
                    current = ""
                current = f"{current}\n\n{part}" if current else part
        if current:
            chunks.append((page, current))
    return chunks


def _short_parts(paragraph: str):
    while len(paragraph) > CHUNK_SIZE:
        window = paragraph[:CHUNK_SIZE]
        cut = max(window.rfind(mark) for mark in (". ", "؟ ", "! ", ".\n", "\n"))
        cut = cut + 1 if cut > CHUNK_SIZE // 2 else (window.rfind(" ") if " " in window else CHUNK_SIZE)
        yield paragraph[:cut].strip()
        paragraph = paragraph[cut:].strip()
    if paragraph:
        yield paragraph
