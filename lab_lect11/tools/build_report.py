"""Tạo báo cáo PDF từ Markdown và kết quả kiểm chứng đúng hash source."""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path

from common import ROOT, configure_utf8, source_hashes, write_json
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Flowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def register_fonts(directory):
    roots = (
        [directory]
        if directory
        else [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")]
    )
    for root in roots:
        for regular, bold in [
            ("arial.ttf", "arialbd.ttf"),
            ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ]:
            if (root / regular).is_file() and (root / bold).is_file():
                pdfmetrics.registerFont(TTFont("Lab", str(root / regular)))
                pdfmetrics.registerFont(TTFont("LabBold", str(root / bold)))
                pdfmetrics.registerFontFamily(
                    "Lab",
                    normal="Lab",
                    bold="LabBold",
                    italic="Lab",
                    boldItalic="LabBold",
                )
                return
    raise RuntimeError("Arial/DejaVu Sans missing; pass --font-dir")


def inline(text):
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"`([^`]+)`", r"\1", text)


class StateDiagram(Flowable):
    def __init__(self):
        super().__init__()
        self.width, self.height = 510, 112

    def draw(self):
        canvas = self.canv
        canvas.setStrokeColor(colors.HexColor("#3e668b"))
        for label, x, y in [
            ("CREATED", 5, 70),
            ("PAID", 190, 70),
            ("SHIPPED", 375, 70),
            ("CANCELLED", 5, 5),
        ]:
            canvas.setFillColor(colors.HexColor("#edf4fa"))
            canvas.roundRect(x, y, 125, 30, 5, fill=1)
            canvas.setFillColor(colors.HexColor("#193651"))
            canvas.setFont("LabBold", 10)
            canvas.drawCentredString(x + 62.5, y + 10, label)
        canvas.setFont("Lab", 9)
        for start, end, label in [(130, 190, "Pay"), (315, 375, "Ship")]:
            canvas.line(start, 85, end, 85)
            canvas.line(end, 85, end - 5, 88)
            canvas.line(end, 85, end - 5, 82)
            canvas.drawCentredString((start + end) / 2, 91, label)
        canvas.line(67, 70, 67, 35)
        canvas.line(67, 35, 64, 40)
        canvas.line(67, 35, 70, 40)
        canvas.drawString(76, 50, "Cancel")


def main():
    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font-dir", type=Path)
    args = parser.parse_args()
    evidence = json.loads((ROOT / "docs/verification.json").read_text(encoding="utf-8"))
    hashes = source_hashes()
    if not evidence.get("passed") or evidence["source_hashes"] != hashes:
        raise RuntimeError("Run tools/verify.py for current source before building PDF")
    register_fonts(args.font_dir)
    body = ParagraphStyle(
        "body", fontName="Lab", fontSize=10.2, leading=14.8, spaceAfter=7
    )
    title = ParagraphStyle(
        "title",
        parent=body,
        fontName="LabBold",
        fontSize=18,
        leading=23,
        alignment=TA_CENTER,
        spaceAfter=16,
    )
    heading = ParagraphStyle(
        "heading",
        parent=body,
        fontName="LabBold",
        fontSize=12.5,
        leading=18,
        spaceBefore=11,
        spaceAfter=8,
        keepWithNext=True,
    )
    cell = ParagraphStyle("cell", parent=body, fontSize=8.6, leading=11.5, spaceAfter=0)
    code = ParagraphStyle(
        "code",
        parent=body,
        fontSize=8.1,
        leading=12,
        spaceAfter=4,
        textColor=colors.HexColor("#193651"),
    )
    story = []
    lines = (ROOT / "docs/design-report.md").read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
        elif line.startswith("```"):
            index += 1
            while index < len(lines) and not lines[index].startswith("```"):
                story.append(Paragraph(html.escape(lines[index]), code))
                index += 1
            index += 1
        elif line.startswith("# "):
            story.append(Paragraph(inline(line[2:]), title))
            index += 1
        elif line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), heading))
            if line.startswith("## 4."):
                story.append(StateDiagram())
            index += 1
        elif line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].startswith("|"):
                parts = [part.strip() for part in lines[index].strip("|").split("|")]
                if not all(re.fullmatch(r"[: -]+", part) for part in parts):
                    rows.append([Paragraph(inline(part), cell) for part in parts])
                index += 1
            widths = (
                [142, 55, 318] if "Tỷ trọng" in rows[0][1].text else [158, 118, 239]
            )
            table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e4eef7")),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#bdccda")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 7),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.extend([table, Spacer(1, 8)])
        else:
            paragraph = []
            while (
                index < len(lines)
                and lines[index].strip()
                and not lines[index].startswith(("#", "|", "```"))
            ):
                paragraph.append(lines[index].strip())
                index += 1
            story.append(Paragraph(inline(" ".join(paragraph)), body))
    story.append(Paragraph("Kết quả kiểm chứng của phiên bản bàn giao", heading))
    text = f"Thời điểm: {evidence['verified_at']}. Python {evidence['python']}. {evidence['checks']['tests']['total']} tests đạt; demo mặc định {evidence['checks']['default_demo']['nonempty_lines']} dòng và slide39 đạt; cleanup, OpenAPI 3.0.3, lint, format, cú pháp và dependency đều đạt. Bằng chứng cùng SHA-256 source: docs/verification.json."
    story.append(Paragraph(inline(text), body))

    def footer(canvas, document):
        canvas.setFont("Lab", 8)
        canvas.setFillColor(colors.HexColor("#536779"))
        canvas.drawString(40, 24, "PTIT | Lect11 - REST, HATEOAS, JWT & OpenAPI 3.0")
        canvas.drawRightString(A4[0] - 40, 24, f"Trang {document.page}")

    output = ROOT / "output/pdf/lab11-design-report.pdf"
    output.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=38,
        bottomMargin=42,
        title="Lab 11 - RESTful Order Management Service",
        author="Lab 11",
    )
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    write_json(
        ROOT / "docs/report-verification.json",
        {
            "source_hashes": hashes,
            "pdf_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "tests": evidence["checks"]["tests"]["total"],
            "verified_at": evidence["verified_at"],
        },
    )
    print(output)


if __name__ == "__main__":
    main()
