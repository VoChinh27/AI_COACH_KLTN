import base64
from html import escape
from pathlib import Path

from ..core.config_manager import atomic_text
from ..core.sport_registry import exercise_name
from .verification_charts import render_chart


def value_text(value, precision=3):
    if value is None:
        return "Chưa đánh giá"
    if isinstance(value, (list, tuple)):
        return " – ".join(value_text(v, precision) for v in value)
    if isinstance(value, float):
        return f"{value:.{precision}f}".rstrip("0").rstrip(".")
    return str(value)


def html_table(headers, rows):
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(value_text(v))}</td>" for v in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def export_verification(path, data):
    blocks, sessions, attempts = data["blocks"], data["sessions"], data["attempts"]
    html = ["""<!doctype html><html lang="vi"><meta charset="utf-8">
    <title>Báo cáo kiểm định AI</title><style>
    body{font:15px/1.5 system-ui,sans-serif;max-width:1140px;margin:35px auto;padding:0 22px;color:#172b47}
    h1{color:#174ea5}h2{border-bottom:2px solid #dce8ff;padding-bottom:8px}section{margin:30px 0}
    img{display:block;width:100%;max-width:1050px;margin:18px auto}
    table{border-collapse:collapse;width:100%;margin:12px 0}td,th{padding:7px 10px;border:1px solid #dae5f4;text-align:left}
    th{background:#edf4ff}td{overflow-wrap:anywhere}.muted{color:#465b75}.warning{color:#86450b}
    @media print{img,table{break-inside:avoid}h2,h3{break-after:avoid}}
    </style><h1>Báo cáo kiểm định AI</h1>"""]
    html.append(f"<p class='muted'>{escape(data['filters'])}</p>")
    html.append("<p>Đối chiếu nhãn độc lập, điểm kỹ thuật, chất lượng pose và thời gian xử lý được trình bày theo từng nguồn và điều kiện.</p>")
    comparison = data["comparison"]
    html.append(f"<p class='warning'>{escape(comparison['text'])}</p>")
    for reason in comparison["reasons"]:
        html.append(f"<p>{escape(reason)}</p>")
    versions = data["versions"]
    html.append(html_table(("Dấu vết phiên bản", "Giá trị"),
                           (("SHA-256 Sprint YAML vận hành", versions.get("sprint_config")),
                            ("SHA-256 YAML đã kiểm định", versions.get("evaluated_config")),
                            ("SHA-256 RTMPose vận hành", versions.get("sprint_pose")),
                            ("SHA-256 YOLO vận hành", versions.get("yolo_sha")),
                            ("SHA-256 checkpoint phân pha V5", versions.get("phase_sha")),
                            ("Phiên bản Badminton3D", versions.get("badminton_model")))))
    refs = versions.get("references") or {}
    if refs:
        html.append(html_table(("Bài tập", "Phiên bản chuẩn", "Video", "Ngày dựng", "Nguồn"),
                               ((exercise_name(key), row["sha"], row["n"], row["date"], row["source"]) for key, row in refs.items())))
    def plot(kind, item):
        image = base64.b64encode(render_chart(kind, item)).decode("ascii")
        return f'<img alt="Biểu đồ {kind}" src="data:image/png;base64,{image}">'

    for block in blocks:
        html.append(f"<section><h2>{escape(block['title'])} · {escape(exercise_name(block['exercise']))}</h2>")
        groups = [(k, block.get(k)) for k in ("engine", "model", "config", "dataset", "date")]
        labels = ("Engine", "Mô hình", "Cấu hình", "Bộ dữ liệu", "Ngày đánh giá")
        html.append("<p>" + " · ".join(f"{name} {escape(value_text(item[1]))}" for name, item in zip(labels, groups)) + "</p>")
        html.extend(f"<p>{escape(str(block[key]))}</p>" for key in
                    ("method", "conditions", "limits", "source", "document", "method_source") if block.get(key))
        html.append(html_table(("Chỉ số", "Giá trị", "Đơn vị", "Số mẫu"),
                               ((m["name"], value_text(m["value"], 2 if m["unit"] == "điểm" else 3), m["unit"], m["n"])
                                for m in block["metrics"])))
        if block.get("headers"):
            sources = block.get("paths")
            headers = [*block["headers"], "File nguồn"] if sources else block["headers"]
            rows = [row + [source] for row, source in zip(block["rows"], sources)] if sources else block["rows"]
            html.append(html_table(headers, rows))
        if block.get("phases"):
            selected = next((p for p in block["phases"] if p["id"] == data.get("phase")), block["phases"][-1])
            html.append(plot("scores", {"phase": selected, "phases": block["phases"]}))
            for phase in block["phases"]:
                html.append(f"<h3>{escape(phase['label'])}</h3>")
                html.append(html_table(("Video", "HLV A", "HLV B", "Trung bình HLV", "AI", "Sai lệch"),
                                       ((r["code"], r["a"], r["b"], r["coach"], r["ai"], r["delta"]) for r in phase["rows"])))
        elif block.get("chart_rows"):
            html.append(plot("badminton", block["chart_rows"]))
        html.append("</section>")
    html.append("<section><h2>Chất lượng và hiệu suất của các phiên Desktop</h2>")
    html.append(f"<p>{len(sessions)} phiên được lưu · {len(attempts)} lượt lỗi được ghi nhận trong nhật ký V1.1.</p>")
    if sessions:
        html.append(html_table(("Phiên", "Bài tập", "Trạng thái", "Điểm kỹ thuật", "Frame bắt người (%)",
                                "Khớp hợp lệ (%)", "Đặc trưng hợp lệ (%)", "Proxy (0–1)", "Xử lý (s)", "Video (s)",
                                "CPU/GPU", "Mô hình", "Cấu hình", "Nguồn"),
                               ((r["uid"], exercise_name(r["exercise"]), r["status"], r["score"], r["tracked_pct"],
                                 r["joint_mean"], r["feature_mean"], r["proxy"], r["processing_s"], r["video_s"],
                                 r["device"], r["model"], r["config"], r["source"]) for r in sessions)))
        html.extend(plot(kind, sessions) for kind in ("quality", "performance"))
    if data["warnings"]:
        html.append("<h2>Dữ liệu chưa có hoặc chưa đọc được</h2>")
        html.extend(f"<p>{escape(msg)}</p>" for msg in data["warnings"])
    atomic_text(path, "\n".join(html))
    return Path(path)

