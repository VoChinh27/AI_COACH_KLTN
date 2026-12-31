from copy import deepcopy
import json
import sqlite3
from pathlib import Path

import pytest

from AI_COACH_Desktop.core.config_manager import APP_ROOT, ConfigManager, read_json
from AI_COACH_Desktop.core.result_schema import AnalysisResult, Finding, artifact_path, error_count, session_uid
from AI_COACH_Desktop.database.connection import Database
from AI_COACH_Desktop.database.repositories import archive_person, delete_session, get_session, list_sessions, people, save_person, save_session
from AI_COACH_Desktop.engines.badminton_engine import normalize_badminton
from AI_COACH_Desktop.engines.sprint_engine import normalize_sprint
from AI_COACH_Desktop.services.analysis_service import prepare_request
from AI_COACH_Desktop.services.progress_service import compatible_groups, progress_summary
from AI_COACH_Desktop.services.reference_service import reference_info
from AI_COACH_Desktop.services.report_service import export


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "storage")


@pytest.fixture
def student(db):
    return save_person(db, "students", "HV01", "Nguyễn Thị Hồng", "Học viên cầu lông")


def test_config_paths_and_saving(tmp_path):
    cfg = ConfigManager(tmp_path / "settings.yaml")
    cfg.save({"theme": "dark", "data_dir": str(tmp_path / "data space")})
    again = ConfigManager(cfg.path)
    assert again.values["theme"] == "dark"
    assert again.path_for("data_dir") == tmp_path / "data space"
    assert again.path_for("sprint_root") == APP_ROOT.parent / "AI_COACH_Main"
    with pytest.raises(ValueError, match="ngoài"):
        cfg.save({"data_dir": str(cfg.path_for("badminton_root") / "Output" / "new")})


def test_unique_sessions_and_safe_artifacts(tmp_path):
    identifiers = {session_uid() for _ in range(100)}
    assert len(identifiers) == 100 and all(len(key) == 32 for key in identifiers)
    (tmp_path / "frame.png").write_bytes(b"test")
    assert artifact_path(tmp_path, "frame.png") == tmp_path / "frame.png"
    assert artifact_path(tmp_path / "nested", "../frame.png") is None


def test_people_create_edit_search_archive_and_unique(db, student):
    coach = save_person(db, "coaches", "HL01", "Trần Minh", "Điền kinh")
    assert people(db, "coaches", "trần")[0]["id"] == coach
    save_person(db, "students", "hv01", "Nguyễn Hồng", "", student)
    assert people(db, "students", "hồng")[0]["name"] == "Nguyễn Hồng"
    with pytest.raises(sqlite3.IntegrityError):
        save_person(db, "students", "hv01", "Đã tồn tại")
    archive_person(db, "students", student, False)
    assert people(db, "students", active=True) == []
    assert people(db, "students", active=False)[0]["id"] == student


def example(student, **kwargs):
    return AnalysisResult(session_uid(), "badminton", "serve", student, status="SCORED",
                          model_version="1.4.0", config_version="config", reference_version="ref",
                          overall_score=76, grade="Cần cải thiện",
                          findings=[Finding("elbow", "Góc khuỷu", status="technique_error"),
                                    Finding("gait", "Góc gối", status="not_assessed")], **kwargs).to_dict()


def test_db_write_read_idempotency_and_cascade(db, student):
    r = example(student)
    directory = db.storage / "sessions" / r["session_uid"]
    save_session(db, r, directory, {"engine": "example"})
    save_session(db, r, directory, {"engine": "example"})
    assert len(list_sessions(db, "badminton", "serve", student, query="nguyễn")) == 1
    saved, folder, row = get_session(db, r["session_uid"])
    assert saved == r and folder == directory and row["errors"] == 1
    assert json.loads(row["raw_json"]) == {"engine": "example"}
    assert db.rows("PRAGMA user_version")[0]["user_version"] == 1
    assert len(db.rows("SELECT * FROM session_findings")) == 2
    with pytest.raises(ValueError, match="mã phiên|Mã phiên"):
        save_session(db, {**r, "overall_score": 77}, directory, {})
    delete_session(db, r["session_uid"])
    assert not db.rows("SELECT * FROM session_findings")


def test_same_video_separate_sessions_and_path_resolution(db, student):
    source = APP_ROOT.parent / "Badminton_3D/Input/coach_ready_04.mp4"
    payload = {"source": str(source), "exercise": "ready", "student_id": student}
    p1, r1 = prepare_request(db.storage, payload)
    p2, r2 = prepare_request(db.storage, payload)
    assert p1 != p2 and r1["uid"] != r2["uid"]
    assert r1["video_sha256"] == r2["video_sha256"]
    assert (p1 / r1["input"]).read_bytes() == source.read_bytes()
    for path, request in ((p1, r1), (p2, r2)):
        payload_result = AnalysisResult(request["uid"], "badminton", "ready", student).to_dict()
        save_session(db, payload_result, path, {})
    assert len(list_sessions(db, exercise="ready")) == 2


@pytest.mark.parametrize("exercise,folder", [
    ("ready", "trainee_ready_04_20261205_151424"),
    ("serve", "trainee_serve_01_20261205_151500"),
])
def test_normalizes_real_archived_badminton_report(exercise, folder, student):
    directory = APP_ROOT.parent / "Badminton_3D/Output" / folder
    raw = read_json(directory / "report.json")
    r = normalize_badminton({"uid": session_uid(), "exercise": exercise, "student_id": student}, raw, directory, {}).to_dict()
    assert r["overall_score"] == raw["score"]["overall"]
    assert r["grade"] == raw["score"]["grade"]
    assert r["quality"].get("joint_valid_pct") == raw["quality"].get("joint_valid_pct")
    assert r["artifacts"]["overlay"] == "overlay.mp4"
    assert len(r["repetitions"]) == len(raw["score"]["units"])
    assert [f["points_affected"] for f in r["findings"] if f["aggregate"]] == [
        e["lost_points"] for e in raw["score"]["errors"]]
    if exercise == "serve":
        assert {p["weight"] for p in r["phases"]} == {.2, .4}


def test_no_groups_or_measurement_as_fault(student, tmp_path):
    base = {"uid": session_uid(), "exercise": "serve", "student_id": student}
    raw = {"status": "NO_UNITS", "score": None, "segmentation": {}, "warnings": ["Thiếu khớp"]}
    result = normalize_badminton(base, raw, tmp_path, {}).to_dict()
    assert result["overall_score"] is None and not error_count(result)
    raw_sprint = {"overall_score": None, "quality_flags": {}, "score_confidence": "low", "n_phases_scored": 0,
                  "phase_source": "auto_reviewed:test", "sub_phase_order": ["vao_cho"],
                  "sub_phase_results": {"vao_cho": {"is_scored": False, "result": {
                      "score_report": {"feature_scores": []}, "feedback": {"items": [
                          {"feature_key": "knee", "display_name": "Góc gối", "status_symbol": "⚠", "level": "PRIMARY",
                           "error_type": "measurement_error", "message": "Kiểm tra góc quay."}]}}}}}
    sprint = normalize_sprint(base, raw_sprint, tmp_path, {"sport_config": {}}).to_dict()
    assert sprint["findings"][0]["status"] == "measurement_error" and error_count(sprint) == 0


def test_progress_limits_version_and_requires_observation(db, student):
    first = example(student, recorded_at="2026-12-01 10:00:00")
    last = example(student, recorded_at="2026-12-02 10:00:00")
    last["overall_score"] = 80
    last["findings"][0]["status"] = "not_assessed"
    incompatible = {**last, "session_uid": session_uid(), "reference_version": "new-ref"}
    for r in (first, last, incompatible):
        save_session(db, r, db.storage / "sessions" / r["session_uid"], {})
    groups = compatible_groups(list_sessions(db, student=student, exercise="serve"))
    rows = next(group for group in groups.values() if len(group) == 2)
    assert len(groups) == 2
    assert progress_summary(rows)["delta"] == 4
    assert progress_summary(rows)["observed_ok"] == []
    measured = deepcopy(rows)
    last["findings"][0]["status"] = "ok"
    measured[-1]["normalized_json"] = json.dumps(last)
    assert progress_summary(measured)["observed_ok"] == ["Góc khuỷu"]


def test_references_and_reports(tmp_path, db, student):
    assert len(reference_info(db, ConfigManager().values, "sprint_start")["rows"]) > 10
    assert len(reference_info(db, ConfigManager().values, "ready")["rows"]) == 6
    r = example(student)
    person = {"code": "HV01", "name": "Nguyễn Thị Hồng"}
    for output, extension in (("PDF", "pdf"), ("JSON", "json"), ("CSV", "csv"), ("PNG", "png")):
        export(output, tmp_path / f"báo cáo.{extension}", r, tmp_path, person)
    assert (tmp_path / "báo cáo.pdf").read_bytes().startswith(b"%PDF")
    assert read_json(tmp_path / "báo cáo.json")["result"]["overall_score"] == 76
    assert "Góc khuỷu" in (tmp_path / "báo cáo.csv").read_text(encoding="utf-8-sig")
    assert (tmp_path / "báo cáo.png").read_bytes().startswith(b"\x89PNG")
    with pytest.raises(ValueError, match="overlay"):
        export("MP4", tmp_path / "báo cáo.mp4", r, tmp_path, person)
    assert (tmp_path / "báo cáo.json").is_file()

