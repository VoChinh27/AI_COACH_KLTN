import csv
from pathlib import Path
import os
import shutil
from uuid import uuid4
from xml.sax.saxutils import escape

from ..core.result_schema import artifact_path, dumps, error_count
from ..core.sport_registry import PHASES, STATUS, exercise_name, sport_name


def display(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "Có" if value else "Không"
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".")
    if isinstance(value, dict):
        if value.get("min") is not None and value.get("max") is not None:
            return f"{display(value['min'])} – {display(value['max'])}"
        if value.get("center") is not None:
            return f"{display(value['center'])} ± {display(value.get('tolerance'))}"
        return " · ".join(f"{key} {display(val)}" for key, val in value.items() if val is not None) or "—"
    if isinstance(value, (list, tuple)):
        return ", ".join(display(v) for v in value) or "—"
    return str(value)


def phase_name(key):
    return PHASES.get(key, key or "—")


def progress_columns(rows):
    headers = ("Thời gian quay", "Video", "Điểm", "Chênh lệch", "Vào chỗ", "Sẵn sàng", "Bộc phát")
    values = []
    for row in rows:
        if isinstance(row, (list, tuple)):
            when, score = row
            row = {"when": when, "score": score, "phases": {}}
        values.append([row["when"], row.get("video"), display(row["score"]), display(row.get("delta")),
                       *(display(row["phases"].get(key)) for key in ("vao_cho", "static", "sprint_start"))])
    return headers, values


def _phase_rows(result):
    rows = result["phases"] or result["repetitions"]
    return [[phase_name(row.get("phase")) if row.get("phase") else f"Đoạn {row.get('id')}",
             display(row.get("repetition")), display(row.get("score")),
             f"{row['weight']:.0%}" if row.get("weight") is not None else "—",
             STATUS.get(row.get("status"), "Đã chấm" if row.get("score") is not None else "Không đủ dữ liệu"),
             display(row.get("note") or row.get("reason"))] for row in rows]


def _font_paths():
    directory = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for folder, regular, bold in (
        (directory, "segoeui.ttf", "segoeuib.ttf"),
        (directory, "arial.ttf", "arialbd.ttf"),
        (Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ):
        if (folder / regular).is_file() and (folder / bold).is_file():
            return folder / regular, folder / bold
    raise FileNotFoundError("Cần phông Segoe UI hoặc Arial để in tiếng Việt.")


def text_report(result, student, options=None):
    options = options or {}
    lines = [exercise_name(result["exercise"]), f"{student['code']} · {student['name']}",
             f"Quay {display(result['recorded_at'])} · Chấm {result['scored_at']}",
             f"Điểm tổng  {display(result['overall_score'])} / 100",
             f"Cấu hình  {display(result['config_version'])}", "", "Điểm theo pha"]
    for row in result["phases"] or result["repetitions"]:
        weight = f" · {row['weight']:.0%}" if row.get("weight") is not None else ""
        note = " · Tham khảo" if row.get("weight") == 0 else ""
        lines.append(f"{phase_name(row.get('phase')) if row.get('phase') else row.get('id')}  {display(row.get('score'))}{weight}{note}")
    lines.extend(("", "Phản hồi kỹ thuật"))
    for finding in result["findings"]:
        if finding["status"] != "ok":
            lines.append(f"{phase_name(finding['phase'])} · {finding['name']} · {STATUS.get(finding['status'], finding['status'])}")
            lines.append(f"  Đo  {display(finding['value'])} {finding['unit'] or ''} · Chuẩn  {display(finding['reference'])}")
            if finding["advice"]:
                lines.append(f"  {finding['advice']}")
    if options.get("faults"):
        lines.extend(("", "Lỗi lặp lại", *(f"{name} · {n} phiên" for name, n in options["faults"])))
    if options.get("progress"):
        headers, rows = progress_columns(options["progress"])
        lines.extend(("", "Tiến bộ theo lịch sử cùng cấu hình", "  |  ".join(headers),
                      *("  |  ".join(display(value) for value in row) for row in rows)))
    if result["warnings"]:
        lines.extend(("", "Cảnh báo", *result["warnings"]))
    return "\n".join(lines) + "\n"


def pdf_report(path, result, directory, student, options=None):
    if result["sport"] == "athletics":
        from .sprint_pdf import write_sprint_pdf
        return write_sprint_pdf(path, result, directory, student, options or {})
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import CondPageBreak, Image, KeepTogether, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    regular, bold = _font_paths()
    for key, font in (("CoachRegular", regular), ("CoachBold", bold)):
        pdfmetrics.registerFont(TTFont(key, str(font)))
    ink, muted, blue = "#162742", "#53677E", "#195CD5"
    styles = {
        "normal": ParagraphStyle("normal", fontName="CoachRegular", fontSize=9, leading=13, textColor=colors.HexColor(ink)),
        "small": ParagraphStyle("small", fontName="CoachRegular", fontSize=8, leading=11, textColor=colors.HexColor(muted), splitLongWords=True),
        "thead": ParagraphStyle("thead", fontName="CoachBold", fontSize=8, leading=11, textColor=colors.white),
        "title": ParagraphStyle("title", fontName="CoachBold", fontSize=25, leading=29, textColor=colors.HexColor(ink), spaceAfter=10),
        "score": ParagraphStyle("score", fontName="CoachBold", fontSize=20, leading=26, textColor=colors.HexColor(blue), spaceAfter=10),
        "section": ParagraphStyle("section", fontName="CoachBold", fontSize=13, leading=18, textColor=colors.HexColor(blue), spaceBefore=13, spaceAfter=7),
    }

    def p(value, role="normal"):
        return Paragraph(escape(display(value)).replace("\n", "<br/>"), styles[role])

    def table(headers, rows, widths):
        content = [[p(key, "thead") for key in headers]] + [[p(v, "small") for v in row] for row in rows]
        widget = LongTable(content, colWidths=widths, repeatRows=1, hAlign="LEFT")
        widget.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#254671")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F1F6FC"), colors.white]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        return widget

    ident = result["session_uid"]
    title = exercise_name(result["exercise"])
    score = result["overall_score"]
    story = [
        p(sport_name(result["sport"]).upper(), "small"), p(title, "title"),
        p(f"{display(score)} / 100" if score is not None else "Không đủ dữ liệu", "score"),
        p(f"{student.get('name', '—')}  ·  {student.get('code', '—')}  ·  {display(result['grade'])}"),
        p(f"Quay {display(result['recorded_at'])}  |  Chấm {result['scored_at']}"),
        p(f"{STATUS.get(result['status'], result['status'])}  ·  {error_count(result)} lỗi kỹ thuật  ·  {display(result['processing_time_s'])} giây"),
        p(f"Mô hình {result['model_name']} {display(result['model_version'])}", "small"),
        p(f"Cấu hình {display(result['config_version'])}", "small"),
        p(f"Chuẩn {display(result['reference_version'])}", "small"),
    ]
    phases = _phase_rows(result)
    if phases:
        story.extend([CondPageBreak(85), p("Điểm theo pha và đoạn", "section"),
                      table(["Pha / đoạn", "Lần", "Điểm", "Trọng số", "Trạng thái", "Ghi chú"],
                            phases, [115, 37, 43, 56, 95, 165])])
    options = options or {}
    if options.get("phase_images"):
        from io import BytesIO
        import cv2
        video = artifact_path(directory, result["artifacts"].get("overlay")) or artifact_path(directory, result["artifacts"].get("input"))
        if video:
            cap = cv2.VideoCapture(str(video))
            try:
                for phase in result["phases"]:
                    frames = phase.get("frames")
                    if not frames:
                        continue
                    cap.set(cv2.CAP_PROP_POS_FRAMES, (frames[0] + frames[1]) // 2)
                    ok, frame = cap.read()
                    if ok:
                        encoded, png = cv2.imencode(".png", frame)
                        if encoded:
                            h, w = frame.shape[:2]
                            factor = min(360 / w, 170 / h)
                            story.append(KeepTogether([p(phase_name(phase["phase"]), "section"),
                                                       Image(BytesIO(png.tobytes()), w * factor, h * factor, hAlign="LEFT")]))
            finally:
                cap.release()
    if options.get("faults"):
        story.append(p("Lỗi lặp lại", "section"))
        story.extend(p(f"{name} · {count} phiên") for name, count in options["faults"])
    if options.get("progress"):
        headers, rows = progress_columns(options["progress"])
        story.extend((p("Tiến bộ theo lịch sử cùng cấu hình", "section"),
                      table(headers, rows, [114, 116, 42, 61, 57, 60, 61])))
    findings = [f for f in result["findings"] if not f["aggregate"]]
    if findings:
        rows = [[phase_name(f["phase"]), f["name"], f"{display(f['value'])} {f['unit'] or ''}",
                 display(f["reference"]), display(f["score"]), STATUS.get(f["status"], f["status"])] for f in findings]
        story.extend([CondPageBreak(80), p("Bảng tiêu chí", "section"),
                      table(["Pha", "Tiêu chí", "Đo được", "Tham chiếu", "Điểm", "Trạng thái"],
                            rows, [83, 128, 66, 83, 40, 111])])
    errors = [f for f in result["findings"] if f["aggregate"] or
              (result["sport"] == "athletics" and f["status"] == "technique_error")]
    if errors:
        story.extend([CondPageBreak(245 if any(f["snapshot"] for f in errors[:1]) else 92),
                      p("Lỗi và hướng dẫn điều chỉnh", "section")])
        for finding in errors:
            block = [p(f"{finding['name']} · {phase_name(finding['phase'])}"),
                     p(f"{STATUS.get(finding['status'], finding['status'])}  |  Lệch {display(finding['deviation'])}  |  Điểm ảnh hưởng {display(finding['points_affected'])}", "small")]
            if finding["advice"]:
                block.append(p(finding["advice"]))
            image = artifact_path(directory, finding["snapshot"])
            if image:
                w, h = ImageReader(str(image)).getSize()
                factor = min(360 / w, 170 / h)
                block.append(Image(str(image), w * factor, h * factor, hAlign="LEFT"))
                if finding["representative"]:
                    block.append(p("Khung hình đại diện để xem lại.", "small"))
            story.append(KeepTogether([*block, Spacer(1, 9)]))
    story.extend([CondPageBreak(65), p("Chất lượng dữ liệu và chuẩn HLV", "section")])
    if result["warnings"]:
        story.extend(p("• " + str(w)) for w in dict.fromkeys(result["warnings"]))
    if result["quality"].get("joint_reliability_proxy_mean") is not None:
        story.append(p(f"Chỉ báo độ tin cậy pose {display(result['quality']['joint_reliability_proxy_mean'])}."))
    ref = result["reference"]
    for key, label in (("source", "Nguồn"), ("built_from", "Video HLV"), ("n_videos", "Số video"),
                       ("built_on", "Ngày xây dựng"), ("limitations", "Hạn chế")):
        if ref.get(key) is not None:
            story.append(p(f"{label}  {display(ref[key])}"))
    if not result["warnings"] and not ref:
        story.append(p("Không có thông tin bổ sung."))
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=42, rightMargin=42, topMargin=55, bottomMargin=48,
                            title=f"AI Personal Sports Coach - {title}")

    def margin(canvas, document):
        width, height = A4
        canvas.setFont("CoachBold", 8)
        canvas.setFillColor(colors.HexColor(blue))
        canvas.drawString(42, height - 34, "AI PERSONAL SPORTS COACH")
        canvas.setStrokeColor(colors.HexColor("#D7E3F0"))
        canvas.line(42, 38, width - 42, 38)
        canvas.setFont("CoachRegular", 8)
        canvas.setFillColor(colors.HexColor(muted))
        canvas.drawString(42, 24, f"Phiên {ident}")
        canvas.drawRightString(width - 42, 24, f"Trang {document.page}")

    doc.build(story, onFirstPage=margin, onLaterPages=margin)


def png_report(path, result, directory, student):
    chart = artifact_path(directory, result["artifacts"].get("dashboard"))
    if chart:
        shutil.copyfile(chart, path)
        return
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.font_manager import FontProperties

    normal, bold = _font_paths()
    font, title = FontProperties(fname=str(normal)), FontProperties(fname=str(bold), size=18)
    figure = Figure(figsize=(10, 4.8), dpi=140, facecolor="#F1F6FC")
    FigureCanvasAgg(figure)
    axes = figure.subplots()
    phases = [row for row in (result["phases"] or result["repetitions"]) if row.get("score") is not None]
    axes.set_title(exercise_name(result["exercise"]), fontproperties=title, loc="left", pad=15)
    if phases:
        axes.barh(range(len(phases)), [row["score"] for row in phases], color="#2466DA")
        axes.set_yticks(range(len(phases)), [phase_name(row.get("phase")) if row.get("phase")
                                          else str(row["id"]) for row in phases], fontproperties=font)
        axes.set_xlim(0, 100)
        axes.invert_yaxis()
    else:
        axes.axis("off")
        axes.text(.04, .55, "Không đủ dữ liệu", fontproperties=title)
    figure.tight_layout()
    figure.savefig(path, format="png")


def overlay_with_pauses(source, target, frames):
    import cv2

    capture = cv2.VideoCapture(str(source))
    writer = None
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        ok, frame = capture.read()
        if not ok or fps <= 0:
            raise ValueError("Không đọc được video overlay để xuất.")
        height, width = frame.shape[:2]
        writer = cv2.VideoWriter(str(target), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
        if not writer.isOpened():
            raise OSError("Không mở được bộ ghi MP4.")
        extra = int(2 * fps)
        stops = set(frames)
        index = 0
        while ok:
            writer.write(frame)
            if index in stops:
                for _ in range(extra):
                    writer.write(frame)
            index += 1
            ok, frame = capture.read()
    finally:
        capture.release()
        if writer is not None:
            writer.release()


def export(kind, target, result, directory, student, options=None):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.stem}-{uuid4().hex}{target.suffix}")
    try:
        if kind == "JSON":
            raw = artifact_path(directory, result["artifacts"].get("raw"))
            from ..core.config_manager import read_json
            temporary.write_text(dumps({"result": result, "raw_engine_result": read_json(raw) if raw else None}, indent=2),
                                 encoding="utf-8")
        elif kind == "CSV":
            keys = list(result["findings"][0]) if result["findings"] else ["code", "name", "status", "score"]
            with temporary.open("w", newline="", encoding="utf-8-sig") as stream:
                out = csv.DictWriter(stream, ["session_uid", "exercise", "overall_score", *keys])
                out.writeheader()
                for finding in result["findings"] or [{}]:
                    out.writerow({**{k: display(v) if isinstance(v, dict) else v for k, v in finding.items()},
                                  "session_uid": result["session_uid"], "exercise": result["exercise"],
                                  "overall_score": result["overall_score"]})
        elif kind == "PDF":
            pdf_report(temporary, result, directory, student, options)
        elif kind == "TXT":
            temporary.write_text(text_report(result, student, options), encoding="utf-8")
        elif kind == "HTML":
            source = artifact_path(directory, result["artifacts"].get("report_html")) or artifact_path(directory, "report.html")
            if not source:
                raise ValueError("Phiên này chưa có báo cáo HTML gốc.")
            from .badminton_workspace import inline_report
            temporary.write_text(inline_report(source), encoding="utf-8")
        elif kind == "PNG":
            png_report(temporary, result, directory, student)
        elif kind == "MP4":
            overlay = artifact_path(directory, result["artifacts"].get("overlay"))
            if not overlay:
                raise ValueError("Phiên này chưa có video overlay.")
            if frames := (options or {}).get("pause_frames"):
                overlay_with_pauses(overlay, temporary, frames)
            else:
                shutil.copyfile(overlay, temporary)
        else:
            raise ValueError(f"Định dạng không hỗ trợ: {kind}")
        temporary.replace(target)
        return target
    finally:
        temporary.unlink(missing_ok=True)

