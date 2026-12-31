from io import BytesIO
from pathlib import Path
import os
from xml.sax.saxutils import escape

from ..core.result_schema import artifact_path
from .report_service import _font_paths, display, progress_columns
from .sprint_report import (finding_symbol, finding_values, report_label, report_warnings, score_text, section_title,
                            sprint_sections, summary_data)


def phase_images(directory, result):
    import cv2

    video = artifact_path(directory, result["artifacts"].get("overlay")) or artifact_path(directory, result["artifacts"].get("input"))
    frames = {key: phase["frames"] for key, phase, _ in sprint_sections(result) if phase.get("frames")}
    if not video or not frames:
        return {}
    images = {}
    capture = cv2.VideoCapture(str(video))
    try:
        for key, (start, end) in frames.items():
            capture.set(cv2.CAP_PROP_POS_FRAMES, (start + end) // 2)
            ok, frame = capture.read()
            if not ok:
                continue
            height, width = frame.shape[:2]
            scale = min(1, 760 / width)
            if scale < 1:
                frame = cv2.resize(frame, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
            ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            if ok:
                factor = min(240 / width, 150 / height)
                images[key] = (encoded.tobytes(), width * factor, height * factor)
    finally:
        capture.release()
    return images


def write_sprint_pdf(path, result, directory, student, options):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import CondPageBreak, Image, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    regular, bold = _font_paths()
    pdfmetrics.registerFont(TTFont("SprintRegular", str(regular)))
    pdfmetrics.registerFont(TTFont("SprintBold", str(bold)))
    pdfmetrics.registerFontFamily("SprintRegular", normal="SprintRegular", bold="SprintBold",
                                  italic="SprintRegular", boldItalic="SprintBold")
    symbol_path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/seguisym.ttf"
    if symbol_path.is_file():
        pdfmetrics.registerFont(TTFont("SprintSymbol", str(symbol_path)))
    locale = options.get("locale", "vi")
    tr = lambda value: report_label(value, locale)
    line = colors.HexColor("#8c8c8c")
    body = ParagraphStyle("body", fontName="SprintRegular", fontSize=9, leading=12, spaceAfter=6)
    small = ParagraphStyle("cell", parent=body, fontSize=8.2, leading=10.5, spaceAfter=0)
    head = ParagraphStyle("head", parent=small, fontName="SprintBold", alignment=1)
    section = ParagraphStyle("section", parent=body, fontName="SprintBold", fontSize=10.5, leading=14,
                             spaceBefore=8, spaceAfter=5, keepWithNext=True)
    title = ParagraphStyle("title", parent=section, fontSize=14, leading=18)

    def p(text, style=body):
        return Paragraph(escape(display(text)).replace("\n", "<br/>"), style)

    def table(headers, rows, widths):
        items = [[p(name, head) for name in headers]]
        for row in rows:
            cells = [p(value, small) for value in row]
            if row[0] in ("✓", "⚠"):
                if symbol_path.is_file():
                    cells[0] = Paragraph(f'<font name="SprintSymbol">{row[0]}</font>', small)
                else:
                    cells[0] = p("+" if row[0] == "✓" else "!", small)
            items.append(cells)
        result_table = LongTable(items, colWidths=widths, repeatRows=1, hAlign="LEFT")
        result_table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), .6, line), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f3f3")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return result_table

    description, reference, flags = summary_data(result, locale)
    story = [
        p(f"{tr('Báo cáo huấn luyện')} - {student.get('name', '—')} ({student.get('code', '—')})", title),
        Paragraph(f"{tr('Điểm tổng')}: <b>{score_text(result.get('overall_score'))}/100</b> · {escape(description)}", body),
    ]
    if reference:
        story.append(p(f"{tr('Tham khảo (không tính vào điểm tổng)')}: {reference}"))
    story.append(p(tr("Tiến bộ theo thời gian quay"), section))
    if options.get("progress"):
        headers, rows = progress_columns(options["progress"])
        story.append(table([tr(name) for name in headers], rows, [91, 99, 44, 58, 59, 66, 62]))
        if len(rows) == 1:
            story.append(p(tr("Chưa có điểm trước để so sánh.")))
    else:
        story.append(p(tr("Chưa có phiên tương thích để so sánh.")))
    story.append(p(tr("Lỗi kỹ thuật lặp lại"), section))
    faults = options.get("faults") or []
    story.extend(p(f"• {name} · {n}") for name, n in faults)
    if not faults:
        story.append(p(tr("Chưa ghi nhận cùng một lỗi kỹ thuật ở ít nhất hai video.")))

    pictures = phase_images(directory, result) if options.get("phase_images") else {}
    for key, phase, findings in sprint_sections(result):
        extra = pictures.get(key)
        story.append(CondPageBreak((extra[2] if extra else 0) + 95))
        story.append(p(section_title(key, phase, locale), section))
        if extra:
            data, width, height = extra
            picture = Image(BytesIO(data), width, height, hAlign="CENTER")
            picture.keepWithNext = True
            story.extend((picture, Spacer(1, 5)))
        if findings:
            symbol_map = {"✗": "×"}
            rows = [(symbol_map.get(finding_symbol(row), finding_symbol(row)), row["name"], *finding_values(row), row.get("advice"))
                    for row in findings]
            story.append(table(["", *(tr(x) for x in ("Chỉ số", "Của bạn", "Chuẩn", "Lời khuyên"))],
                               rows, [21, 102, 55, 55, 246]))
        else:
            story.append(p(phase.get("reason") or tr("Chưa đủ dữ liệu")))
    warnings = report_warnings(result, flags)
    if warnings:
        story.extend((p(tr("Cảnh báo chất lượng dữ liệu"), section), p(", ".join(warnings))))

    document = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=58, rightMargin=58,
                                 topMargin=51, bottomMargin=48, title=tr("Báo cáo huấn luyện"))

    def footer(canvas, doc):
        canvas.setFont("SprintRegular", 8)
        canvas.drawRightString(A4[0] - 58, 30, str(doc.page))

    document.build(story, onFirstPage=footer, onLaterPages=footer)

