"""Synthetic test corpus builders. All data is generated and contains no
personal or third-party copyrighted content. License: CC0-1.0 / public domain.
"""

from __future__ import annotations

import math
import struct
import wave
import zipfile
from pathlib import Path

from omnifile.models import ConversionRequest, FormatId, OverwritePolicy


def write(path: Path, data: bytes | str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_bytes(data)
    return path


def make_png(
    path: Path, *, size: tuple[int, int] = (32, 24), color=(200, 30, 30)
) -> Path:
    from PIL import Image

    Image.new("RGB", size, color).save(path, format="PNG")
    return path


def make_png_alpha(
    path: Path, *, size: tuple[int, int] = (20, 10), color=(255, 0, 0, 0)
) -> Path:
    from PIL import Image

    Image.new("RGBA", size, color).save(path, format="PNG")
    return path


def make_jpg(
    path: Path, *, size: tuple[int, int] = (32, 24), color=(30, 120, 200)
) -> Path:
    from PIL import Image

    Image.new("RGB", size, color).save(path, format="JPEG", quality=95)
    return path


def make_gif(path: Path, *, frames: int = 3, size: tuple[int, int] = (16, 16)) -> Path:
    from PIL import Image

    images = [Image.new("RGB", size, (i * 70, 20, 180)) for i in range(frames)]
    images[0].save(
        path, format="GIF", save_all=True, append_images=images[1:], duration=80, loop=0
    )
    return path


def make_tiff_multipage(path: Path, *, frames: int = 2, size=(16, 12)) -> Path:
    from PIL import Image

    images = [Image.new("RGB", size, (i * 40, 10, 200)) for i in range(frames)]
    images[0].save(path, format="TIFF", save_all=True, append_images=images[1:])
    return path


def make_wav(
    path: Path,
    *,
    seconds: float = 0.4,
    rate: int = 44100,
    channels: int = 1,
    frequency: float = 440.0,
) -> Path:
    frames = int(seconds * rate)
    samples = bytearray()
    for index in range(frames):
        value = int(12000 * math.sin(2 * math.pi * frequency * index / rate))
        for _ in range(channels):
            samples += struct.pack("<h", value)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(bytes(samples))
    return path


def make_srt(path: Path, *, unicode_text: bool = True) -> Path:
    persian = "سلام دنیا" if unicode_text else "Second cue"
    content = (
        "1\n"
        "00:00:01,000 --> 00:00:03,500\n"
        "Hello world\n"
        "\n"
        "2\n"
        "00:00:04,000 --> 00:00:06,000\n"
        f"{persian}\n"
        "\n"
        "3\n"
        "00:00:07,250 --> 00:00:09,000\n"
        "Third cue with Unicode: café\n"
    )
    return write(path, content)


def make_md(path: Path) -> Path:
    content = (
        "# Sample Document\n\n"
        "Some **bold** text and a [link](https://example.com).\n\n"
        "| Item | Value |\n"
        "| ---- | ----- |\n"
        "| Widgets | 42 |\n\n"
        "- first item\n"
        "- second item\n"
    )
    return write(path, content)


def make_html(path: Path) -> Path:
    content = (
        "<!DOCTYPE html>\n"
        '<html><head><meta charset="utf-8"><title>Synthetic Page</title></head>\n'
        "<body><h1>Quarterly Summary</h1>\n"
        "<p>Revenue grew in the second quarter.</p>\n"
        "<table><tr><th>Item</th><th>Value</th></tr>"
        "<tr><td>Widgets</td><td>42</td></tr></table>\n"
        '<a href="https://example.com">Example</a></body></html>\n'
    )
    return write(path, content)


def make_csv(path: Path) -> Path:
    return write(
        path, "name,age,city\nAli,30,Tehran\nSara,25,Shiraz\nOmid,41,Mashhad\n"
    )


def make_tsv(path: Path) -> Path:
    return write(path, "name\tage\nAli\t30\nSara\t25\n")


def make_txt(path: Path) -> Path:
    return write(path, "Plain text line one.\nPlain text line two.\n")


def make_json_array(path: Path) -> Path:
    return write(path, '[{"name": "Ali", "age": 30}, {"name": "Sara", "age": 25}]\n')


def make_pdf(
    path: Path,
    *,
    pages: int = 2,
    title: str = "Quarterly Report",
    body: str = "Revenue grew in the second quarter.",
) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    document = canvas.Canvas(str(path), pagesize=A4)
    for page in range(1, pages + 1):
        document.setFont("Helvetica-Bold", 18)
        document.drawString(72, 780, f"{title} - page {page}")
        document.setFont("Helvetica", 11)
        document.drawString(72, 750, body)
        document.drawString(72, 730, f"Page {page} of {pages}")
        rows = [["Item", "Value"], ["Widgets", "42"]]
        top = 690
        for row in rows:
            document.drawString(80, top, row[0])
            document.drawString(280, top, row[1])
            top -= 20
        document.line(72, 712, 360, 712)
        document.line(72, 692, 360, 692)
        document.line(72, 672, 360, 672)
        document.showPage()
    document.save()
    return path


def make_two_column_pdf(path: Path) -> Path:
    """Build a one-page PDF with a left and a right text column."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    document = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    document.setFont("Helvetica", 14)
    left = [
        "Left column first line.",
        "Left column second line.",
        "Left column third line.",
    ]
    right = [
        "Right column first line.",
        "Right column second line.",
        "Right column third line.",
    ]
    for index, line in enumerate(left):
        document.drawString(60, height - 80 - index * 24, line)
    for index, line in enumerate(right):
        document.drawString(320, height - 80 - index * 24, line)
    document.showPage()
    document.save()
    return path


def make_docx(path: Path) -> Path:
    from docx import Document

    document = Document()
    document.add_heading("Project Plan", level=1)
    document.add_paragraph("This document describes the synthetic test plan.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Item"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Widgets"
    table.cell(1, 1).text = "42"
    document.save(str(path))
    return path


def make_docx_with_image(path: Path, *, duplicate: bool = False) -> Path:
    import io

    from docx import Document
    from docx.shared import Inches
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (48, 32), (180, 30, 30)).save(buffer, format="PNG")
    buffer.seek(0)
    document = Document()
    document.add_heading("Image Report", level=1)
    document.add_paragraph("Before image.")
    document.add_picture(buffer, width=Inches(1))
    if duplicate:
        buffer.seek(0)
        document.add_picture(buffer, width=Inches(1))
    document.add_paragraph("After image.")
    document.save(str(path))
    return path


def make_scanned_pdf(path: Path) -> Path:
    import io

    from PIL import Image
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    Image.new("RGB", (300, 120), (245, 245, 245)).save(buffer, format="PNG")
    buffer.seek(0)
    document = canvas.Canvas(str(path), pagesize=A4)
    document.drawImage(ImageReader(buffer), 72, 500, 300, 120)
    document.showPage()
    document.save()
    return path


def make_encrypted_pdf(path: Path) -> Path:
    from reportlab.lib.pdfencrypt import StandardEncryption
    from reportlab.pdfgen import canvas

    encryption = StandardEncryption("userpass", ownerPassword="ownerpass", canPrint=0)
    document = canvas.Canvas(str(path), encrypt=encryption)
    document.drawString(72, 750, "Protected text")
    document.showPage()
    document.save()
    return path


def make_xlsx(path: Path) -> Path:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["Region", "Units"])
    sheet.append(["North", 10])
    sheet.append(["South", 25])
    notes = workbook.create_sheet("Notes")
    notes.append(["Note"])
    notes.append(["Synthetic workbook"])
    workbook.save(str(path))
    return path


def make_pptx(path: Path) -> Path:
    from pptx import Presentation
    from pptx.util import Inches

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "Synthetic Deck"
    slide.placeholders[1].text = "First bullet point\nSecond bullet point"
    slide2 = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide2.shapes.title.text = "Second Slide"
    slide2.placeholders[1].text = "Closing content"
    box = slide2.shapes.add_textbox(Inches(1), Inches(4), Inches(3), Inches(1))
    box.text_frame.text = "Text box content"
    presentation.save(str(path))
    return path


def make_zip(path: Path, files: dict[str, bytes | str]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            payload = data.encode("utf-8") if isinstance(data, str) else data
            archive.writestr(name, payload)
    return path


def make_corpus(directory: Path) -> dict[str, Path]:
    """Generate the synthetic corpus and return a name -> path mapping."""
    directory.mkdir(parents=True, exist_ok=True)
    items: dict[str, Path] = {}
    items["pdf_text"] = make_pdf(directory / "report.pdf")
    items["docx"] = make_docx(directory / "plan.docx")
    items["xlsx"] = make_xlsx(directory / "sales.xlsx")
    items["pptx"] = make_pptx(directory / "deck.pptx")
    items["html"] = make_html(directory / "page.html")
    items["md"] = make_md(directory / "notes.md")
    items["csv"] = make_csv(directory / "people.csv")
    items["tsv"] = make_tsv(directory / "people.tsv")
    items["txt"] = make_txt(directory / "plain.txt")
    items["json_array"] = make_json_array(directory / "people.json")
    items["png"] = make_png(directory / "red.png")
    items["png_alpha"] = make_png_alpha(directory / "alpha.png")
    items["jpg"] = make_jpg(directory / "blue.jpg")
    items["gif"] = make_gif(directory / "anim.gif")
    items["tiff_multipage"] = make_tiff_multipage(directory / "pages.tiff")
    items["wav"] = make_wav(directory / "tone.wav")
    items["srt"] = make_srt(directory / "subs.srt")
    items["zip"] = make_zip(
        directory / "bundle.zip",
        {"a.txt": "alpha\n", "nested/b.txt": "beta\n", "unicode-فارسی.txt": "gamma\n"},
    )
    (directory / "README.md").write_text(
        "# OmniFile synthetic test corpus\n\n"
        "All files here are generated by `tests/generate_corpus.py`.\n"
        "They contain no personal data and are released under CC0-1.0.\n",
        encoding="utf-8",
    )
    return items


def request(
    source: str | Path,
    target: str | FormatId,
    output: str | Path | None = None,
    *,
    allow_lossy: bool = False,
    overwrite: OverwritePolicy = OverwritePolicy.ERROR,
    options: dict | None = None,
    profile: str | None = None,
) -> ConversionRequest:
    return ConversionRequest(
        input=str(source),
        target=FormatId(target) if isinstance(target, str) else target,
        output=str(output) if output is not None else None,
        options=options or {},
        overwrite=overwrite,
        allow_lossy=allow_lossy,
        profile=profile,
    )


def make_text_scan_pdf(
    path: Path,
    *,
    text: str = (
        "OmniFile OCR test. The quick brown fox jumps over the lazy dog. Invoice 12345."
    ),
) -> Path:
    """Build an image-only PDF page that contains one line of clear text."""
    import io

    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    image = Image.new("RGB", (2200, 500), "white")
    draw = ImageDraw.Draw(image)
    draw.text((60, 150), text, fill="black", font=ImageFont.load_default(size=56))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    document = canvas.Canvas(str(path), pagesize=A4)
    document.drawImage(ImageReader(buffer), 72, 500, 550, 125)
    document.showPage()
    document.save()
    return path


def make_epub(path: Path, *, title: str = "Sample Book") -> Path:
    """Build a minimal valid EPUB 3 file with one chapter."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED
        )
        archive.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" '
            'xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        archive.writestr(
            "OEBPS/content.opf",
            '<?xml version="1.0" encoding="utf-8"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
            f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:uuid:1</dc:identifier>'
            f"<dc:title>{title}</dc:title><dc:language>en</dc:language></metadata>"
            '<manifest><item id="c1" href="chapter.xhtml" media-type="application/xhtml+xml"/></manifest>'
            '<spine><itemref idref="c1"/></spine></package>',
        )
        archive.writestr(
            "OEBPS/chapter.xhtml",
            '<?xml version="1.0" encoding="utf-8"?>'
            '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Chapter</title></head>'
            f"<body><h1>{title}</h1><p>Chapter one text for conversion.</p></body></html>",
        )
    return path
