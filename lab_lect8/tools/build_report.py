"""Chuyển báo cáo Markdown sang PDF A4 với font Unicode và bảng có ngắt dòng.

Cài requirements-report.txt trước khi chạy. Có thể dùng --font-dir để chọn
thư mục Arial hoặc DejaVu Sans trên hệ điều hành khác.
"""

import argparse
import re
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent.parent


def register_fonts(directory: Path | None) -> None:
    candidates = (
        [directory]
        if directory
        else [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")]
    )
    for folder in candidates:
        for regular, bold in (
            ("arial.ttf", "arialbd.ttf"),
            ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ):
            if (folder / regular).is_file() and (folder / bold).is_file():
                pdfmetrics.registerFont(TTFont("Lab", str(folder / regular)))
                pdfmetrics.registerFont(TTFont("LabBold", str(folder / bold)))
                pdfmetrics.registerFontFamily(
                    "Lab",
                    normal="Lab",
                    bold="LabBold",
                    italic="Lab",
                    boldItalic="LabBold",
                )
                return
    raise RuntimeError("Arial/DejaVu Sans not found; supply --font-dir")


def inline(text: str) -> str:
    text = escape(text)
    text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return text.replace("`", "")


def build(source: Path, output: Path, font_dir: Path | None = None) -> None:
    register_fonts(font_dir)
    styles = getSampleStyleSheet()
    for name in styles.byName:
        styles[name].fontName = "Lab"
    styles["Normal"].fontSize = 10
    styles["Normal"].leading = 15
    styles["Normal"].spaceAfter = 7
    for name, size in (
        ("Title", 23),
        ("Heading1", 17),
        ("Heading2", 13),
        ("Heading3", 11),
    ):
        styles[name].fontName = "LabBold"
        styles[name].fontSize = size
        styles[name].leading = size * 1.3
        styles[name].textColor = colors.HexColor("#18334f")
        styles[name].keepWithNext = True
    styles.add(
        ParagraphStyle(
            "CodeLab",
            parent=styles["Normal"],
            fontName="Courier",
            fontSize=8.2,
            leading=12,
            backColor=colors.HexColor("#f0f4f8"),
            borderPadding=7,
            splitLongWords=True,
            alignment=TA_LEFT,
        )
    )
    styles.add(
        ParagraphStyle(
            "CellLab", parent=styles["Normal"], fontSize=8.3, leading=12, spaceAfter=0
        )
    )
    story, lines = [], source.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.startswith("```"):
            code = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code.append(escape(lines[index]).replace(" ", "&#160;"))
                index += 1
            story.append(Paragraph("<br/>".join(code), styles["CodeLab"]))
            story.append(Spacer(1, 4 * mm))
        elif line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                row = [
                    cell.strip() for cell in lines[index].strip().strip("|").split("|")
                ]
                if not all(re.fullmatch(r"[:\- ]+", cell) for cell in row):
                    rows.append(
                        [Paragraph(inline(cell), styles["CellLab"]) for cell in row]
                    )
                index += 1
            columns = len(rows[0])
            table = Table(
                rows,
                colWidths=[
                    170 * mm * fraction
                    for fraction in (
                        {2: [0.35, 0.65], 3: [0.30, 0.14, 0.56]}.get(
                            columns, [1 / columns] * columns
                        )
                    )
                ],
                repeatRows=1,
                hAlign="LEFT",
            )
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2eaf2")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#bcc8d5")),
                        ("TOPPADDING", (0, 0), (-1, -1), 7),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                    ]
                )
            )
            story.extend([KeepTogether([table]), Spacer(1, 4 * mm)])
            continue
        elif line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            style = "Title" if level == 1 else f"Heading{min(level - 1, 3)}"
            story.append(Paragraph(inline(line[level:].strip()), styles[style]))
            if level == 1:
                story.append(
                    HRFlowable(
                        width="100%", thickness=1, color=colors.HexColor("#347e9a")
                    )
                )
                story.append(Spacer(1, 4 * mm))
        else:
            paragraph = [line]
            while (
                index + 1 < len(lines)
                and lines[index + 1].strip()
                and not lines[index + 1].startswith(("#", "|", "```", "- "))
            ):
                index += 1
                paragraph.append(lines[index].strip())
            text = " ".join(paragraph)
            if text.startswith("- "):
                text = "• " + text[2:]
            story.append(Paragraph(inline(text), styles["Normal"]))
        index += 1
    output.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title="Lab 8 - Gossip and Quorum Simulator",
        author="Lab HTPT",
        pageCompression=1,
    )

    def footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Lab", 8)
        canvas.setFillColor(colors.HexColor("#52677b"))
        canvas.drawString(
            20 * mm, 12 * mm, "HTPT | Lab 8 - Gossip and Quorum Simulator"
        )
        canvas.drawRightString(190 * mm, 12 * mm, str(doc.page))
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    print(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "docs/design-report.md")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "output/pdf/lab8-design-report.pdf"
    )
    parser.add_argument("--font-dir", type=Path)
    args = parser.parse_args()
    build(args.source, args.output, args.font_dir)


if __name__ == "__main__":
    main()
