from pathlib import Path
from time import perf_counter

import yaml

from .base_engine import BaseEngine
from ..core.config_manager import atomic_text, read_json, read_yaml
from ..core.result_schema import AnalysisResult, Finding, file_hash, fingerprint, json_data, write_json
from ..core.sport_registry import SPRINT_PHASES


MODEL = "RTMPose-M · YOLO/ByteTrack · LightGBM/HSMM"
CAP = {"manual_segmentation": True, "capture": True, "multiple_repetitions": False,
       "overlay": True, "snapshots": True}
REFERENCE_NOTE = "Tham khảo — Không tính vào điểm tổng"


def allow_absent_phases(extractor, absent):
    """Bridge the upstream four-window extractor to its scorer's missing-summary branch."""
    if not absent:
        return
    names = dict(zip(SPRINT_PHASES, ("_build_into_position_summary", "_build_set_position_summary",
                                    "_build_explosive_start_summary", "_build_drive_phase_summary")))
    for phase in absent:
        setattr(extractor, names[phase], lambda *args, **kwargs: None)
    original = extractor.extract_sprint_start_from_windows

    def extract(sequence, fps, windows, front_leg_hint=None):
        placeholders = dict.fromkeys(absent, (-1, -1))
        return original(sequence, fps, {**placeholders, **windows}, front_leg_hint=front_leg_hint)

    extractor.extract_sprint_start_from_windows = extract


def normalize_sprint(request, raw, directory, snapshot):
    phases = snapshot.get("reviewed_phases", {})
    cfg = snapshot["sport_config"]
    weights = cfg.get("phase_weights", {})
    refs = snapshot.get("reference_models", {})
    result = AnalysisResult(
        request["uid"], "athletics", "sprint_start", request["student_id"],
        model_name=MODEL, model_version=snapshot.get("model_version"),
        config_version=snapshot.get("config_version"), reference_version=snapshot.get("reference_version"),
        status="SCORED" if raw["overall_score"] is not None else "INSUFFICIENT_DATA",
        overall_score=raw["overall_score"], video_metadata=request.get("video_metadata", {}),
        recorded_at=request.get("recorded_at"), notes=request.get("notes", ""),
        processing_time_s=snapshot.get("processing_time_s"),
        reference=snapshot.get("reference_summary", {}),
        quality={"flags": raw["quality_flags"], "score_confidence": raw["score_confidence"],
                 "phases_scored": raw["n_phases_scored"], "phase_source": raw["phase_source"],
                 "pose": snapshot.get("pose_quality"), "review": snapshot.get("review")},
        warnings=list(snapshot.get("warnings", [])))
    result.warnings.extend(k for k, active in raw["quality_flags"].items() if active)
    events = {(e["phase"], item["row_index"]): e["frame"] for e in snapshot.get("events", [])
              for item in e["items"]}
    for phase in raw["sub_phase_order"]:
        block = raw["sub_phase_results"].get(phase) or {}
        detail = block.get("result") or {}
        report = detail.get("score_report") or {}
        feedback = detail.get("feedback") or {}
        row = phases.get(phase)
        weight = weights.get(phase)
        result.phases.append({"phase": phase, "score": report.get("overall_score"), "weight": weight,
                              "frames": [row["start_frame"], row["end_frame"]] if row else None,
                              "status": "absent" if row is None else "reference" if weight == 0 else
                              "scored" if block.get("is_scored") else "not_assessed",
                              "reason": block.get("skip_reason") if row else None,
                              "note": REFERENCE_NOTE if weight == 0 else None})
        phase_scores = {f["feature_key"]: f for f in report.get("feature_scores", [])}
        model = refs.get(phase, {})
        ref_ranges = {**model.get("static_ranges", {}), **model.get("phase_ranges", {}),
                      **model.get("trend_ranges", {})}
        for index, item in enumerate(feedback.get("items", [])):
            key = item["feature_key"]
            measured = phase_scores.get(key, {})
            result.features.append({**measured, "phase": phase, "feature": key})
            kind = item.get("error_type")
            status = {"measurement_error": "measurement_error", "insufficient_data": "not_assessed",
                      "technique_error": "technique_error"}.get(kind)
            if not status:
                status = "ok" if item["status_symbol"] == "✓" else "reference" if item["level"] == "INFO" else "review"
            bounds = ref_ranges.get(key, {})
            center, spread = bounds.get("center"), bounds.get("spread")
            ref = {"center": item.get("reference_center"),
                   "min": center - spread if center is not None and spread is not None else None,
                   "max": center + spread if center is not None and spread is not None else None,
                   "tolerance": measured.get("tolerance")}
            frame = events.get((phase, index))
            image = f"snapshots/{phase}_{frame}.png" if frame is not None else None
            result.findings.append(Finding(
                key, item["display_name"], phase, value=item.get("student_value"),
                reference=ref, unit=item.get("unit"), deviation=measured.get("deviation"),
                direction=measured.get("error_hint") or None,
                severity={"⚠": "Cảnh báo", "✗": "Lỗi"}.get(item["status_symbol"]),
                score=measured.get("score_0_100"), advice=item.get("message"), frame=frame,
                snapshot=image if image and (directory / image).is_file() else None,
                confidence=item.get("error_confidence"), status=status, representative=frame is not None))
        known = {item["feature_key"] for item in feedback.get("items", [])}
        for key in report.get("unscored_features", []):
            if key not in known:
                result.findings.append(Finding(key, key, phase))
        result.warnings.extend(feedback.get("quality_flags", []))
    for key, name in (("overlay", "overlay.mp4"), ("pose_json", "pose.json"),
                      ("phase_review", "reviewed.phases.json"), ("proposal", "proposal.json"),
                      ("angles_csv", "angles.csv")):
        if (directory / name).is_file():
            result.artifacts[key] = name
    return result


class SprintEngine(BaseEngine):
    root_key = "sprint_root"
    exercises = ("sprint_start",)
    capabilities = CAP

    def registry(self):
        return self.path_option("sprint_phase_registry", "models/phase_segmenter")

    def system_config(self):
        return self.root / "config/system_config.yaml"

    def paths(self, cfg):
        kw = cfg.get("pose_backend_kwargs", {})
        return (self.path_option("sprint_onnx", kw.get("rtmpose_onnx", "weights/rtmpose-m.onnx")),
                self.path_option("sprint_yolo", kw.get("yolo_weights", "weights/yolo11n.pt")))

    def sport_config(self, cfg):
        return self.root / cfg.get("sport_config_dir", "config/sport_configs") / "sprint_start.yaml"

    def check_environment(self, exercise):
        path = self.system_config()
        cfg = read_yaml(path) if path.is_file() else {}
        onnx, yolo = self.paths(cfg)
        registry = self.registry() / "registry.json"
        metadata = read_json(registry) if registry.is_file() else {}
        version = "v5" if "v5" in metadata.get("versions", {}) else None
        current = metadata.get("versions", {}).get(version, {})
        paths = {"engine": self.root / "core/pipeline.py", "cấu hình": path,
                 "chuẩn V3.2": self.sport_config(cfg), "RTMPose-M": onnx, "YOLO": yolo,
                 "registry phân pha": registry,
                 "LightGBM V5": self.registry() / current.get("model", "v5.joblib"),
                 "metadata phân pha": self.registry() / current.get("meta", "v5.meta.json")}
        deps = ["cv2", "numpy", "scipy", "pandas", "yaml", "joblib", "sklearn", "lightgbm",
                "onnxruntime", "ultralytics", "torch", "lap", "PIL"]
        status = self.environment(MODEL, version, self.settings["device"], deps, paths)
        if version is None:
            status["warnings"].append("Registry chưa đăng ký LightGBM v5.")
            status["ready"] = False
        return status

    def load_model(self, directory):
        self.enter()
        from core.pipeline import Pipeline
        cfg = read_yaml(directory / "system_config.yaml")
        pipeline = Pipeline.from_config(str(directory / "system_config.yaml"), sport="sprint_start")
        return pipeline, cfg

    def validate_yaml(self, path):
        self.enter()
        from gui_app.services.config_service import ConfigService
        service = ConfigService(Path(path))
        errors, warnings = service.validate()
        if service.cfg.sport != "sprint_start":
            errors.append("YAML phải khai báo sport: sprint_start.")
        return {"errors": errors, "warnings": warnings, "min_fps": service.min_fps}

    def prepare(self, request, directory, progress):
        if not request.get("manual_fallback"):
            self.require_environment("sprint_start")
        cfg = read_yaml(self.system_config())
        if cfg.get("pose_backend") != "rtmpose":
            raise ValueError("Sprint Desktop yêu cầu cấu hình pose_backend: rtmpose.")
        source_sport = Path(request["sport_yaml"]) if request.get("sport_yaml") else self.sport_config(cfg)
        validation = self.validate_yaml(source_sport)
        if validation["errors"]:
            raise ValueError(" · ".join(validation["errors"]))
        reference_source = self.root / cfg.get("reference_model_dir", "data/reference_models")
        local_refs = directory / "reference_models"
        local_refs.mkdir(exist_ok=True)
        for path in reference_source.glob("sprint_start_*.json"):
            atomic_text(local_refs / path.name, path.read_text(encoding="utf-8"))
        atomic_text(directory / "sprint_start.yaml", source_sport.read_text(encoding="utf-8"))
        onnx, yolo = self.paths(cfg)
        device = self.settings["device"]
        cfg["pose_backend_kwargs"].update(rtmpose_onnx=str(onnx), yolo_weights=str(yolo),
                                          rtmpose_device="cuda" if device.startswith("cuda") else "cpu",
                                          yolo_device=device)
        cfg.update(sport_config_dir=str(directory), reference_model_dir=str(local_refs),
                   phases_dir=str(directory), phases_auto_dir=str(directory / "auto"), use_manual_phases=True)
        cfg["phase_segmenter"] = {**cfg.get("phase_segmenter", {}), "manual_phases_dir": str(directory),
                                  "phases_auto_dir": str(directory / "auto"), "allow_auto_unreviewed": False}
        atomic_text(directory / "system_config.yaml", yaml.safe_dump(cfg, allow_unicode=True))
        pipeline, _ = self.load_model(directory)
        if device.startswith("cuda"):
            import onnxruntime
            import torch
            if "CUDAExecutionProvider" not in onnxruntime.get_available_providers() or not torch.cuda.is_available():
                raise RuntimeError("CUDA chưa khả dụng cho RTMPose và YOLO. Chọn CPU hoặc cài môi trường GPU phù hợp.")
        from render_overlay import save_pose_cache
        from core.phase_resolver import _pose_array
        from core.side_mapping import majority_front_leg
        from stage3_features.phase_model.inference.phase_segmenter import PhaseSegmenter

        meta = request["video_metadata"]
        started = perf_counter()
        progress("Đang trích pose RTMPose-M và theo dõi người tập")
        poses = pipeline._extract_tracked(str(directory / request["input"]), meta["width"], meta["height"])
        detected = [p for p in poses if (p.conf > 0).any()]
        if not detected:
            raise ValueError("Không phát hiện người trong video.")
        save_pose_cache(str(directory / "pose.json"), poses)
        progress("Đang đề xuất mốc pha LightGBM / HSMM")
        side, vote = majority_front_leg(detected)
        smoothed = pipeline.smoother.process(poses)
        valid = [int(p.frame_idx) for p in smoothed]
        if not valid:
            raise ValueError("Pose không có khung hình hợp lệ sau khi lọc.")
        refs = json_data({k: v.to_dict() for k, v in pipeline.reference_models.items()})
        sport_cfg = read_yaml(directory / "sprint_start.yaml")
        model_files = {"rtmpose": file_hash(onnx), "yolo": file_hash(yolo)}
        try:
            phase_model = PhaseSegmenter.from_registry(self.registry(), version="v5")
            proposal = phase_model.propose(_pose_array(poses), meta["fps"], video_id=request["uid"])
            version_data = read_json(self.registry() / "registry.json")["versions"]["v5"]
            model_files.update(phase_model=file_hash(self.registry() / version_data["model"]),
                               phase_meta=file_hash(self.registry() / version_data["meta"]))
            version = proposal.model_version
            boundaries = [int(x) for x in proposal.boundaries]
            absent = [key for key, window in proposal.windows.items() if window is None]
            phase_meta = json_data(proposal.auto_meta())
        except Exception as error:
            if not request.get("manual_fallback"):
                raise
            version = None
            boundaries = [valid[len(valid) * i // 4] for i in range(4)] + [valid[-1] + 1]
            absent = list(SPRINT_PHASES)
            phase_meta = {"flags": [f"Cần đánh dấu pha thủ công ({type(error).__name__}: {error})"], "manual": True}
        identity = {k: v for k, v in cfg.items()
                    if k not in ("sport_config_dir", "reference_model_dir", "phases_dir", "phases_auto_dir", "phase_segmenter")}
        identity["pose_backend_kwargs"] = {k: v for k, v in cfg["pose_backend_kwargs"].items()
                                            if k not in ("rtmpose_onnx", "yolo_weights")}
        data = {"boundaries": boundaries, "absent": absent,
                "meta": phase_meta, "front_leg": side, "front_leg_vote": vote,
                "valid_frames": valid, "elapsed": perf_counter() - started}
        snapshot = {"engine_config": cfg, "sport_config": sport_cfg, "reference_models": refs,
                    "reference_summary": {"source": "Cấu hình Sprint Start V3.2 và ReferenceModel của engine",
                                          "details": str(source_sport)},
                    "model_version": version, "config_version": fingerprint([identity, sport_cfg, model_files]),
                    "reference_version": fingerprint(refs), "model_files": model_files, "video_sha256": request["video_sha256"],
                    "pose_quality": {"tracked_frames": len(detected), "usable_frames": len(valid),
                                     "video_frames": meta["frames"], "tracked_frame_pct": 100 * len(detected) / meta["frames"]}}
        atomic_text(directory / "config_snapshot.yaml", yaml.safe_dump(snapshot, allow_unicode=True))
        write_json(directory / "proposal.json", data)
        return data

    def analyze(self, request, directory, progress):
        review = request.get("review") or {}
        if not review.get("confirmed") or review.get("front_leg") not in ("left", "right"):
            raise ValueError("Cần duyệt mốc pha và xác nhận chân trước.")
        pipeline, cfg = self.load_model(directory)
        from core.phase_schema import PhaseSet, Rep, save_phases
        from render_overlay import load_pose_cache
        from gui_app.services.event_builder import build_events
        proposal = read_json(directory / "proposal.json")
        snapshot = read_yaml(directory / "config_snapshot.yaml")
        meta = request["video_metadata"]
        valid = set(proposal["valid_frames"])
        boundaries = review["boundaries"]
        absent = set(review["absent"])
        if not absent.issubset(SPRINT_PHASES):
            raise ValueError("Phát hiện mã pha vắng mặt không hợp lệ.")
        if len(boundaries) != 5 or boundaries != sorted(boundaries) or boundaries[0] < 0 or boundaries[-1] > meta["frames"]:
            raise ValueError("Mốc pha vượt phạm vi hoặc sai thứ tự.")
        windows = {}
        for index, phase in enumerate(SPRINT_PHASES):
            if phase in absent:
                continue
            start, end = boundaries[index], boundaries[index + 1] - 1
            if start not in valid or end not in valid or start > end:
                raise ValueError(f"Pha {phase} cần mốc đầu và cuối nằm trong các khung pose hợp lệ ({start}–{end}).")
            windows[phase] = (start, end)
        if not windows:
            raise ValueError("Chọn ít nhất một pha hiện diện.")
        origin = "manual" if proposal["meta"].get("manual") else "auto_reviewed"
        phase_set = PhaseSet(video=Path(request["input"]).name, fps=meta["fps"], total_frames=meta["frames"],
                             reps=[Rep.from_windows(windows)], marked_by=origin,
                             auto_meta=proposal["meta"], review=review, extra={"front_leg_override": review["front_leg"]})
        phase_path = directory / "reviewed.phases.json"
        save_phases(phase_path, phase_set, validate=True)
        started = perf_counter()
        poses = load_pose_cache(str(directory / "pose.json"))
        allow_absent_phases(pipeline.extractor, absent)
        progress("Chấm điểm theo các pha đã xác nhận")
        score = pipeline.process_sprint_start_sequence(poses, fps=meta["fps"], video_id=request["uid"],
                                                       phases_path=str(phase_path))
        if score.needs_review or not score.phase_source.startswith(origin + ":"):
            raise ValueError(f"Engine chưa chấp nhận mốc đã duyệt ({score.phase_source}).")
        events, warnings = build_events(score, windows, include_warn=True)
        from stage3_features.normalizer import to_dataframe
        normal = pipeline.extractor.normalizer.normalize_sequence(pipeline.smoother.process(poses), front_side_hint=review["front_leg"])
        to_dataframe(normal).to_csv(directory / "angles.csv", index=False)
        warnings.extend(phase_set.warnings())
        progress("Dựng video overlay và ảnh xem lại")
        try:
            self.render(directory, request, score, poses, windows, events)
        except (OSError, ValueError, RuntimeError) as exc:
            warnings.append(f"Xuất overlay gặp lỗi: {exc}")
        raw = json_data(score)
        snapshot.update(review=review, reviewed_phases=phase_set.to_dict()["phases"], events=json_data(events),
                        warnings=warnings, processing_time_s=proposal["elapsed"] + perf_counter() - started)
        atomic_text(directory / "config_snapshot.yaml", yaml.safe_dump(snapshot, allow_unicode=True))
        return self.normalize_result(request, raw, directory, snapshot), raw

    @staticmethod
    def render(directory, request, result, poses, windows, events):
        import cv2
        from gui_app.services.overlay_renderer import OverlayRenderer
        meta = request["video_metadata"]
        renderer = OverlayRenderer(poses, result, windows, meta["fps"], meta["frames"])
        cap = cv2.VideoCapture(str(directory / request["input"]))
        temporary = directory / "overlay.partial.mp4"
        writer = cv2.VideoWriter(str(temporary), cv2.VideoWriter_fourcc(*"mp4v"),
                                 meta["fps"], (meta["width"], meta["height"]))
        snapshots = {e.frame: e.phase for e in events}
        (directory / "snapshots").mkdir(exist_ok=True)
        index = 0
        try:
            if not cap.isOpened() or not writer.isOpened():
                raise OSError("Không mở được codec ghi MP4.")
            while True:
                ok, image = cap.read()
                if not ok:
                    break
                image = renderer.render(image, index)
                writer.write(image)
                if index in snapshots:
                    cv2.imencode(".png", image)[1].tofile(str(directory / f"snapshots/{snapshots[index]}_{index}.png"))
                index += 1
        finally:
            cap.release()
            writer.release()
        if not index:
            raise ValueError("Không có khung hình để dựng.")
        temporary.replace(directory / "overlay.mp4")

    def normalize_result(self, request, raw, directory, snapshot):
        return normalize_sprint(request, raw, directory, snapshot)

