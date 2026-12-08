"""Turn almost any study file into text, offline.

Each reader returns a list of Section(page, text). "page" is a real page for
PDFs, a slide for presentations, a sheet for spreadsheets, a chapter for
EPUBs and a numbered section for long Word files.
"""
from __future__ import annotations

import csv
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from xml.etree import ElementTree as ET


@dataclass
class Section:
    page: int | None
    text: str


class UnsupportedFile(ValueError):
    pass


def clean(text: str) -> str:
    text = text.replace("\x00", " ").replace("\u00ad", "")
    text = re.sub(r"-\n(?=[a-z])", "", text)        # join hyphenated line breaks
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def _group(lines: list[str], per: int = 40) -> list[Section]:
    lines = [ln for ln in lines if ln.strip()]
    return [Section(n + 1, clean("\n".join(lines[i:i + per]))) for n, i in enumerate(range(0, len(lines), per))]


def decode_text(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


# --------------------------------------------------------------------- OCR
class OCR:
    """Offline OCR. RapidOCR (bundled, English) by default; Tesseract with
    Hindi+English when it is installed and Hindi OCR is switched on."""

    def __init__(self, hindi: bool = False):
        self.hindi = hindi
        self._rapid = None
        self.tesseract = find_tesseract()

    @property
    def engine(self) -> str:
        return "tesseract" if (self.hindi and self.tesseract) else "rapidocr"

    def image(self, img) -> str:
        """img: a PIL image."""
        if self.engine == "tesseract":
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "page.png"
                img.convert("RGB").save(p)
                out = subprocess.run([self.tesseract, str(p), "stdout", "-l", "hin+eng"],
                                     capture_output=True, timeout=300, **_no_window())
                return out.stdout.decode("utf-8", errors="replace")
        import numpy as np

        if self._rapid is None:
            from rapidocr import RapidOCR
            self._rapid = RapidOCR()
        result = self._rapid(np.array(img.convert("RGB")))
        return "\n".join(result.txts or ()) if result is not None else ""


def find_tesseract() -> str | None:
    found = shutil.which("tesseract")
    for cand in (r"C:\Program Files\Tesseract-OCR\tesseract.exe", "/opt/homebrew/bin/tesseract",
                 "/usr/local/bin/tesseract"):
        if not found and Path(cand).exists():
            found = cand
    return found


def find_soffice() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    for cand in (r"C:\Program Files\LibreOffice\program\soffice.exe",
                 "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if not found and Path(cand).exists():
            found = cand
    return found


def _no_window() -> dict:
    return {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # CREATE_NO_WINDOW


def _soffice_convert(path: Path, fmt: str, tmp: str) -> Path:
    soffice = find_soffice()
    if not soffice:
        raise UnsupportedFile(f"Old {path.suffix} files need the free LibreOffice app installed, "
                              f"or re-save the file as {'.docx' if path.suffix == '.doc' else 'a newer format'}.")
    subprocess.run([soffice, "--headless", "--convert-to", fmt, "--outdir", tmp, str(path)],
                   capture_output=True, timeout=300, check=False, **_no_window())
    out = next(Path(tmp).glob(f"{path.stem}.*"), None)
    if not out:
        raise UnsupportedFile("LibreOffice could not convert this file.")
    return out


# --------------------------------------------------------------- readers
def read_pdf(path: Path, ocr: OCR | None, progress: Callable | None = None) -> list[Section]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:  # noqa: BLE001
            raise UnsupportedFile("PDF is password protected") from exc
    sections, need_ocr = [], []
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = clean(page.extract_text() or "")
        except Exception:  # noqa: BLE001 - a bad page should not stop the file
            text = ""
        if len(text) >= 40:
            sections.append(Section(i, text))
        else:
            need_ocr.append(i)
    if need_ocr and ocr:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(str(path))
        for n, i in enumerate(need_ocr):
            if progress:
                progress(f"Reading scanned page {i} of {path.name} (OCR)")
            img = pdf[i - 1].render(scale=2).to_pil()
            text = clean(ocr.image(img))
            if text:
                sections.append(Section(i, text))
        pdf.close()
        sections.sort(key=lambda s: s.page)
    return sections


def read_docx(path: Path) -> list[Section]:
    import docx

    document = docx.Document(str(path))
    lines = []
    for p in document.paragraphs:
        style = (p.style.name if p.style is not None else "") or ""
        is_heading = style.startswith(("Heading", "Title")) and p.text.strip()
        lines.append(f"# {p.text.strip()}" if is_heading else p.text)
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                lines.append(" | ".join(cells))
    return _group(lines)


def read_doc(path: Path) -> list[Section]:
    if find_soffice():
        with tempfile.TemporaryDirectory() as tmp:
            out = _soffice_convert(path, "txt:Text (encoded):UTF8", tmp)
            return _group(decode_text(out.read_bytes()).splitlines())
    # Fallback without LibreOffice: pull readable text runs out of the binary file.
    raw = path.read_bytes()
    runs = re.findall(rb"(?:[\x20-\x7e\r\n\t]\x00){12,}", raw)
    text = "\n".join(r.decode("utf-16-le", errors="ignore") for r in runs)
    if len(text) < 200:
        text = "\n".join(r.decode("cp1252") for r in re.findall(rb"[\x20-\x7e\r\n\t]{20,}", raw))
    if not text.strip():
        raise UnsupportedFile("Could not read this old .doc file. Open it in Word and save as .docx.")
    return _group(text.replace("\r", "\n").splitlines())


def read_rtf(path: Path) -> list[Section]:
    from striprtf.striprtf import rtf_to_text

    return _group(rtf_to_text(decode_text(path.read_bytes()), errors="ignore").splitlines())


def read_text(path: Path) -> list[Section]:
    return _group(decode_text(path.read_bytes()).splitlines(), per=60)


class _HTMLText(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "td", "th"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "head"):
            self._skip += 1
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n# ")
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "head") and self._skip:
            self._skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _HTMLText()
    p.feed(html)
    return "".join(p.parts)


def read_html(path: Path) -> list[Section]:
    return _group(html_to_text(decode_text(path.read_bytes())).splitlines())


def read_epub(path: Path) -> list[Section]:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        order = []
        try:  # follow the reading order (spine) from the OPF file
            container = ET.fromstring(z.read("META-INF/container.xml"))
            opf_path = container.find(".//{*}rootfile").get("full-path")
            opf = ET.fromstring(z.read(opf_path))
            base = opf_path.rsplit("/", 1)[0] + "/" if "/" in opf_path else ""
            manifest = {i.get("id"): base + i.get("href") for i in opf.iter() if i.tag.endswith("item")}
            order = [manifest[r.get("idref")] for r in opf.iter() if r.tag.endswith("itemref")
                     if r.get("idref") in manifest]
        except (KeyError, ET.ParseError, AttributeError):
            pass
        if not order:
            order = sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm")))
        sections = []
        for href in order:
            href = href.split("#")[0]
            if href in names:
                text = clean(html_to_text(decode_text(z.read(href))))
                if len(text) > 30:
                    sections.append(Section(len(sections) + 1, text))
        return sections


def _xml_texts(xml: bytes, tag_suffix: str) -> list[str]:
    root = ET.fromstring(xml)
    return [el.text for el in root.iter() if el.tag.endswith(tag_suffix) and el.text]


def read_pptx(path: Path) -> list[Section]:
    with zipfile.ZipFile(path) as z:
        slides = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                        key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))
        sections = []
        for n, name in enumerate(slides, start=1):
            texts = _xml_texts(z.read(name), "}t")
            text = "\n".join([f"# {texts[0]}"] + texts[1:]) if texts else ""
            notes = f"ppt/notesSlides/notesSlide{n}.xml"
            if notes in z.namelist():
                text += "\n" + "\n".join(_xml_texts(z.read(notes), "}t"))
            if text.strip():
                sections.append(Section(n, clean(text)))
        return sections


def read_odf(path: Path) -> list[Section]:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("content.xml"))
    lines = []
    for el in root.iter():
        if el.tag.endswith("}h"):
            lines.append("# " + "".join(el.itertext()))
        elif el.tag.endswith("}p"):
            lines.append("".join(el.itertext()))
    return _group(lines)


def read_xlsx(path: Path) -> list[Section]:
    import openpyxl

    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    sections = []
    for n, ws in enumerate(wb.worksheets, start=1):
        rows = []
        for row in ws.iter_rows(values_only=True):
            cells = [str(c) for c in row if c not in (None, "")]
            if cells:
                rows.append(" | ".join(cells))
            if len(rows) >= 5000:
                break
        if rows:
            sections.extend(Section(n, clean(f"Sheet: {ws.title}\n" + "\n".join(rows[i:i + 60])))
                            for i in range(0, len(rows), 60))
    wb.close()
    return sections


def read_csv(path: Path) -> list[Section]:
    text = decode_text(path.read_bytes())
    dialect = csv.excel_tab if path.suffix.lower() == ".tsv" else csv.excel
    rows = [" | ".join(c for c in row if c.strip()) for row in csv.reader(io.StringIO(text), dialect)]
    return _group(rows, per=60)


def read_image(path: Path, ocr: OCR | None) -> list[Section]:
    if not ocr:
        raise UnsupportedFile("Images need OCR. Turn on 'Read scanned pages and images (OCR)' in Settings.")
    from PIL import Image

    with Image.open(path) as img:
        text = clean(ocr.image(img))
    return [Section(1, text)] if text else []


def read_legacy_office(path: Path, ocr: OCR | None) -> list[Section]:
    target = {".ppt": "pptx", ".xls": "xlsx"}[path.suffix.lower()]
    with tempfile.TemporaryDirectory() as tmp:
        out = _soffice_convert(path, target, tmp)
        return read_pptx(out) if target == "pptx" else read_xlsx(out)


IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif"}
TEXT_TYPES = {".txt", ".text", ".md", ".markdown", ".log", ".json", ".xml", ".srt"}

READERS: dict[str, Callable] = {
    ".pdf": read_pdf,
    ".docx": read_docx, ".docm": read_docx, ".dotx": read_docx,
    ".doc": read_doc,
    ".rtf": read_rtf,
    ".odt": read_odf, ".odp": read_odf, ".ods": read_odf,
    ".html": read_html, ".htm": read_html, ".xhtml": read_html, ".mht": read_html,
    ".epub": read_epub,
    ".pptx": read_pptx,
    ".xlsx": read_xlsx, ".xlsm": read_xlsx,
    ".csv": read_csv, ".tsv": read_csv,
    ".ppt": read_legacy_office, ".xls": read_legacy_office,
    **{ext: read_text for ext in TEXT_TYPES},
    **{ext: read_image for ext in IMAGE_TYPES},
}
NEEDS_OCR_ARG = {read_pdf, read_image, read_legacy_office}

SUPPORTED = set(READERS)


def extract(path: Path, ocr: OCR | None = None, progress: Callable | None = None) -> list[Section]:
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        raise UnsupportedFile(f"{path.suffix or 'This'} files are not supported yet.")
    if reader is read_pdf:
        return read_pdf(path, ocr, progress)
    if reader in NEEDS_OCR_ARG:
        return reader(path, ocr)
    return reader(path)
