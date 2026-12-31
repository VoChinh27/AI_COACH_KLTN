"""Exercise the Sprint review/scoring adapter with real archived pose and time labels."""
import csv
from pathlib import Path

import yaml

from AI_COACH_Desktop.core.config_manager import APP_ROOT, ConfigManager, atomic_text, read_json, read_yaml
from AI_COACH_Desktop.core.result_schema import file_hash, fingerprint, json_data, session_uid, write_json
from AI_COACH_Desktop.core.sport_registry import SPRINT_PHASES
from AI_COACH_Desktop.database.connection import Database
from AI_COACH_Desktop.database.repositories import get_session, save_person
from AI_COACH_Desktop.engines.sprint_engine import SprintEngine
from AI_COACH_Desktop.services.analysis_service import save_analysis
from AI_COACH_Desktop.services.report_service import export


def main():
    storage = APP_ROOT / ".qa" / "sprint-cache"
    settings = {**ConfigManager().values, "data_dir": str(storage)}
    db = Database(storage)
    found = db.rows("SELECT id FROM students WHERE code='QA'")
    student = found[0]["id"] if found else save_person(db, "students", "QA", "Học viên kiểm thử")
    engine = SprintEngine(settings, storage)
    directory = storage / "sessions" / session_uid()
    directory.mkdir(parents=True)
    root = engine.root
    source = root / "reports/front_leg_review_34/pose_cache/V001.json"
    cache = read_json(source)
    cfg = read_yaml(engine.system_config())
    sport_config = read_yaml(engine.sport_config(cfg))
    atomic_text(directory / "sprint_start.yaml", yaml.safe_dump(sport_config, allow_unicode=True))
    configuration = {**cfg, "sport_config_dir": str(directory), "reference_model_dir": str(root / "data/reference_models"),
                     "phases_dir": str(directory), "phases_auto_dir": str(directory / "auto")}
    skeletons = cache["poses"]
    write_json(directory / "pose.json", skeletons)
    atomic_text(directory / "system_config.yaml", yaml.safe_dump(configuration, allow_unicode=True))
    pipeline, _ = engine.load_model(directory)
    from render_overlay import load_pose_cache
    from core.phase_resolver import _pose_array
    from core.side_mapping import majority_front_leg
    from stage3_features.phase_model.inference.phase_segmenter import PhaseSegmenter

    poses = load_pose_cache(str(directory / "pose.json"))
    fps = cache["fps"]
    total = max(p.frame_idx for p in poses) + 1
    valid = [int(p.frame_idx) for p in pipeline.smoother.process(poses)]
    model = PhaseSegmenter.from_registry(engine.registry())
    proposal = model.propose(_pose_array(poses), fps, video_id="V001")
    assert proposal.model_version == "v5"
    write_json(directory / "proposal.json", {"valid_frames": valid, "elapsed": 0, "meta": proposal.auto_meta(),
                                              "boundaries": proposal.boundaries})

    with (root / "diemchamtayHV/GUI_HLV/PHASE_TIMESTAMPS.csv").open(encoding="utf-8-sig", newline="") as stream:
        entry = next(row for row in csv.DictReader(stream) if row["code"] == "V001")
    boundaries = [round(float(entry[f"{phase}_start_s"]) * fps) for phase in ("vao_cho", "san_sang", "boc_phat")]
    boundaries += [round(float(entry["boc_phat_end_s"]) * fps) + 1, total]
    assert all(b in valid for b in boundaries[:3])
    refs = json_data({k: v.to_dict() for k, v in pipeline.reference_models.items()})
    snapshot = {"sport_config": sport_config, "reference_models": refs, "reference_version": fingerprint(refs),
                "config_version": fingerprint(sport_config), "model_version": proposal.model_version,
                "reference_summary": {"source": "Sprint Start V3.2, pose V001 trích sẵn"},
                "archived_pose_sha256": file_hash(source)}
    atomic_text(directory / "config_snapshot.yaml", yaml.safe_dump(snapshot, allow_unicode=True))
    request = {"uid": directory.name, "sport": "athletics", "exercise": "sprint_start", "student_id": student,
               "input": "V001.mp4", "video_metadata": {"fps": fps, "frames": total},
               "recorded_at": None, "notes": "Kiểm thử bằng pose V001 lưu sẵn."}
    try:
        engine.analyze(request, directory, print)
    except ValueError as exc:
        assert "xác nhận" in str(exc)
    else:
        raise AssertionError("Chấm trước khi duyệt")
    side, _ = majority_front_leg(poses)
    request["review"] = {"confirmed": True, "front_leg": side, "boundaries": boundaries, "absent": ["drive_phase"]}
    # The supplied repository has pose for this clip, without the corresponding video.
    def no_video(*args):
        raise FileNotFoundError("Thiếu video V001 gốc cho lượt kiểm thử bằng pose lưu sẵn.")
    engine.render = no_video
    result, raw = engine.analyze(request, directory, print)
    normalized = result.to_dict()
    assert raw["phase_source"].startswith("auto_reviewed:")
    assert normalized["overall_score"] == raw["overall_score"]
    assert normalized["overall_score"] is not None
    archived = root / "assessment/ket_qua_chinh/app_demo_11HV_20261205_124739_013619/diem.csv"
    with archived.open(encoding="utf-8-sig", newline="") as stream:
        baseline = next(float(line["AI"]) for line in csv.DictReader(stream)
                        if line["code"] == "V001" and line["phase"] == "overall")
    assert abs(normalized["overall_score"] - baseline) < 0.01
    assert [p["weight"] for p in normalized["phases"]] == [.3, .4, .3, 0.]
    assert normalized["phases"][-1]["status"] == "absent"
    write_json(directory / "report.json", normalized)
    write_json(directory / "raw_result.json", raw)
    save_analysis(settings, result.session_uid)
    stored, path, row = get_session(db, result.session_uid)
    assert stored == normalized
    export("PDF", directory / "reports" / "sprint-cache.pdf", stored, path, row)
    print(f"V5 proposal {proposal.boundaries} · {normalized['overall_score']:.6f} · {len(result.findings)} criteria")
    print(directory)


if __name__ == "__main__":
    main()

