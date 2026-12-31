from pathlib import Path
import shutil

import yaml

from .base_engine import BaseEngine
from ..core.config_manager import atomic_text, read_json, read_yaml
from ..core.result_schema import AnalysisResult, Finding, file_hash, fingerprint, write_json
from ..database.connection import Database
from ..database.repositories import active_reference, set_reference


MODEL = "MediaPipe Pose Landmarker 3D"
CAP = {"manual_segmentation": False, "capture": True, "multiple_repetitions": True,
       "overlay": True, "snapshots": True}


def reference_range(row):
    center, tol = row.get("center"), row.get("tol")
    limits = {"center": center, "tolerance": tol}
    if center is not None and tol is not None:
        limits.update(min=center - tol, max=center + tol)
    if row.get("threshold") is not None:
        limits["threshold"] = row["threshold"]
    return limits if any(v is not None for v in limits.values()) else None


def normalize_badminton(request, raw, directory, snapshot):
    exercise = request["exercise"]
    score = raw.get("score") or {}
    segmentation = raw.get("segmentation") or {}
    status = raw.get("status", "INSUFFICIENT_DATA")
    result = AnalysisResult(
        request["uid"], "badminton", exercise, request["student_id"],
        model_name=MODEL, model_version=snapshot.get("model_version"),
        config_version=snapshot.get("config_version"), reference_version=snapshot.get("reference_version"),
        recorded_at=request.get("recorded_at"), notes=request.get("notes", ""),
        status=status, overall_score=score.get("overall"), grade=score.get("grade"),
        processing_time_s=raw.get("processing_time_s"), video_metadata=request.get("video_metadata", {}),
        reference=snapshot.get("reference_summary") or raw.get("reference", {}),
        quality={**(raw.get("quality") or {}), "video_qc": raw.get("video_qc"),
                 "segmentation": segmentation, "fault_metrics": raw.get("fault_metrics"),
                 "scored_seconds": score.get("scored_seconds"), "racket_hand": raw.get("racket_hand"),
                 "engine_session_uid": raw.get("session_uid")},
        warnings=list(raw.get("warnings") or []))
    if raw.get("message"):
        result.warnings.append(raw["message"])
    if exercise == "serve":
        result.warnings.append("Mốc chạm cầu được ước lượng từ chuyển động cơ thể.")
    errors = {(e.get("phase"), e["feature"]): e for e in score.get("errors", [])}
    units = score.get("units", [])
    for unit in units:
        uid = unit["id"]
        detail = {k: v for k, v in unit.items() if k not in ("phases", "features", "faults")}
        before_penalty = unit.get("score_before_faults", unit.get("score"))
        raw_score = unit.get("raw_score")
        if unit.get("critical") and raw_score is not None and before_penalty is not None and before_penalty < raw_score:
            detail["capped_to"] = before_penalty
        result.repetitions.append(detail)
        groups = list(unit.get("phases", {}).items()) if exercise == "serve" else [(None, unit)]
        for phase, block in groups:
            if phase:
                result.phases.append({k: v for k, v in block.items() if k != "features"}
                                     | {"phase": phase, "repetition": uid})
            for row in block.get("features", []):
                tag = {"OK": "ok", "HIGH": "technique_error", "LOW": "technique_error"}.get(row.get("status"), "not_assessed")
                if unit.get("score") is None and tag == "technique_error":
                    tag = "not_assessed"
                err = errors.get((phase, row["feature"]), {})
                if row.get("dev") is not None and err.get("dev") is not None and (row["dev"] > 0) != (err["dev"] > 0):
                    err = {}
                frame = err.get("pause_frame")
                bounds = block.get("frames", [])
                snapshot_file = err.get("snapshot_path")
                if not (frame is not None and bounds and bounds[0] <= frame <= bounds[1]):
                    frame = None
                    snapshot_file = None
                result.features.append({**row, "phase": phase, "repetition": uid})
                result.findings.append(Finding(
                    row["feature"], row.get("label", row["feature"]), phase, uid,
                    value=row.get("value"), reference=reference_range(row), unit=row.get("unit"),
                    deviation=row.get("dev"), direction=row.get("status") if tag == "technique_error" else None,
                    severity=row.get("severity") if tag == "technique_error" else None,
                    score=row.get("score"), advice=err.get("advice") if tag == "technique_error" else None,
                    frame=frame, snapshot=snapshot_file, confidence=row.get("rel"), status=tag,
                    representative=frame is not None))
        for fault in unit.get("faults", []):
            result.findings.append(Finding(
                fault["feature"], fault["label"], fault.get("phase"), uid, value=fault.get("value"),
                reference=reference_range(fault), unit=fault.get("unit"),
                severity=fault.get("severity"), points_affected=fault.get("penalty"), advice=fault.get("advice"),
                frame=fault.get("pause_frame"), snapshot=fault.get("snapshot_path"),
                status="warning" if fault["feature"] == "heel_lift" or unit.get("score") is None else "technique_error"))
    if not units:
        if exercise == "ready":
            for index, (start, end, duration) in enumerate(segmentation.get("episodes", []), 1):
                result.repetitions.append({"id": index, "frames": [start, end], "duration_s": duration, "score": None})
        else:
            for index, rep in enumerate(segmentation.get("reps", []), 1):
                result.repetitions.append({"id": index, "frames": [rep["prep_start"], rep["end"]], "score": None})
                for key, window in rep.get("phases", {}).items():
                    result.phases.append({"phase": key, "frames": window, "repetition": index, "score": None})
    for error in score.get("errors", []):
        result.findings.append(Finding(
            error["feature"], error["label"], error.get("phase"), value=error.get("value"),
            reference=reference_range(error), unit=error.get("unit"), deviation=error.get("dev"),
            direction=error.get("direction"), severity=error.get("severity"), score=error.get("score"),
            points_affected=error.get("lost_points"), advice=error.get("advice"),
            frame=error.get("pause_frame"), snapshot=error.get("snapshot_path"),
            status="warning" if error["feature"] == "heel_lift" else "technique_error",
            aggregate=True, representative=True))
    for key, path in (raw.get("files") or {}).items():
        if key != "report_json" and (Path(directory) / path).is_file():
            result.artifacts[key] = path
    return result


class BadmintonEngine(BaseEngine):
    root_key = "badminton_root"
    exercises = ("ready", "serve")
    capabilities = CAP

    def config_path(self):
        local = self.storage / "config/badminton3d.yaml"
        return local if local.is_file() else self.root / "config/badminton3d.yaml"

    def reference_path(self, exercise):
        return active_reference(Database(self.storage), exercise) or self.root / "Reference" / f"{exercise}.json"

    def model_path(self, cfg):
        return self.path_option("badminton_model", cfg.get("pose", {}).get("model_path", "models/pose_landmarker_full.task"))

    def check_environment(self, exercise):
        path = self.config_path()
        cfg = read_yaml(path) if path.is_file() else {}
        engine = self.root / "badminton3d/runner.py"
        files = {"engine": engine, "cấu hình": path, "mô hình pose": self.model_path(cfg)}
        if exercise:
            files["chuẩn HLV"] = self.reference_path(exercise)
        dependencies = ["mediapipe", "cv2", "numpy", "pandas", "scipy", "matplotlib", "yaml"]
        if cfg.get("pose", {}).get("detector") == "yolo_onnx":
            files["mô hình dò người"] = self.root / cfg["pose"]["yolo_model"]
        init = self.root / "badminton3d/__init__.py"
        version = None
        if init.is_file():
            for line in init.read_text(encoding="utf-8").splitlines():
                if line.startswith("__version__"):
                    version = line.split("=", 1)[1].strip().strip("\"'")
        return self.environment(MODEL, version, "CPU", dependencies, files)

    def load_model(self, directory):
        self.enter()
        from badminton3d.config import load_config
        cfg = load_config(str(self.config_path()))
        cfg["pose"]["model_path"] = str(self.model_path(cfg))
        if cfg["pose"].get("detector") == "yolo_onnx":
            cfg["pose"]["yolo_model"] = str(self.root / cfg["pose"]["yolo_model"])
        return cfg

    def analyze(self, request, directory, progress):
        exercise = request["exercise"]
        self.require_environment(exercise)
        cfg = self.load_model(directory)
        from badminton3d.runner import process_video
        from badminton3d import __version__
        ref = read_json(self.reference_path(exercise))
        video = directory / request["input"]
        annotation = dict(request.get("annotation") or {})
        hand = request.get("hand")
        if hand not in ("left", "right"):
            raise ValueError("Hãy chọn tay cầm vợt trái hoặc phải thủ công trước khi chấm.")
        if hand in ("left", "right"):
            annotation["racket_hand"] = hand
        if request.get("roi"):
            annotation["person_roi"] = request["roi"]
        if annotation:
            write_json(video.with_suffix(".json"), annotation)
        cfg_for_hash = {k: v for k, v in cfg.items() if k != "_path"}
        cfg_for_hash["pose"] = {**cfg["pose"], "model_path": file_hash(cfg["pose"]["model_path"])}
        snapshot = {"engine_config": cfg, "reference": ref, "model_version": __version__,
                    "config_version": fingerprint(cfg_for_hash), "reference_version": fingerprint(ref),
                    "reference_summary": {k: ref.get(k) for k in ("built_from", "n_videos", "built_on", "meta")},
                    "annotation": annotation, "video_sha256": request["video_sha256"],
                    "pose_model_sha256": cfg_for_hash["pose"]["model_path"]}
        atomic_text(directory / "config_snapshot.yaml", yaml.safe_dump(snapshot, allow_unicode=True))
        force_pose = request.get("force_pose", True)
        if not force_pose:
            self.restore_pose_cache(directory, snapshot)
        progress("Trích pose, phân đoạn, chấm và dựng overlay")
        raw, context = process_video(str(video), cfg, str(directory.parent), str(self.reference_path(exercise).parent),
                                     render=True, force_pose=force_pose, reference=ref, exercise=exercise,
                                     session_uid=directory.name, recorded_at=request.get("recorded_at"))
        # Preserve the exact JSON emitted by the engine before Desktop writes report.json.
        raw_path = directory / "report.json"
        raw_path.replace(directory / "raw_result.json")
        raw = read_json(directory / "raw_result.json")
        if context is not None and not context.pose.detected.any():
            raw_for_ui = {**raw, "status": "NO_PERSON", "score": None}
        else:
            raw_for_ui = raw
        return self.normalize_result(request, raw_for_ui, directory, snapshot), raw

    def normalize_result(self, request, raw, directory, snapshot):
        return normalize_badminton(request, raw, directory, snapshot)

    @staticmethod
    def restore_pose_cache(directory, snapshot):
        for candidate in directory.parent.glob("*/config_snapshot.yaml"):
            cache = candidate.with_name("pose.csv")
            if candidate.parent == directory or not cache.is_file() or not candidate.with_name("report.json").is_file():
                continue
            try:
                saved = read_yaml(candidate)
                matches = (saved.get("video_sha256") == snapshot["video_sha256"]
                           and saved.get("pose_model_sha256") == snapshot["pose_model_sha256"]
                           and saved.get("engine_config", {}).get("pose") == snapshot["engine_config"]["pose"]
                           and saved.get("annotation", {}).get("person_roi") == snapshot["annotation"].get("person_roi"))
                if matches:
                    shutil.copyfile(cache, directory / "pose.csv")
                    return
            except (OSError, ValueError, yaml.YAMLError):
                continue

    def build_reference(self, exercise, videos, progress):
        self.require_environment(None)
        directory = self.storage / "references"
        directory.mkdir(parents=True, exist_ok=True)
        cfg = self.load_model(directory)
        from badminton3d.analyze import build_context, load_annotation
        from badminton3d.pose_io import extract_pose
        from badminton3d.reference import build_reference
        from badminton3d.signals import view_yaw_deg
        units, hands, yaws = {}, {}, {}
        for item in videos:
            path = (self.storage / item["path"]).resolve()
            name = item["source_name"]
            if name in units:
                raise ValueError(f"Hai video tham chiếu cùng tên: {name}")
            progress(f"Trích pose video HLV {name}")
            annotation = load_annotation(str(path))
            if path.with_suffix(".events.json").is_file() and not annotation:
                annotation = read_json(path.with_suffix(".events.json"))
            pose = extract_pose(str(path), cfg["pose"]["model_path"], cfg["pose"], roi=annotation.get("person_roi"))
            hand = item.get("racket_hand")
            if hand not in ("left", "right"):
                hand = annotation.get("racket_hand")
            if hand not in ("left", "right"):
                raise ValueError(f"Chọn tay trái hoặc tay phải thủ công cho video HLV {name}.")
            ctx = build_context(pose, cfg, exercise, hand,
                                annotation.get("serve_windows_s"))
            if not ctx.units:
                continue
            units[name] = ctx.units
            if ctx.arm:
                hands[name] = ctx.arm["side"]
            yaws[name] = round(view_yaw_deg(ctx.clean), 1)
        if not units:
            raise ValueError("Không có video HLV nào đủ đoạn để dựng chuẩn.")
        ref = build_reference(exercise, units, cfg, {"arm_side": hands, "view_yaw_deg": yaws,
                              "video_sha256": {v["source_name"]: v["content_hash"] for v in videos if v["source_name"] in units}})
        version = fingerprint(ref)
        path = directory / version / f"{exercise}.json"
        write_json(path, ref)
        set_reference(Database(self.storage), exercise, version, path)
        return {"version": version, "used": list(units), "skipped": [v["source_name"] for v in videos if v["source_name"] not in units]}

