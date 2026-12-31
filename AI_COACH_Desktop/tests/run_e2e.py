"""Run real pose inference on the two supplied badminton clips in an isolated DB."""
import argparse
import json
from pathlib import Path

from AI_COACH_Desktop.core.config_manager import APP_ROOT, ConfigManager, read_json
from AI_COACH_Desktop.database.connection import Database
from AI_COACH_Desktop.database.repositories import get_session, save_person
from AI_COACH_Desktop.services.analysis_service import run_analysis, save_analysis
from AI_COACH_Desktop.services.report_service import export


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("exercise", choices=("ready", "serve"))
    parser.add_argument("--multi", action="store_true", help="Concatenate two copies of the actual serve clip.")
    args = parser.parse_args()
    if args.multi and args.exercise != "serve":
        parser.error("--multi requires serve")
    settings = {**ConfigManager().values, "data_dir": str(APP_ROOT / ".qa" / (args.exercise + ("-multi" if args.multi else "")))}
    db = Database(settings["data_dir"])
    found = db.rows("SELECT id FROM students WHERE code='QA'")
    student = found[0]["id"] if found else save_person(db, "students", "QA", "Học viên kiểm thử")
    video = {"ready": "trainee_ready_04.mp4", "serve": "trainee_serve_01.mp4"}[args.exercise]
    source = APP_ROOT.parent / "Badminton_3D/Input" / video
    if args.multi:
        import cv2
        from AI_COACH_Desktop.services.video_service import probe_video
        meta = probe_video(source)
        combined = db.storage / "hai_lan.mp4"
        writer = cv2.VideoWriter(str(combined), cv2.VideoWriter_fourcc(*"mp4v"), meta["fps"],
                                 (meta["width"], meta["height"]))
        assert writer.isOpened()
        try:
            for _ in range(2):
                decoder = cv2.VideoCapture(str(source))
                try:
                    while True:
                        ok, frame = decoder.read()
                        if not ok:
                            break
                        writer.write(frame)
                finally:
                    decoder.release()
        finally:
            writer.release()
        source = combined
    answer = run_analysis("prepare", {"source": str(source), "exercise": args.exercise, "student_id": student,
                                     "recorded_at": "2026-12-05 09:00:00", "hand": "sidecar"},
                          settings, lambda s: print(s, flush=True))
    save_analysis(settings, answer["uid"])
    result, directory, row = get_session(db, answer["uid"])
    raw = read_json(directory / "raw_result.json")
    assert result["status"] == "SCORED", result["warnings"]
    assert result["overall_score"] == raw["score"]["overall"]
    assert result["quality"]["joint_valid_pct"]
    if args.multi:
        assert len(result["repetitions"]) >= 2, result["quality"]["segmentation"]
    assert (directory / result["artifacts"]["pose_csv"]).is_file()
    assert (directory / result["artifacts"]["overlay"]).is_file()
    for kind, ext in (("JSON", "json"), ("CSV", "csv"), ("PDF", "pdf"), ("PNG", "png"), ("MP4", "mp4")):
        export(kind, directory / "reports" / f"ket_qua.{ext}", result, directory, row)
    print(json.dumps({"uid": answer["uid"], "score": result["overall_score"], "grade": result["grade"],
                      "units": len(result["repetitions"]), "scores": [r["score"] for r in result["repetitions"]],
                      "overlay": str(directory / result["artifacts"]["overlay"]), "directory": str(directory)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

