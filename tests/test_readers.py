"""Every supported file type is read offline; unsupported ones are skipped with a reason."""
import zipfile

import pytest

from civilsprep.ingest import find_documents
from civilsprep.readers import OCR, UnsupportedFile, extract

FACT = "Article 21 protects life and personal liberty"


def _zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "study"
    d.mkdir()
    (d / "notes.txt").write_text(FACT, encoding="utf-8")
    (d / "notes.md").write_text(f"# Polity\n\n- {FACT}", encoding="utf-8")
    (d / "page.html").write_text(f"<html><head><style>x{{}}</style></head><body><p>{FACT}</p>"
                                 "<script>alert(1)</script></body></html>", encoding="utf-8")
    (d / "notes.rtf").write_text(r"{\rtf1\ansi " + FACT + r"\par}", encoding="utf-8")
    (d / "table.csv").write_text(f"topic,fact\nPolity,{FACT}\n", encoding="utf-8")

    import docx
    doc = docx.Document()
    doc.add_paragraph(FACT)
    doc.save(d / "notes.docx")

    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.append(["Polity", FACT])
    wb.save(d / "sheet.xlsx")

    from pptx import Presentation
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Fundamental Rights"
    slide.placeholders[1].text = FACT
    prs.save(d / "slides.pptx")

    _zip(d / "notes.odt", {"content.xml":
         '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
         'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:text>'
         f'<text:p>{FACT}</text:p></office:text></office:body></office:document-content>'})
    _zip(d / "book.epub", {
        "META-INF/container.xml": '<container><rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>',
        "OEBPS/c.opf": '<package><manifest><item id="c1" href="ch1.xhtml"/></manifest>'
                       '<spine><itemref idref="c1"/></spine></package>',
        "OEBPS/ch1.xhtml": f"<html><body><h1>Chapter 1</h1><p>{FACT}</p></body></html>",
    })

    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1100, 160), "white")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 40)
    except OSError:
        font = ImageFont.load_default()
    ImageDraw.Draw(img).text((20, 50), FACT, fill="black", font=font)
    img.save(d / "scan.png")
    img.save(d / "scanned.pdf")  # an image-only PDF, like a phone scan

    (d / "song.mp3").write_bytes(b"\x00\x01")
    (d / "~$lock.docx").write_text("ignore")
    return d


def test_every_type_reads(folder):
    files, skipped = find_documents(folder)
    names = {p.name for p in files}
    assert "song.mp3" in {s["file"] for s in skipped}
    assert "~$lock.docx" not in names
    ocr = OCR()
    for p in files:
        text = " ".join(s.text for s in extract(p, ocr)).lower()
        assert "article 21" in text and "liberty" in text, p.name
        assert "alert" not in text  # scripts are dropped from HTML


def test_images_need_ocr(folder):
    with pytest.raises(UnsupportedFile):
        extract(folder / "scan.png", None)
    assert extract(folder / "scanned.pdf", None) == []  # skipped quietly without OCR


def test_unknown_type(folder):
    with pytest.raises(UnsupportedFile):
        extract(folder / "song.mp3")
