import json
from pathlib import Path
import yaml

from ..core.config_manager import read_json, read_yaml
from ..core.result_schema import artifact_path, local_timestamp, write_json
from ..core.sport_registry import EXERCISES, STATUS
from .report_service import display
from .verification_metrics import mean_available, number


FAILED = {"FAILED", "FAILURE", "ERROR", "PROCESS_ERROR"}
DATA_LIMITED = {"INSUFFICIENT_DATA", "NO_UNITS", "NO_PERSON", "NO_REFERENCE"}


def result_quality_notes(result):
    quality = result.get("quality") or {}
    phases = result.get("phases") or result.get("repetitions") or []
    assessed = sum(row.get("score") is not None for row in phases)
    findings = [f for f in result.get("findings", []) if not f.get("aggregate")]
    measured = sum(f.get("value") is not None and f.get("status") not in ("not_assessed", "measurement_error")
                   for f in findings)
    missing = sum(f.get("value") is None or f.get("status") == "not_assessed" for f in findings)
    reference = result.get("reference") or {}
    clips = reference.get("n_videos")
    built_from = reference.get("built_from")
    if clips is None and isinstance(built_from, list):
        clips = len(built_from)
    review = quality.get("review") or {}
    phase_state = ("Đã xác nhận mốc và chân trước" if review.get("confirmed") else
                   "Chưa ghi nhận xác nhận mốc" if result.get("sport") == "athletics" else "Phân đoạn tự động")
    proxy = quality.get("joint_reliability_proxy_mean")
    reliability = quality.get("score_confidence")
    pose = quality.get("pose") or {}
    return [
        f"{STATUS.get(result.get('status'), result.get('status'))} · {phase_state}",
        f"Pha/đoạn có điểm {assessed} · Pha/đoạn thiếu điểm {len(phases) - assessed} · "
        f"Tiêu chí có số đo hợp lệ {measured} · Tiêu chí thiếu số đo hoặc chưa đánh giá {missing}",
        f"Frame bắt được người {display(pose.get('tracked_frame_pct'))} % · "
        f"Pose Reliability Proxy (0–1) {display(proxy)} · Mức độ tin cậy do engine cung cấp {display(reliability)}",
        f"Video tham chiếu {display(clips)} · Mô hình {display(result.get('model_version'))}",
        f"Cấu hình {display(result.get('config_version'))} · Chuẩn {display(result.get('reference_version'))}",
    ]


def recorded_sessions(db):
    records = db.rows("""SELECT s.uid, s.scored_at, s.directory, s.normalized_json, e.sport_id, s.exercise_id
                         FROM sessions AS s JOIN exercises AS e ON s.exercise_id=e.id
                         ORDER BY s.scored_at DESC, s.rowid DESC""")
    results = []
    for record in records:
        try:
            data = json.loads(record["normalized_json"])
        except (ValueError, TypeError):
            continue
        report = artifact_path(db.storage, f"{record['directory']}/report.json")
        snapshot_file = artifact_path(db.storage, f"{record['directory']}/config_snapshot.yaml")
        config = {}
        if snapshot_file:
            try:
                config = read_yaml(snapshot_file).get("engine_config") or {}
            except (OSError, ValueError, yaml.YAMLError):
                pass
        quality = data.get("quality") or {}
        qc = quality.get("video_qc") or {}
        meta = data.get("video_metadata") or {}
        pose = quality.get("pose") or {}
        joints = {k: number(v) for k, v in (quality.get("joint_valid_pct") or {}).items()}
        features = quality.get("feature_valid_pct") or {}
        fps = number(meta.get("fps")) or number(qc.get("fps"))
        frames = number(meta.get("frames")) or number(qc.get("frames"))
        counts = quality.get("interpolated_frames")
        # The engine supplies counts per joint, not the union of frames with interpolation.
        interpolation_pct = (100 * sum(counts.values()) / (frames * len(joints))
                             if isinstance(counts, dict) and frames and joints else None)
        device = (config.get("pose_backend_kwargs") or {}).get("rtmpose_device")
        if record["sport_id"] == "badminton" and config.get("pose"):
            device = "CPU"
        duration = number(meta.get("duration_s"))
        processing = number(data.get("processing_time_s"))
        subject = number(qc.get("subject_height_frac"))
        results.append({
            "sport": record["sport_id"], "exercise": record["exercise_id"],
            "engine": "AI_COACH_Main" if record["sport_id"] == "athletics" else "Badminton3D",
            "model": data.get("model_version"), "config": data.get("config_version"), "dataset": "Phiên Desktop",
            "date": record["scored_at"], "uid": record["uid"], "source": str(report or db.path),
            "snapshot": str(snapshot_file) if snapshot_file else None, "status": data.get("status"),
            "score": number(data.get("overall_score")), "device": device, "processing_s": processing,
            "video_s": duration, "processing_ratio": processing / duration if duration and processing is not None else None,
            "fps": fps, "resolution": (f"{meta['width']} × {meta['height']}" if meta.get("width") and meta.get("height") else None),
            "tracked_pct": number(pose.get("tracked_frame_pct")), "legacy_valid_pct": number(quality.get("legacy_valid_pct")),
            "joint_mean": mean_available(joints.values()), "feature_mean": mean_available(features.values()),
            "proxy": number(quality.get("joint_reliability_proxy_mean")), "interpolated_pct": interpolation_pct,
            "substituted_pct": mean_available((quality.get("feature_substituted_pct") or {}).values()),
            "yaw": number(quality.get("view_yaw_deg")), "shake": number(qc.get("shake_rms_pct")),
            "subject_height": 100 * subject if subject is not None else None,
            "bone_cv": mean_available((quality.get("segment_length_robust_cv_pct") or {}).values()),
            "joints": joints, "features": features, "alerts": list(dict.fromkeys(data.get("warnings") or [])),
        })
    return results


def record_analysis_failure(storage, job_path, job, error):
    mode = job.get("mode")
    if mode not in ("prepare", "score"):
        return
    data = job.get("data") or {}
    identity = {}
    if mode == "score":
        uid = data.get("uid")
        source = artifact_path(storage, f"sessions/{uid}/request.json")
        snapshot = artifact_path(storage, f"sessions/{uid}/config_snapshot.yaml")
        data = read_json(source) if source else {}
        identity = read_yaml(snapshot) if snapshot else {}
    exercise = data.get("exercise")
    if not exercise or exercise not in EXERCISES:
        return
    sport = EXERCISES[exercise][0]
    write_json(Path(storage) / "verification_attempts" / f"{Path(job_path).stem}.json", {
        "exercise": exercise, "sport": sport,
        "engine": "AI_COACH_Main" if sport == "athletics" else "Badminton3D",
        "model": identity.get("model_version"), "config": identity.get("config_version"),
        "dataset": "Phiên Desktop", "mode": mode, "date": local_timestamp(), "status": "FAILED",
        "reason": type(error).__name__, "source": str(Path(job_path).with_suffix(".log")),
    })

