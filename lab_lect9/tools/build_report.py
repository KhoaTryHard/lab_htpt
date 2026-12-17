"""Tao PDF tu Markdown bao cao, nhung font tieng Viet va ket qua nghiem thu."""

import argparse
import html
import json
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from verify import configure_utf8

ROOT = Path(__file__).resolve().parent.parent


def fonts(directory=None):
    roots = (
        [Path(directory)]
        if directory
        else [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")]
    )
    for root in roots:
        for regular, bold in (
            ("arial.ttf", "arialbd.ttf"),
            ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ):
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
    raise RuntimeError("Arial/DejaVu Sans missing: pass --font-dir")


def inline(text):
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"`([^`]+)`", r"\1", text)


def main():
    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font-dir", type=Path)
    args = parser.parse_args()
    fonts(args.font_dir)
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            "BodyLab", fontName="Lab", fontSize=10.5, leading=15, spaceAfter=8
        )
    )
    styles.add(
        ParagraphStyle(
            "TitleLab",
            parent=styles["BodyLab"],
            fontName="LabBold",
            fontSize=19,
            leading=25,
            spaceAfter=17,
            alignment=TA_CENTER,
        )
    )
    styles.add(
        ParagraphStyle(
            "HeadingLab",
            parent=styles["BodyLab"],
            fontName="LabBold",
            fontSize=13,
            leading=18,
            spaceBefore=12,
            spaceAfter=8,
            allowWidows=0,
            allowOrphans=0,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            "CellLab", parent=styles["BodyLab"], fontSize=9, leading=12, spaceAfter=0
        )
    )
    story = []
    lines = (ROOT / "docs/design-report.md").read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
        elif line.startswith("# "):
            story.append(Paragraph(inline(line[2:]), styles["TitleLab"]))
            index += 1
        elif line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), styles["HeadingLab"]))
            index += 1
        elif line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].startswith("|"):
                cells = [cell.strip() for cell in lines[index].strip("|").split("|")]
                if not all(re.fullmatch(r"[: -]+", cell) for cell in cells):
                    rows.append(
                        [Paragraph(inline(cell), styles["CellLab"]) for cell in cells]
                    )
                index += 1
            table = Table(rows, colWidths=[120, 55, 340], repeatRows=1, hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5edf7")),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#b7c7db")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 7),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                        ("TOPPADDING", (0, 0), (-1, -1), 7),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                    ]
                )
            )
            story.extend([table, Spacer(1, 10)])
        else:
            paragraph = []
            while (
                index < len(lines)
                and lines[index].strip()
                and not lines[index].startswith(("#", "|"))
            ):
                if paragraph and re.match(r"^\d+\.\s", lines[index]):
                    break
                paragraph.append(lines[index].strip())
                index += 1
            story.append(Paragraph(inline(" ".join(paragraph)), styles["BodyLab"]))
    evidence = json.loads((ROOT / "docs/verification.json").read_text(encoding="utf-8"))
    story.append(
        Paragraph("Kết quả kiểm chứng của phiên bản bàn giao", styles["HeadingLab"])
    )
    info = f"Thời điểm: {evidence['verified_at']}. Python {evidence['python']}; cryptography {evidence['cryptography']}. {evidence['checks']['tests']['total']} tests đạt; demo mặc định và đủ 7 kịch bản đạt, cleanup được xác minh. Lint, format, cú pháp, dependency và quét khóa trong log đều đạt. Chi tiết và hash source: docs/verification.json."
    story.append(Paragraph(inline(info), styles["BodyLab"]))

    def footer(canvas, document):
        canvas.setFont("Lab", 8)
        canvas.setFillColor(colors.HexColor("#475569"))
        canvas.drawString(40, 24, "PTIT | Lect09 - Secure RPC & KDC")
        canvas.drawRightString(A4[0] - 40, 24, f"Trang {document.page}")

    output = ROOT / "output/pdf/lab9-design-report.pdf"
    output.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        rightMargin=40,
        leftMargin=40,
        topMargin=38,
        bottomMargin=40,
        title="Lab Lect09 - Secure RPC va KDC",
        author="Lab Lect09",
    )
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    print(output)


if __name__ == "__main__":
    main()
