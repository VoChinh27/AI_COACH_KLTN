from collections import defaultdict
from html import escape
from math import isfinite

from ..core.sport_registry import PHASES, SPRINT_PHASES
from .report_service import display, progress_columns


STRINGS = {
    "Báo cáo huấn luyện": "Coaching report", "Điểm tổng": "Overall score", "tin cậy": "reliability",
    "pha tính điểm": "scored phases", "nguồn pha": "phase source", "Tham khảo (không tính vào điểm tổng)": "Reference only (excluded from overall score)",
    "Tiến bộ theo thời gian quay": "Progress by recording time", "Lỗi kỹ thuật lặp lại": "Recurring technique findings",
    "Chưa ghi nhận cùng một lỗi kỹ thuật ở ít nhất hai video.": "No technique finding repeated in at least two videos.",
    "Chưa có phiên tương thích để so sánh.": "No compatible sessions to compare.",
    "Chưa có điểm trước để so sánh.": "There is no previous result to compare.",
    "Cảnh báo chất lượng dữ liệu": "Data quality warnings", "Chưa đủ dữ liệu": "Insufficient data",
    "Chỉ số": "Metric", "Của bạn": "Measured", "Chuẩn": "Reference", "Lời khuyên": "Advice",
    "Thời gian quay": "Recording time", "Video": "Video", "Điểm": "Score", "Chênh lệch": "Change",
    "Vào chỗ": "Into position", "Sẵn sàng": "Set", "Bộc phát": "Launch", "Chạy lao": "Drive",
}


def report_label(value, locale="vi"):
    return STRINGS.get(value, value) if locale == "en" else value


def sprint_sections(result):
    groups = defaultdict(list)
    for finding in result["findings"]:
        if not finding.get("aggregate"):
            groups[finding["phase"]].append(finding)
    phases = {phase["phase"]: phase for phase in result["phases"]}
    return [(code, phases.get(code, {}), groups[code]) for code in SPRINT_PHASES]


def score_text(score):
    return f"{score:.0f}" if isinstance(score, (int, float)) and isfinite(score) else "—"


def finding_symbol(row):
    status = row["status"]
    if status == "ok":
        return "✓"
    if row.get("severity") == "Cảnh báo" or status in ("warning", "not_assessed", "review"):
        return "⚠"
    return "✗" if status in ("technique_error", "measurement_error") else "—"


def finding_values(row):
    units = row.get("unit") or ""
    measured = row.get("value")
    ref = row.get("reference") or {}
    center = ref.get("center")
    left = f"{measured:.1f}{units}" if isinstance(measured, (int, float)) and isfinite(measured) else "—"
    right = f"{center:.1f}{units}" if isinstance(center, (int, float)) and isfinite(center) else display(ref or None)
    return left, right


def report_warnings(result, flags):
    feedback = {item.get("advice") for item in result["findings"] if item.get("advice")}
    extras = (warning for warning in result.get("warnings", []) if not any(warning.endswith(advice) for advice in feedback))
    return list(dict.fromkeys([*flags, *extras]))


def phase_coverage(rows):
    if not rows:
        return None
    usable = sum(row.get("score") is not None and row.get("value") is not None for row in rows)
    return f"{usable}/{len(rows)}" if 0 < usable < len(rows) else None


def summary_data(result, locale="vi"):
    tr = lambda value: report_label(value, locale)
    sections = sprint_sections(result)
    counted = [phase for _, phase, _ in sections if phase.get("weight") not in (None, 0)]
    assessed = sum(phase.get("score") is not None for phase in counted)
    q = result.get("quality") or {}
    start = (f"{tr('tin cậy')}: {display(q.get('score_confidence'))} · {assessed}/{len(counted)} {tr('pha tính điểm')} "
             f"· {tr('nguồn pha')}: {display(q.get('phase_source'))}")
    reference = []
    for key, phase, items in sections:
        if phase.get("weight") == 0:
            value = f"{tr(PHASES[key])} {score_text(phase.get('score'))}"
            coverage = phase_coverage(items)
            if coverage:
                value += f" ({'based on' if locale == 'en' else 'dựa trên'} {coverage} {'metrics' if locale == 'en' else 'chỉ số'})"
            reference.append(value)
    flags = [key for key, active in (q.get("flags") or {}).items() if active]
    return start, ", ".join(reference), flags


def section_title(code, phase, locale):
    title = f"{report_label(PHASES[code], locale)} - {score_text(phase.get('score'))}/100"
    if phase.get("weight") == 0:
        title += " (" + report_label("Tham khảo (không tính vào điểm tổng)", locale) + ")"
    return title


def sprint_html(result, student, options=None, *, dark=False, locale="vi"):
    options = options or {}
    tr = lambda value: report_label(value, locale)
    e = lambda value: escape(display(value), quote=True)
    trailing, reference, flags = summary_data(result, locale)
    ink, grid, header = ("#e8e8ea", "#696c75", "#32353d") if dark else ("#1b1c20", "#9fa1a8", "#f0f0f3")

    def table(headers, rows, widths=None):
        sizes = widths or [None] * len(headers)
        head = "".join(f'<th{f" width={w!r}" if w else ""} bgcolor="{header}">{e(name)}</th>'
                       for name, w in zip(headers, sizes))
        body = "".join("<tr>" + "".join(f"<td>{e(value)}</td>" for value in row) + "</tr>" for row in rows)
        return f'<table border="1" cellspacing="0" cellpadding="3" style="border-color:{grid}"><tr>{head}</tr>{body}</table>'

    parts = [f'<body style="color:{ink}"><h3>{tr("Báo cáo huấn luyện")} — {e(student.get("name"))} ({e(student.get("code"))})</h3>',
             f"<p>{tr('Điểm tổng')}: <b>{score_text(result.get('overall_score'))}/100</b> · {e(trailing)}</p>"]
    if reference:
        parts.append(f"<p><i>{tr('Tham khảo (không tính vào điểm tổng)')}: {e(reference)}</i></p>")
    parts.append(f"<h4>{tr('Tiến bộ theo thời gian quay')}</h4>")
    if options.get("progress"):
        headers, rows = progress_columns(options["progress"])
        parts.append(table([tr(name) for name in headers], rows))
        if len(rows) == 1:
            parts.append(f"<p><b>{tr('Chưa có điểm trước để so sánh.')}</b></p>")
    else:
        parts.append(f"<p>{tr('Chưa có phiên tương thích để so sánh.')}</p>")
    parts.append(f"<h4>{tr('Lỗi kỹ thuật lặp lại')}</h4>")
    faults = options.get("faults") or []
    parts.append("<ul>" + "".join(f"<li>{e(name)} · {count}</li>" for name, count in faults) + "</ul>"
                 if faults else f"<ul><li>{tr('Chưa ghi nhận cùng một lỗi kỹ thuật ở ít nhất hai video.')}</li></ul>")
    for code, phase, rows in sprint_sections(result):
        parts.append(f"<h4>{e(section_title(code, phase, locale))}</h4>")
        if rows:
            parts.append(table(["", *(tr(name) for name in ("Chỉ số", "Của bạn", "Chuẩn", "Lời khuyên"))],
                               [(finding_symbol(row), row["name"], *finding_values(row), row.get("advice")) for row in rows],
                               ["4%", "20%", "9%", "9%", "58%"]))
        else:
            parts.append(f"<p>{e(phase.get('reason') or tr('Chưa đủ dữ liệu'))}</p>")
    warnings = report_warnings(result, flags)
    if warnings:
        parts.append(f"<p><b>{tr('Cảnh báo chất lượng dữ liệu')}:</b> {e(', '.join(warnings))}</p>")
    return "".join(parts) + "</body>"

