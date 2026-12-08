"""Find study files and cut their text into overlapping chunks."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from .readers import SUPPORTED, OCR, Section, UnsupportedFile, extract  # noqa: F401 (re-exported)

MAX_FILE_MB = 300
IGNORED_DIRS = {".git", "__pycache__", "node_modules", ".venv", "$RECYCLE.BIN"}


@dataclass
class Chunk:
    page: int | None
    order: int
    text: str
    heading: str = ""


_NUMBERED = re.compile(r"^(?:(?:chapter|unit|part|section|lesson)\b|[0-9]{1,2}(?:\.[0-9]{1,2})*[.)]?\s+[A-Z]|[IVX]{1,5}[.)]\s)", re.I)


def heading_of(line: str) -> str | None:
    """Return the heading text if this line looks like a heading."""
    line = line.strip()
    if line.startswith("#"):
        return line.lstrip("#").strip() or None
    if not 3 <= len(line) <= 80 or line.endswith((".", ",", ";", ":")) and not _NUMBERED.match(line):
        return None
    words = [w for w in re.findall(r"[A-Za-z]+", line)]
    if len(words) < 1 or len(words) > 12:
        return None
    if _NUMBERED.match(line) and not line.endswith((".", ",", ";")):
        return line
    if line.isupper() and len(words) >= 2:
        return line.title()
    return None


def file_fingerprint(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def find_documents(folder: Path) -> tuple[list[Path], list[dict]]:
    """Return (files to read, files skipped with a reason)."""
    files, skipped = [], []
    for p in sorted(folder.rglob("*")):
        if any(part in IGNORED_DIRS for part in p.parts) or not p.is_file():
            continue
        if p.name.startswith(("~$", ".")) or p.name.lower() in ("thumbs.db", "desktop.ini"):
            continue  # Office lock files, hidden and system files
        if p.suffix.lower() not in SUPPORTED:
            skipped.append({"file": p.name, "reason": f"{p.suffix or 'No extension'}: file type not supported"})
            continue
        if p.stat().st_size > MAX_FILE_MB * 1024 * 1024:
            skipped.append({"file": p.name, "reason": f"Larger than {MAX_FILE_MB} MB"})
            continue
        files.append(p)
    return files, skipped


_SENTENCE = re.compile(r"(?<=[.!?।])\s+")


def chunk_sections(sections: list[Section], size: int = 1200, overlap: int = 200) -> list[Chunk]:
    """Split text into ~size-character chunks on paragraph/sentence boundaries."""
    chunks: list[Chunk] = []
    heading = ""  # carried across pages until the next heading
    for sec in sections:
        buf, buf_heading = "", heading

        def flush():
            nonlocal buf
            if buf.strip():
                chunks.append(Chunk(sec.page, len(chunks), buf.strip(), buf_heading))
            buf = ""

        for para in re.split(r"\n\s*\n|\n", sec.text):
            para = para.strip()
            if not para:
                continue
            new_heading = heading_of(para)
            if new_heading:
                # A new topic starts: close the current chunk so chunks don't mix topics.
                if len(buf) > size // 4:
                    flush()
                heading = new_heading
                if not buf:
                    buf_heading = heading
                # keep the heading line in the text too, so nothing is lost
            pieces = [para] if len(para) <= size else [s for s in _SENTENCE.split(para) if s.strip()]
            for piece in pieces:
                while len(piece) > size:  # a single very long sentence
                    head, piece = piece[:size], piece[size - overlap:]
                    flush()
                    buf, buf_heading = head, heading
                    flush()
                if buf and len(buf) + len(piece) + 1 > size:
                    tail = buf[-overlap:]
                    tail = tail[tail.find(" ") + 1:] if " " in tail else tail
                    flush()
                    buf, buf_heading = tail + " " + piece, heading
                else:
                    if not buf:
                        buf_heading = heading
                    buf = f"{buf}\n{piece}" if buf else piece
        flush()
    return chunks
