import ast
import csv
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
import re

import yaml

from ..core.config_manager import ConfigManager, read_json, read_yaml
from ..core.result_schema import artifact_path, file_hash, fingerprint
from ..database.connection import Database
from ..database.repositories import active_reference
from .verification_metrics import agreement, feedback_metrics, mean_available, number, ratio
from .verification_sessions import recorded_sessions


MODEL_MISMATCH = "Kết quả kiểm định này thuộc phiên bản khác với phiên bản đang vận hành."
REVIEW_NOTICE = "Mô hình phân pha hiện tại cần người dùng duyệt và xác nhận trước khi chấm điểm chính thức."
NO_BADMINTON_TRUTH = "Chưa đủ dữ liệu để xác định sai số điểm hoặc độ chính xác tổng quát."
PUBLIC_BODY7 = "5c0a4bf67953e6d2ac43ce15e77dc9d5d354ae18430a47d2c5963a7bc5683e3c"
PHASES = {"vao_cho": "Vào chỗ", "static": "Sẵn sàng", "sprint_start": "Bộc phát",
          "drive_phase": "Chạy lao", "overall": "Điểm tổng"}
SCORE_METRICS = (("mae", "MAE", "điểm"), ("rmse", "RMSE", "điểm"), ("bias", "Bias AI − HLV", "điểm"),
                 ("pearson", "Pearson r", ""), ("spearman", "Spearman ρ", ""), ("icc", "ICC(A,1)", ""),
                 ("within", "Trong dung sai ±10 điểm", "%"))


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def metric(name, value, unit="", n=None):
    return {"name": name, "value": value, "unit": unit, "n": n}


def block(title, sport, exercise, source, dataset, method, conditions="", limits="", **metadata):
    return {"title": title, "sport": sport, "exercise": exercise, "source": str(source),
            "dataset": dataset, "method": method, "conditions": conditions, "limits": limits,
            "engine": "AI_COACH_Main" if sport == "athletics" else "Badminton3D",
            "model": None, "config": None, "date": None, "document": None, "metrics": [], **metadata}


def discover_score_report(root):
    candidates = set()
    for directory in (root / "assessment/ket_qua_chinh", root / "assessment", root / "reports"):
        candidates.update(directory.glob("app_demo_*/BAO_CAO.md"))
    for document in sorted(candidates, key=lambda p: (p.parent.name, str(p)), reverse=True):
        if document.with_name("diem.csv").is_file():
            text = document.read_text(encoding="utf-8-sig")
            if re.search(r"(?m)^#.*\bV3\.2", text):
                return document, text
    return None, ""


def _run_date(path):
    match = re.search(r"_(\d{8})_(\d{6})(?:_|\Z)", path.name)
    if match:
        try:
            return datetime.strptime("".join(match.groups()), "%Y%m%d%H%M%S").isoformat(sep=" ")
        except ValueError:
            pass
    return None


def sprint_scores(document, text, warnings):
    rows = read_csv(document.with_name("diem.csv"))
    grouped = defaultdict(list)
    for row in rows:
        if row.get("phase") in PHASES and row.get("code"):
            a, b, ai = (number(row.get(k)) for k in ("A", "B", "AI"))
            coach = (a + b) / 2 if a is not None and b is not None else None
            grouped[row["phase"]].append({"code": row["code"], "a": a, "b": b, "ai": ai, "coach": coach,
                                          "delta": ai - coach if ai is not None and coach is not None else None})
    source = document.with_name("diem.csv")
    info = {"sport": "athletics", "exercise": "sprint_start", "dataset": document.parent.name,
            "date": _run_date(document.parent), "document": str(document), "config": "V3.2"}
    conditions = "Video học viên, pha đã duyệt và chân trước đã xác nhận. Tham chiếu là trung bình hai phiếu HLV V3.2."
    scores = block("Sai số điểm kỹ thuật sau duyệt pha", source=source, method="So cặp AI với trung bình HLV A và B",
                   conditions=conditions, limits="Mẫu nhỏ. Kết quả gắn với checkpoint, video và quy trình duyệt của lần chạy.", **info)
    scores["phases"] = []
    for key in ("vao_cho", "static", "sprint_start", "overall"):
        group = grouped[key]
        pairs = [(r["coach"], r["ai"]) for r in group if r["delta"] is not None]
        stats = agreement(pairs)
        values = [metric(label, stats[k], unit, len(pairs)) for k, label, unit in SCORE_METRICS]
        scores["phases"].append({"id": key, "label": PHASES[key], "n": len(pairs), "total": len(group),
                                 "rows": group, "values": values, "loa": stats["loa"]})
        for value in values:
            scores["metrics"].append({**value, "name": f"{PHASES[key]} · {value['name']}"})
    sha = re.search(r"SHA-256 của [^\n]+?:\s*([a-fA-F0-9]{64})", text)
    scores["config_sha256"] = sha[1].lower() if sha else None
    blocks = [scores]
    feedback = document.with_name("phan_hoi.csv")
    if feedback.is_file():
        counts = feedback_metrics(read_csv(feedback))
        method = ("Chỉ lấy tiêu chí có số đo và hai HLV đồng ý. Cảnh báo kỹ thuật khớp chỉ số và hướng là TP. "
                  "Sai hướng tính một FP và một FN nếu HLV xác nhận có lỗi.")
        finding = block("Đối chiếu phản hồi kỹ thuật", source=feedback, method=method, conditions=conditions,
                        limits="Cảnh báo đo lường được thống kê riêng. Kết quả chỉ áp dụng cho các tiêu chí đủ điều kiện.", **info)
        denominators = {"precision": counts["tp"] + counts["fp"], "recall": counts["tp"] + counts["fn"],
                        "total": counts["total"]}
        finding["metrics"] = [metric(label, counts[k], unit, denominators.get(k, counts["n"])) for k, label, unit in
                              (("n", "Tiêu chí đủ điều kiện", "lượt"), ("total", "Tiêu chí trong tệp", "lượt"),
                               ("tp", "TP", "lượt"), ("fp", "FP", "lượt"), ("fn", "FN", "lượt"),
                               ("precision", "Precision", "%"), ("recall", "Recall", "%"), ("f1", "F1", "%"),
                               ("measurement", "Cảnh báo đo lường", "lượt"))]
        blocks.append(finding)
    return blocks


def sprint_boundaries(root, registry, warnings):
    version = (registry.get("versions") or {}).get("v5") or {}
    registry_dir = root
    path = registry_dir / Path(version.get("meta", "v5.meta.json")).name
    if not path.is_file():
        warnings.append(f"Thiếu metadata phân pha V5 tại {path}")
        return []
    metadata = read_json(path)
    n = metadata.get("n_clips")
    source = "OOF gốc trong metadata"
    original = block(source, "athletics", "sprint_start", path, "OOF phân pha V5",
                     "Out-of-fold theo HLV theo metadata huấn luyện",
                     "MAE chỉ trên mốc ghép được. Tỷ lệ ±3 frame dùng toàn bộ mốc nhãn, gồm các mốc bị bỏ sót.",
                     "Các giá trị frame có thể ứng với FPS khác nhau giữa các clip.",
                     model=metadata.get("version"), rows=[], headers=["Mốc", "N nhãn", "N ghép", "MAE frame",
                     "MAE ms", "Trong ±3 frame (%)", "Bỏ sót", "Thừa"])
    for key, stats in (metadata.get("oof_metrics") or {}).items():
        original["rows"].append([phase_label(key), stats.get("n_truth"), stats.get("n"), stats.get("mae"), None,
                                 percent(stats.get("within_tol_all")), stats.get("missed"), stats.get("spurious")])
    original["metrics"] = [metric("Số clip", n, "clip", n),
                           metric("Tỷ lệ ±3 frame trung bình theo clip", percent(metadata.get("within_tol_clip_mean")), "%", n),
                           metric("KTC 95% do tệp nguồn cung cấp", [100 * x for x in metadata["within_tol_clip_ci95"]]
                                  if metadata.get("within_tol_clip_ci95") else None, "%", n)]
    return [original]


def phase_label(key):
    kind, _, phase = key.partition(":")
    return f"Đầu {PHASES.get(phase, phase)}" if kind == "start" else "Cuối pha cuối" if key == "end:last" else key


def percent(value):
    value = number(value)
    return 100 * value if value is not None else None


def sprint_boundary_review(root):
    path = root / "assessment/ket_qua_chinh/phase_v5/oof_v5_review.json"
    if not path.is_file():
        return None
    data = read_json(path)
    headline = data.get("headline") or {}
    tolerance = data.get("headline_tol_s")
    group = (data.get("tables") or {}).get(str(tolerance), {})
    clips = data.get("per_clip") or []
    arms = block("Đánh giá lại phân pha", "athletics", "sprint_start", path, data.get("tag") or "Đánh giá lại V5",
                 "OOF đánh giá lại theo HLV, tổng hợp theo dung sai thời gian",
                 f"Dung sai chính ±{tolerance} giây. MAE ms tính bằng FPS thực của từng clip có ghép mốc.",
                 "Tổng hợp riêng với metadata OOF gốc. Mốc thừa cần thông tin từ nguồn.",
                 model="v5", rows=[], headers=["Mốc", "N nhãn", "N ghép", "MAE frame", "MAE ms",
                                              "Trong ±3 frame (%)", "Trong dung sai s (%)", "Bỏ sót", "Thừa"])
    for key, stats in group.items():
        diffs = [(number((clip.get("diffs") or {}).get(key)), number(clip.get("fps"))) for clip in clips]
        matched = [abs(d) for d, _ in diffs if d is not None]
        millis = [1000 * abs(d) / fps for d, fps in diffs if d is not None and fps and fps > 0]
        arms["rows"].append([phase_label(key), stats.get("n"), len(matched), mean_available(matched),
                             mean_available(millis), ratio(sum(d <= 3 for d in matched), stats.get("n")) if stats.get("n") else None,
                             percent(stats.get("within")), stats.get("miss"), stats.get("spurious")])
    n = data.get("n_clips")
    interval = [percent(headline["lo"]), percent(headline["hi"])] if "lo" in headline and "hi" in headline else None
    arms["metrics"] = [metric("Số clip", n, "clip", n),
                       metric("Tỷ lệ ±3 frame trung bình theo clip", percent(data.get("frame3")), "%", n),
                       metric(f"Tỷ lệ trong ±{tolerance} s trung bình theo clip", percent(headline.get("mean")), "%", n),
                       metric("KTC 95% của tỷ lệ theo dung sai chính", interval, "%", n)]
    return arms


def sprint_legacy_boundaries(root):
    path = root / "reports/phase_eval_model.json"
    if not path.is_file():
        return None
    data = read_json(path)
    summary = data.get("boundary_summary") or {}
    item = block("Báo cáo phân pha trong reports", "athletics", "sprint_start", path, "phase_eval_model",
                 "Báo cáo OOF theo HLV, dung sai ghi trong tệp",
                 f"Dung sai ±{data.get('tolerance_frames')} frame. MAE theo mốc ghép được.",
                 "Tệp nguồn thiếu mã phiên bản mô hình; kết quả được trình bày riêng.",
                 rows=[[phase_label(k), s.get("n_truth"), s.get("n"), s.get("mae"), percent(s.get("within_tol_all")),
                        s.get("missed"), s.get("spurious")] for k, s in summary.items()],
                 headers=["Mốc", "N nhãn", "N ghép", "MAE frame", "Trong dung sai (%)", "Bỏ sót", "Thừa"])
    item["metrics"] = [metric("Số clip", data.get("n_clips"), "clip", data.get("n_clips"))]
    return item


def source_date(raw):
    value = raw.get("scored_at") or raw.get("created_at")
    return str(value) if value is not None else None


def badminton_evidence(root, warnings):
    directory = root / "Output"
    summary = directory / "_tong_hop"
    source = summary / "evaluation.csv"
    scores = read_csv(source) if source.is_file() else []
    if not scores:
        warnings.append(f"Chưa có dữ liệu Leave-One-Video-Out tại {source}")
    document = root / "docs/RESULTS.md"
    method_path = root / "docs/METHOD.md"
    method_source = str(method_path) if method_path.is_file() else None
    if method_source is None:
        warnings.append(f"Chưa tìm thấy tài liệu phương pháp Cầu lông tại {method_path}")
    logs = {}
    for path in sorted(directory.glob("*/report.json")):
        try:
            data = read_json(path)
        except (OSError, ValueError) as error:
            warnings.append(f"Không đọc được báo cáo {path.name}: {error}")
            continue
        key = (data.get("exercise"), data.get("video"))
        if all(key) and (key not in logs or (source_date(data) or "", path.parent.name) >
                         (source_date(logs[key][1]) or "", logs[key][0].parent.name)):
            logs[key] = path, data
    blocks = []
    for exercise in ("ready", "serve"):
        ref_path = root / "Reference" / f"{exercise}.json"
        reference = read_json(ref_path) if ref_path.is_file() else {}
        notes = ("Tập chọn có video HLV được chấm Leave-One-Video-Out. Video học viên ngoài tập xây chuẩn "
                 "được engine chấm bằng chuẩn đầy đủ.")
        item = block("Đối chiếu theo video tham chiếu", "badminton", exercise, source, "_tong_hop/evaluation.csv",
                     "Leave-One-Video-Out / video ngoài tập chuẩn", notes,
                     f"{NO_BADMINTON_TRUTH} Mỗi lượt LOO dùng các video HLV còn lại làm chuẩn.",
                     document=str(document), method_source=method_source,
                     headers=["Video", "Vai trò", "Tập xây chuẩn", "Phương thức", "Video chuẩn", "Điểm kỹ thuật", "Trạng thái"],
                     rows=[])
        evaluation = [row for row in scores if row.get("exercise") == exercise]
        for r in evaluation:
            item["rows"].append([r["video"], r.get("role"), r.get("in_reference"), r.get("mode"),
                                 number(r.get("ref_videos")), number(r.get("score")), r.get("status")])
        item["metrics"] = [metric("Video chuẩn theo tệp tham chiếu", reference.get("n_videos"), "video"),
                           metric("Video trong bảng đánh giá", len(evaluation) if scores else None, "video", len(evaluation)),
                           metric("Video đánh giá độc lập có nhãn", None, "video"),
                           metric("MAE điểm", None, "điểm"), metric("Precision lỗi", None, "%"),
                           metric("Recall lỗi", None, "%"), metric("F1 lỗi", None, "%"),
                           metric("Precision phân đoạn", None, "%"), metric("Recall phân đoạn", None, "%")]
        item["reference"] = {"source": str(ref_path), "videos": reference.get("built_from") or [],
                             "date": reference.get("built_on")}
        item["chart_rows"] = [{"video": r["video"], "role": r.get("role"), "score": number(r.get("score"))}
                              for r in evaluation]
        blocks.append(item)

        stored = [(p, d) for (key, _), (p, d) in logs.items() if key == exercise]
        history = block("Điểm và phân đoạn trong báo cáo engine", "badminton", exercise, directory, "Output/report.json",
                        "Điểm kỹ thuật do engine xuất từ báo cáo mới nhất mỗi video",
                        "Gộp theo tên video và bài tập. Dùng scored_at khi có, rồi tên thư mục. Nguồn mỗi hàng là report.json.",
                        "Các đoạn do engine đề xuất còn cần kiểm chứng bằng nhãn thời gian độc lập.",
                        document=str(document), method_source=method_source,
                        headers=["Video", "Vai trò", "Dùng dựng chuẩn", "Điểm tổng",
                        "Trạng thái", "Đoạn đề xuất", "Đơn vị bị giới hạn điểm"], rows=[], paths=[],
                        phase_scores={}, chart_rows=[])
        phase_values = defaultdict(list)
        for path, data in stored:
            score = data.get("score") or {}
            segments = data.get("segmentation") or {}
            units = score.get("units")
            capped = None
            if isinstance(units, list) and any("critical" in unit for unit in units):
                capped = 0
                for unit in units:
                    before = number(unit.get("score_before_faults", unit.get("score")))
                    raw = number(unit.get("raw_score"))
                    capped += int(bool(unit.get("critical")) and before is not None and raw is not None and raw > before)
            for unit in units or []:
                for key, phase in (unit.get("phases") or {}).items():
                    score_value = number(phase.get("score"))
                    if score_value is not None:
                        phase_values[key].append(score_value)
            raw_segments = segments.get("reps" if exercise == "serve" else "episodes")
            in_ref = (data.get("reference") or {}).get("in_sample")
            history["rows"].append([data["video"], data.get("role"), in_ref, number(score.get("overall")),
                                    data.get("status"), len(raw_segments) if isinstance(raw_segments, list) else None, capped])
            history["paths"].append(str(path))
            history["chart_rows"].append({"video": data["video"], "role": data.get("role"), "score": number(score.get("overall"))})
        history["phase_scores"] = {key: {"mean": mean_available(vals), "n": len(vals)} for key, vals in phase_values.items()}
        hist_n = len(stored)
        history["metrics"] = [metric("Video đã phân tích", hist_n if logs else None, "video", hist_n if logs else None)]
        for name, field, values in (
            ("Video HLV", "role", {"coach"}),
            ("Video học viên", "role", {"trainee"}),
            ("Video được chấm", "status", {"SCORED"}),
            ("Video thiếu dữ liệu", "status", {"NO_UNITS", "NO_PERSON", "INSUFFICIENT_DATA"}),
        ):
            known = [data[field] for _, data in stored if data.get(field)]
            history["metrics"].append(metric(name, sum(value in values for value in known) if known else None,
                                             "video", len(known) if known else None))
        for key, value in history["phase_scores"].items():
            history["metrics"].append(metric(f"Điểm pha {key}", value["mean"], "điểm", value["n"]))
        history["images"] = [str(summary / image) for image in ("scores_overview.png", f"reference_bands_{exercise}.png", "coverage_heatmap_final.png")
                             if (summary / image).is_file()]
        blocks.append(history)
    return blocks


def _engine_version(path):
    if path.is_file():
        module = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in module.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__version__" for t in node.targets):
                if isinstance(node.value, ast.Constant):
                    return str(node.value.value)
    return None


def version_comparison(evaluated_config, active_config, active_pose, original_pose=None):
    reasons = []
    if evaluated_config and active_config and evaluated_config != active_config:
        reasons.append("SHA-256 cấu hình Sprint đang dùng khác bản đánh giá.")
    if active_pose == PUBLIC_BODY7:
        reasons.append("Checkpoint vận hành là RTMPose-M Body7 dùng để kiểm thử tương thích.")
    elif original_pose and active_pose and original_pose != active_pose:
        reasons.append("SHA-256 checkpoint đang dùng khác bản đánh giá.")
    if reasons:
        return {"level": "different", "text": MODEL_MISMATCH, "reasons": reasons}
    if not (active_pose and original_pose and evaluated_config and active_config):
        return {"level": "unknown", "text": "Thiếu dấu vết để xác nhận cấu hình và checkpoint trùng với đợt kiểm định.",
                "reasons": ["Báo cáo điểm V3.2 chỉ công bố SHA-256 của YAML nếu có phụ lục."]}
    return {"level": "matched", "text": "SHA-256 cấu hình và checkpoint khớp với bản ghi kiểm định.", "reasons": []}


def read_verification(settings, storage):
    from ..engines.badminton_engine import BadmintonEngine
    from ..engines.sprint_engine import SprintEngine

    db = Database(storage)
    sprint = SprintEngine(settings, storage)
    badminton = BadmintonEngine(settings, storage)
    warnings = []
    def load(source, action, fallback):
        try:
            return action()
        except (OSError, ValueError, TypeError, KeyError, SyntaxError, csv.Error, yaml.YAMLError) as error:
            warnings.append(f"{source} · {error}")
            return fallback

    registry_path = sprint.registry() / "registry.json"
    registry = load(registry_path, lambda: read_json(registry_path), {})
    source_config = load(sprint.system_config(), lambda: read_yaml(sprint.system_config()), {})
    sport_yaml = sprint.sport_config(source_config)
    onnx, yolo = sprint.paths(source_config)
    document, report = load(sprint.root, lambda: discover_score_report(sprint.root), (None, ""))
    blocks = []
    if document:
        blocks.extend(load(document, lambda: sprint_scores(document, report, warnings), []))
    else:
        warnings.append("Chưa tìm thấy báo cáo V3.2 có diem.csv.")
    blocks.extend(load(registry_path, lambda: sprint_boundaries(sprint.registry(), registry, warnings), []))
    for action in (sprint_boundary_review, sprint_legacy_boundaries):
        item = load(sprint.root, lambda: action(sprint.root), None)
        if item:
            blocks.append(item)
    blocks.extend(load(badminton.root / "Output", lambda: badminton_evidence(badminton.root, warnings), []))
    refs = {}
    for exercise in ("ready", "serve"):
        ref_path = active_reference(db, exercise) or badminton.root / "Reference" / f"{exercise}.json"
        ref = load(ref_path, lambda: read_json(ref_path), {})
        refs[exercise] = {"sha": fingerprint(ref) if ref else None, "source": str(ref_path),
                          "n": ref.get("n_videos"), "date": ref.get("built_on")}
    def hash_existing(path):
        return load(path, lambda: file_hash(path), None) if path.is_file() else None

    config_sha, pose_sha = hash_existing(sport_yaml), hash_existing(onnx)
    evaluated_sha = next((b.get("config_sha256") for b in blocks if b.get("phases") is not None), None)
    pose_config = source_config.get("pose_backend_kwargs") or {}
    badminton_version_source = badminton.root / "badminton3d/__init__.py"
    badminton_config = load(badminton.config_path(), lambda: read_yaml(badminton.config_path()), {})
    phase_checkpoint = sprint.registry() / Path(((registry.get("versions") or {}).get("v5") or {}).get("model", "v5.joblib")).name
    version = {"sprint_model": registry.get("current"), "registered_models": sorted((registry.get("versions") or {}).keys()),
               "sprint_config": config_sha, "evaluated_config": evaluated_sha,
               "sprint_pose": pose_sha, "sprint_pose_path": str(onnx), "yolo_sha": hash_existing(yolo),
               "yolo_path": str(yolo), "phase_sha": hash_existing(phase_checkpoint),
               "phase_path": str(phase_checkpoint), "pose_backend": source_config.get("pose_backend"),
               "tracker": pose_config.get("tracker_yaml"), "sprint_config_path": str(sport_yaml), "registry": str(registry_path),
               "badminton_model": load(badminton_version_source, lambda: _engine_version(badminton_version_source), None),
               "badminton_source": str(badminton_version_source),
               "badminton_pose": hash_existing(badminton.model_path(badminton_config)), "references": refs}
    attempts = []
    for path in sorted((db.storage / "verification_attempts").glob("*.json"), reverse=True):
        record = load(path, lambda: read_json(path), {})
        if record.get("status") == "FAILED":
            record["source"] = str(path)
            attempts.append(record)
    return {"blocks": blocks, "sessions": recorded_sessions(db), "attempts": attempts, "warnings": warnings,
            "versions": version, "comparison": version_comparison(evaluated_sha, config_sha, pose_sha)}


def matches(record, filters):
    return all(value is None or (record.get(key) or "") == value for key, value in filters.items())

