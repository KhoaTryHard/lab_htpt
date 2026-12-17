"""Tạo PDF từ báo cáo Markdown, nhúng font tiếng Việt và số liệu kiểm chứng."""

import argparse
import html
import re
from pathlib import Path

from common import ROOT, configure_utf8, digest, save_json, verified_inputs
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def fonts(directory=None):
    roots = (
        [Path(directory)]
        if directory
        else [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")]
    )
    for root in roots:
        for regular, bold, mono in (
            ("arial.ttf", "arialbd.ttf", "consola.ttf"),
            ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSansMono.ttf"),
        ):
            if all((root / name).is_file() for name in (regular, bold, mono)):
                for name, file in (
                    ("Lab", regular),
                    ("LabBold", bold),
                    ("LabMono", mono),
                ):
                    pdfmetrics.registerFont(TTFont(name, str(root / file)))
                pdfmetrics.registerFontFamily(
                    "Lab",
                    normal="Lab",
                    bold="LabBold",
                    italic="Lab",
                    boldItalic="LabBold",
                )
                return
    raise RuntimeError("Arial/DejaVu fonts missing: pass --font-dir")


def inline(text):
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"`([^`]+)`", r"\1", text)


def main():
    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font-dir", type=Path)
    args = parser.parse_args()
    evidence, hashes = verified_inputs()
    fonts(args.font_dir)
    body = ParagraphStyle(
        "Body", fontName="Lab", fontSize=10.2, leading=15, spaceAfter=8
    )
    intro = ParagraphStyle("Intro", parent=body, keepWithNext=True)
    title = ParagraphStyle(
        "Title",
        parent=body,
        fontName="LabBold",
        fontSize=20,
        leading=27,
        alignment=TA_CENTER,
        spaceAfter=20,
    )
    heading = ParagraphStyle(
        "Heading",
        parent=body,
        fontName="LabBold",
        fontSize=13,
        leading=18,
        spaceBefore=12,
        keepWithNext=True,
    )
    small_heading = ParagraphStyle(
        "SmallHeading", parent=heading, fontSize=11.3, leading=16
    )
    cell = ParagraphStyle("Cell", parent=body, fontSize=8.7, leading=12, spaceAfter=0)
    code = ParagraphStyle(
        "Code", fontName="LabMono", fontSize=8, leading=11, spaceAfter=10
    )
    lines = (ROOT / "docs/design-report.md").read_text(encoding="utf-8").splitlines()
    story, index = [], 0
    width = A4[0] - 88

    def grouped(items):
        # Giữ lời dẫn/sơ đồ và tiêu đề/bảng nhỏ trên cùng một trang.
        if story and isinstance(story[-1], Paragraph):
            items.insert(0, story.pop())
            while (
                story
                and isinstance(story[-1], Paragraph)
                and getattr(story[-1].style, "keepWithNext", False)
            ):
                items.insert(0, story.pop())
        story.append(KeepTogether(items))

    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
        elif line.startswith("```"):
            index += 1
            block = []
            while index < len(lines) and not lines[index].startswith("```"):
                block.append(lines[index])
                index += 1
            index += 1
            grouped([Preformatted("\n".join(block), code, maxLineLength=100)])
        elif line.startswith("# "):
            story.append(Paragraph(inline(line[2:]), title))
            index += 1
        elif line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), heading))
            index += 1
        elif line.startswith("### "):
            story.append(Paragraph(inline(line[4:]), small_heading))
            index += 1
        elif line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].startswith("|"):
                cells = [c.strip() for c in lines[index].strip("|").split("|")]
                if not all(re.fullmatch(r"[: -]+", c) for c in cells):
                    rows.append([Paragraph(inline(c), cell) for c in cells])
                index += 1
            widths = (
                [128, 38, width - 166]
                if len(rows[0]) == 3
                else [width / len(rows[0])] * len(rows[0])
            )
            table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5edf7")),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b7c7db")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 7),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            grouped([table, Spacer(1, 10)])
        else:
            paragraph = []
            while (
                index < len(lines)
                and lines[index].strip()
                and not lines[index].startswith(("#", "|", "```"))
            ):
                paragraph.append(lines[index].strip())
                index += 1
            text = " ".join(paragraph)
            story.append(Paragraph(inline(text), intro if text.endswith(":") else body))
    story.append(Paragraph("8. Kết quả thực tế của bản bàn giao", heading))
    text = (
        f"Kiểm chứng lúc {evidence['verified_at']}. Python {evidence['python']}, cryptography {evidence['cryptography']}. "
        f"{evidence['checks']['tests']['total']} tests runtime và {evidence['checks']['tool_tests']['total']} tests công cụ đạt; "
        "demo slide39 và all đều đạt. Join ba block, Leave sáu block; "
        "Join/Leave secrecy được chứng minh bằng InvalidTag, payload bị sửa bị từ chối. ABAC đúng role/action/giờ. "
        "Các worker kết thúc exit code 0, không cưỡng bức dừng, cổng TCP đóng. Lint, format, pip check và quét khóa "
        "trong bằng chứng đều đạt. Trong bộ nộp, xem evidence/verification.json, evidence/summary.txt và "
        "evidence/summary.json. Kiểm chứng độc lập của bộ xuất được lưu tại evidence/standalone-verification.json "
        "sau khi tạo PDF. Bằng chứng đầy đủ và công cụ tạo lại báo cáo được giữ trong workspace."
    )
    story.append(Paragraph(inline(text), body))

    def footer(canvas, document):
        canvas.setFont("Lab", 8)
        canvas.setFillColor(colors.HexColor("#475569"))
        canvas.drawString(44, 25, "PTIT | Lect10 - Secure Group Multicast & ABAC")
        canvas.drawRightString(A4[0] - 44, 25, f"Trang {document.page}")

    output = ROOT / "output/pdf/lab10-design-report.pdf"
    output.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        rightMargin=44,
        leftMargin=44,
        topMargin=40,
        bottomMargin=43,
        title="Lab Lect10 - Secure Group Multicast & ABAC",
        author="Lab Lect10",
    )
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    save_json(
        ROOT / "docs/report-metadata.json",
        {
            "source_hashes": hashes,
            "verification_hash": digest(ROOT / "docs/verification.json"),
            "pdf_hash": digest(output),
        },
    )
    print(output)


if __name__ == "__main__":
    main()
