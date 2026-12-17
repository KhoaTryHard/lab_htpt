"""Tạo PDF A4 có font tiếng Việt từ báo cáo Markdown và bằng chứng đã kiểm chứng."""

import argparse
import json
import re
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from support import ROOT, require_verified


def fonts(directory):
    folders = (
        [directory]
        if directory
        else [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")]
    )
    for folder in folders:
        for regular, bold in (
            ("arial.ttf", "arialbd.ttf"),
            ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ):
            if (folder / regular).is_file() and (folder / bold).is_file():
                pdfmetrics.registerFont(TTFont("Lab12", str(folder / regular)))
                pdfmetrics.registerFont(TTFont("Lab12Bold", str(folder / bold)))
                pdfmetrics.registerFontFamily(
                    "Lab12",
                    normal="Lab12",
                    bold="Lab12Bold",
                    italic="Lab12",
                    boldItalic="Lab12Bold",
                )
                return
    raise RuntimeError("Arial/DejaVu Sans not found; supply --font-dir")


def inline(text):
    return re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", escape(text).replace("`", ""))


def build(output, font_dir=None):
    evidence = require_verified()
    fonts(font_dir)
    styles = getSampleStyleSheet()
    for style in styles.byName.values():
        style.fontName = "Lab12"
    styles["Normal"].fontSize = 10
    styles["Normal"].leading = 14.5
    styles["Normal"].spaceAfter = 7
    for name, size in (("Title", 23), ("Heading1", 15), ("Heading2", 12)):
        styles[name].fontName = "Lab12Bold"
        styles[name].fontSize = size
        styles[name].leading = size * 1.25
        styles[name].textColor = colors.HexColor("#173b51")
        styles[name].spaceBefore = 10
        styles[name].spaceAfter = 8
        styles[name].keepWithNext = True
    styles.add(
        ParagraphStyle(
            "Cell12", parent=styles["Normal"], fontSize=8.6, leading=12, spaceAfter=0
        )
    )
    styles.add(
        ParagraphStyle(
            "Trace12",
            parent=styles["Normal"],
            fontSize=8.0,
            leading=11.5,
            backColor=colors.HexColor("#eef3f7"),
            borderPadding=5,
            spaceAfter=8,
            splitLongWords=True,
        )
    )
    story = []
    lines = (ROOT / "docs/design-report.md").read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if line == "---":
            story.append(PageBreak())
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [
                    cell.strip() for cell in lines[i].strip().strip("|").split("|")
                ]
                if not all(re.fullmatch(r"[:\- ]+", cell) for cell in cells):
                    rows.append(
                        [Paragraph(inline(cell), styles["Cell12"]) for cell in cells]
                    )
                i += 1
            fractions = [0.25, 0.10, 0.65] if len(rows[0]) == 3 else [0.24, 0.76]
            # Bảng rubric có cột điểm hẹp; bảng RPC cần cột đầu vào rộng hơn.
            if len(rows[0]) == 3 and "RPC" in rows[0][0].text:
                fractions = [0.20, 0.29, 0.51]
            table = Table(
                rows,
                colWidths=[170 * mm * f for f in fractions],
                repeatRows=1,
                hAlign="LEFT",
            )
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfeaf1")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#b8cbd7")),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.extend([table, Spacer(1, 4 * mm)])
            continue
        elif line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            name = "Title" if level == 1 else "Heading1" if level == 2 else "Heading2"
            story.append(Paragraph(inline(line[level:].strip()), styles[name]))
            if level == 1:
                story.extend(
                    [
                        HRFlowable(
                            width="100%",
                            thickness=1.2,
                            color=colors.HexColor("#168b91"),
                        ),
                        Spacer(1, 4 * mm),
                    ]
                )
        else:
            paragraph = [line]
            while (
                i + 1 < len(lines)
                and lines[i + 1].strip()
                and not lines[i + 1].startswith(("#", "|", "- ", "---"))
            ):
                i += 1
                paragraph.append(lines[i].strip())
            text = " ".join(paragraph)
            if text.startswith("- "):
                text = "• " + text[2:]
            story.append(Paragraph(inline(text), styles["Normal"]))
        i += 1
    story.append(PageBreak())
    story.append(Paragraph("Phụ lục - Bằng chứng thực thi", styles["Heading1"]))
    story.append(
        Paragraph(
            inline(
                f"Python {evidence['python']}; {evidence['test_count']} tests đạt. "
                f"Kiểm chứng UTC: {evidence['verified_at_utc']}. "
                "Demo TCP và cleanup đều đạt; source được gắn SHA-256."
            ),
            styles["Normal"],
        )
    )
    sample = (ROOT / "docs/evidence/demo/console.txt").read_text(encoding="utf-8")
    for line in sample.splitlines():
        if line.startswith("[EVIDENCE]"):
            line = "[EVIDENCE] docs/evidence/demo/summary.json (bản sao bằng chứng kèm bộ nộp)"
        story.append(Paragraph(escape(line), styles["Trace12"]))
    summary = json.loads(
        (ROOT / "docs/evidence/demo/summary.json").read_text(encoding="utf-8")
    )
    story.append(
        Paragraph(
            "SHA-256 file đã đọc lại: " + summary["scenarios"][0]["file_sha256"],
            styles["Normal"],
        )
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=16 * mm,
        bottomMargin=19 * mm,
        title="Lab 12 - Distributed File System Simulator",
        author="Lab HTPT",
    )

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Lab12", 8)
        canvas.setFillColor(colors.HexColor("#526875"))
        canvas.drawString(
            20 * mm, 11 * mm, "INT1405 | Lab 12 - Distributed File Systems"
        )
        canvas.drawRightString(190 * mm, 11 * mm, str(doc.page))
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "output/pdf/lab12-design-report.pdf"
    )
    parser.add_argument("--font-dir", type=Path)
    options = parser.parse_args()
    build(options.output, options.font_dir)
