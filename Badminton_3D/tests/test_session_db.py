"""Phiên chấm (session_uid), ảnh chụp lỗi (snapshots) và CSDL lịch sử (BadmintonDB)."""
import json
import os
import re
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from badminton3d import session as S
from badminton3d import snapshots as SN
from badminton3d.analyze import analyze_context, build_context, make_warnings
from badminton3d.config import load_config
from badminton3d.database import BadmintonDB, save_report_quietly
from badminton3d.reference import build_reference
from badminton3d.render import render_overlay, save_snapshots
from badminton3d.report import to_py
from tests.helpers import burst, make_df

CFG = load_config()


def synthetic(exercise):
    """(ctx, res) từ dữ liệu giả lập: ready = đầu gối gập sai; serve = cổ tay vung cao (có lỗi theo pha và lỗi riêng nếu có)."""
    if exercise == "ready":
        ref_ctx = build_context(make_df(150, name="coach_ready_01"), CFG, "ready")
        ref = build_reference("ready", {"coach_ready_01": ref_ctx.units}, CFG)
        ctx = build_context(make_df(150, name="trainee_ready_01", override={"left_knee": (-0.10, 0.45, 0.30), "right_knee": (0.10, 0.45, 0.30)}), CFG, "ready")
    else:
        n = 150
        mk = lambda nm, amp: build_context(make_df(n, name=nm, wrist={"right": burst(n, 70, 10, amp)}), CFG, "serve", "right")
        ref_ctx = mk("coach_serve_01", 0.5)
        ref = build_reference("serve", {"coach_serve_01": ref_ctx.units}, CFG, {"arm_side": {"coach_serve_01": "right"}, "view_yaw_deg": {"coach_serve_01": 0.0}})
        ctx = mk("trainee_serve_01", 0.5)
    res = analyze_context(ctx, CFG, ref, ctx.pose.video)
    res["warnings"] = make_warnings(res, ctx, ref, CFG)
    return ctx, res


def blank_video(path, n, w=1280, h=720, fps=30.0):
    wr = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for _ in range(n):
        wr.write(np.full((h, w, 3), 90, np.uint8))
    wr.release()


def fake_report(uid="trainee_serve_01_20261204_231000", exercise="serve", overall=65.0, errors=None, root=None):
    errors = errors if errors is not None else [
        {"where": "Pha Chạm cầu", "phase": "danh_cau", "feature": "wrist_height", "label": "Độ cao cổ tay", "unit": "m", "value": 0.8, "center": 0.44, "tol": 0.1, "dev": 0.36, "score": 0.0,
         "lost_points": 7.2, "potential_gain": 7.2, "advice": "Hạ tay xuống", "severity": "nặng", "kind": "LỖI CƠ BẢN", "pause_frame": 40, "snapshot_path": "snapshots/err_1_wrist_height.png"},
        {"where": "Sau cú chạm", "feature": "follow_through", "label": "Vung theo", "unit": "m", "value": 0.29, "center": 0.0, "tol": 0.15, "dev": 0.29, "score": 0.0, "lost_points": 4.0,
         "potential_gain": 4.0, "advice": "Dừng vợt sớm", "severity": "nhẹ", "kind": "LỖI HIỆU QUẢ", "pause_frame": 40, "snapshot_path": None}]
    return {"video": uid.rsplit("_", 2)[0], "session_uid": uid, "exercise": exercise, "racket_hand": "right", "scored_at": "2026-12-04T23:10:00", "processing_time_s": 6.48,
            "input_file_name": "trainee_serve_01.mp4", "input_video_path": "Input/trainee_serve_01.mp4", "status": "SCORED",
            "score": {"overall": overall, "grade": "Cần cải thiện", "errors": errors, "units": [{"id": "S1", "score": 65.0, "frames": [25, 69], "duration_s": 1.5, "faults": [
                {"feature": "follow_through", "label": "Vung theo", "frames": [38, 78], "penalty": 4.0, "value": 0.29, "pause_frame": 40}],
                "phases": {"chuan_bi": {"score": 69.0, "frames": [25, 34], "features": [{"feature": "knee_mean", "label": "Góc gối", "status": "HIGH"}]},
                           "danh_cau": {"score": None, "frames": [36, 41], "features": []}}}]}}


class SessionUidTests(unittest.TestCase):
    def test_format(self):
        uid = S.make_session_uid("trainee_serve_01", datetime(2026, 12, 4, 23, 10, 0))
        self.assertEqual(uid, "trainee_serve_01_20261204_231000")
        self.assertTrue(S.session_pattern("trainee_serve_01").match(uid))
        self.assertEqual(S.parse_session_time(uid), datetime(2026, 12, 4, 23, 10, 0))

    def test_never_overwrites_existing_folder(self):
        with tempfile.TemporaryDirectory() as d:
            now = datetime(2026, 12, 4, 23, 10, 0)
            a = S.unique_session_uid(d, "v", now)
            os.makedirs(os.path.join(d, a))
            b = S.unique_session_uid(d, "v", now)
            self.assertNotEqual(a, b)
            self.assertTrue(S.session_pattern("v").match(b))

    def test_latest_session_and_pose_cache(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("v", "v_20261201_100000", "v_20261204_100000", "v2_20261209_100000", "w_20261209_100000"):
                os.makedirs(os.path.join(d, name))
                Path(d, name, "report.json").write_text("{}")
                os.utime(Path(d, name, "report.json"), (1, hash(name) % 1000 + (10 if name != "v" else 0)))
            Path(d, "v_20261201_100000", "pose.csv").write_text("x")
            os.utime(Path(d, "v", "report.json"), (1, 5))
            os.utime(Path(d, "v_20261201_100000", "report.json"), (1, 50))
            os.utime(Path(d, "v_20261204_100000", "report.json"), (1, 100))
            self.assertEqual(S.latest_session_dir(d, "v").name, "v_20261204_100000")      # v2_... và w_... không bị nhầm sang video "v"
            self.assertEqual(S.find_pose_cache(d, "v").parent.name, "v_20261201_100000")
            self.assertIsNone(S.latest_session_dir(d, "none"))

    def test_relative_paths_roundtrip(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "Output" / "a_1" / "report.json"
            rel = S.rel_to_root(p, root)
            self.assertEqual(rel, "Output/a_1/report.json")
            self.assertEqual(S.from_root(rel, root), Path(root) / rel)
            self.assertFalse(os.path.isabs(rel) or "\\" in rel)


class SnapshotTests(unittest.TestCase):
    def test_pause_frame_is_max_deviation_in_failing_range(self):
        ctx, res = synthetic("ready")
        reqs = SN.locate_pause_frames(ctx, res, CFG)
        errs = res["score"]["errors"]
        self.assertTrue(errs and reqs)
        e = next(x for x in errs if x["feature"] == "knee_mean")
        a, b = res["score"]["units"][0]["frames"]
        self.assertTrue(a <= e["pause_frame"] <= b)
        vals = ctx.feats["knee_mean"]["value"][a:b + 1]
        sign = 1 if e["dev"] > 0 else -1
        self.assertAlmostEqual(sign * (vals[e["pause_frame"] - a] - e["center"]), np.nanmax(sign * (vals - e["center"])), places=6)

    def test_serve_errors_and_faults_get_pause_frames(self):
        ctx, res = synthetic("serve")
        SN.locate_pause_frames(ctx, res, CFG)
        for e in res["score"]["errors"]:
            self.assertIn("pause_frame", e)
            self.assertIn("snapshot_path", e)
            if e["pause_frame"] is not None and e.get("phase"):
                fr = next(p["frames"] for u in res["score"]["units"] for ph, p in u["phases"].items() if ph == e["phase"])
                self.assertTrue(fr[0] <= e["pause_frame"] <= fr[1], (e["feature"], e["pause_frame"], fr))

    def test_plan_names_and_dedupes(self):
        reqs = [{"stt": 1, "frame": 40, "feature": "a", "target": {}, "error": {}}, {"stt": 2, "frame": 40, "feature": "a", "target": {}, "error": {}},
                {"stt": 3, "frame": 50, "feature": "b", "target": {}, "error": {}}]
        plan = SN.plan_snapshots(reqs, "/tmp/x")
        self.assertEqual(sorted(plan), [40, 50])
        self.assertEqual(len(plan[40]), 1)
        self.assertEqual(plan[40][0]["rel"], "snapshots/err_1_a.png")
        self.assertEqual(reqs[1]["rel"], "snapshots/err_1_a.png")
        self.assertEqual(plan[50][0]["rel"], "snapshots/err_3_b.png")

    def test_images_written_with_and_without_overlay(self):
        ctx, res = synthetic("ready")
        for with_video in (True, False):
            with tempfile.TemporaryDirectory() as d:
                vid = os.path.join(d, "v.mp4")
                blank_video(vid, ctx.pose.n)
                reqs = SN.locate_pause_frames(ctx, res, CFG)
                plan = SN.plan_snapshots(reqs, d)
                if with_video:
                    render_overlay(vid, ctx, res, CFG, os.path.join(d, "overlay.mp4"), snapshots=plan)
                else:
                    save_snapshots(vid, ctx, res, plan)
                n = SN.apply_paths(reqs, d)
                self.assertGreater(n, 0)
                for e in res["score"]["errors"]:
                    if e["pause_frame"] is not None:
                        self.assertTrue(e["snapshot_path"].startswith("snapshots/err_"), e)
                        img = cv2.imread(os.path.join(d, e["snapshot_path"]))
                        self.assertIsNotNone(img)
                        red = (img[:, :, 2] > 180) & (img[:, :, 1] < 80) & (img[:, :, 0] < 80)
                        self.assertGreater(int(red.sum()), 200)               # viền / nhãn lỗi màu đỏ
                self.assertTrue(os.path.getsize(os.path.join(d, "overlay.mp4")) > 1000 if with_video else not os.path.exists(os.path.join(d, "overlay.mp4")))
        json.dumps(to_py(res), ensure_ascii=False)


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.db = BadmintonDB(root=self.root)

    def _write(self, rep):
        d = self.root / "Output" / rep["session_uid"]
        (d / "snapshots").mkdir(parents=True)
        (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
        (d / "report.html").write_text("<html></html>")
        (d / "overlay.mp4").write_bytes(b"x")
        (d / "snapshots" / "err_1_wrist_height.png").write_bytes(b"x")
        return d / "report.json"

    def test_location_schema_foreign_keys_and_indexes(self):
        self.assertEqual(self.db.path, self.root / "app_data" / "badminton3d.db")
        with self.db._connect() as con:
            self.assertEqual(con.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            self.assertEqual(tables, {"students", "student_input_videos", "sessions", "session_phases", "session_findings", "coaches", "coach_reference_videos"})
            idx = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
            for name in ("idx_sessions_student", "idx_phases_session", "idx_findings_session"):
                self.assertIn(name, idx)
            cols = [r[1] for r in con.execute("PRAGMA table_info(session_findings)")]
            self.assertEqual(cols, ["id", "session_id", "phase_name", "feature_key", "display_name", "status", "student_value", "reference_center", "tolerance", "score",
                                    "lost_points", "message", "pause_frame", "snapshot_path"])
            self.assertEqual(len(list(con.execute("PRAGMA foreign_key_list(session_phases)"))), 1)

    def test_student_get_or_create(self):
        a = self.db.get_or_create_student("HV001", "Nguyễn Văn A")
        self.assertEqual(self.db.get_or_create_student("HV001"), a)
        self.assertEqual(self.db.get_student("HV001")["full_name"], "Nguyễn Văn A")
        self.assertNotEqual(self.db.get_or_create_student("HV002"), a)
        with self.assertRaises(ValueError):
            self.db.get_or_create_student("  ")

    def test_save_report_rows_and_relative_paths(self):
        rp = self._write(fake_report())
        sid = self.db.save_session_from_report(rp, "HV001", "Nguyễn Văn A")
        s = self.db.get_session("trainee_serve_01_20261204_231000")
        self.assertEqual((s["id"], s["exercise"], s["racket_hand"], s["overall_score"], s["processing_time_s"]), (sid, "serve", "right", 65.0, 6.48))
        self.assertEqual(s["output_dir"], "Output/trainee_serve_01_20261204_231000")
        self.assertEqual(s["report_json_path"], "Output/trainee_serve_01_20261204_231000/report.json")
        self.assertEqual(s["overlay_video_path"], "Output/trainee_serve_01_20261204_231000/overlay.mp4")
        self.assertEqual(s["input_video_path"], "Input/trainee_serve_01.mp4")
        self.assertEqual({p["phase_name"]: p["is_scored"] for p in s["phases"] if p["phase_name"] in ("chuan_bi", "danh_cau")}, {"chuan_bi": 1, "danh_cau": 0})
        f = {x["feature_key"]: x for x in s["findings"]}
        self.assertEqual(f["wrist_height"]["snapshot_path"], "Output/trainee_serve_01_20261204_231000/snapshots/err_1_wrist_height.png")
        self.assertIsNone(f["follow_through"]["snapshot_path"])
        self.assertEqual((f["wrist_height"]["pause_frame"], f["wrist_height"]["phase_name"], f["wrist_height"]["status"]), (40, "danh_cau", "HIGH"))
        for path in (s["output_dir"], s["report_json_path"], s["report_html_path"], f["wrist_height"]["snapshot_path"]):
            self.assertFalse(os.path.isabs(path) or "\\" in path, path)
            self.assertTrue(self.db.resolve(path).exists())

    def test_save_twice_updates_not_duplicates_and_project_can_move(self):
        rp = self._write(fake_report())
        a = self.db.save_session_from_report(rp, "HV001")
        b = self.db.save_session_from_report(rp, "HV001")
        self.assertEqual(a, b)
        self.assertEqual(len(self.db.get_session("trainee_serve_01_20261204_231000")["findings"]), 2)
        moved = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, moved, True)
        shutil.copytree(self.root, moved / "badminton-3d")
        db2 = BadmintonDB(root=moved / "badminton-3d")
        s = db2.get_session("trainee_serve_01_20261204_231000")
        self.assertTrue(db2.resolve(s["report_json_path"]).is_file())               # đường dẫn vẫn đúng sau khi chép dự án sang nơi khác

    def test_history_filter_and_order(self):
        for i, (uid, ex) in enumerate([("a_20261201_100000", "serve"), ("b_20261203_100000", "ready"), ("c_20261202_100000", "serve")]):
            rep = fake_report(uid, ex, 50 + i)
            rep["scored_at"] = f"2026-12-0{i + 1}T10:00:00"
            self.db.save_session_from_report(self._write(rep), "HV001")
        self.db.save_session_from_report(self._write(fake_report("z_20261204_100000")), "HV002")
        h = self.db.get_student_history("HV001")
        self.assertEqual([x["session_uid"] for x in h], ["a_20261201_100000", "c_20261202_100000", "b_20261203_100000"])      # ngày tập tăng dần
        self.assertEqual(len(h), 3)
        self.assertEqual({x["exercise"] for x in self.db.get_student_history("HV001", "serve")}, {"serve"})
        self.assertEqual(len(self.db.get_student_history("HV002")), 1)
        self.assertEqual(self.db.get_student_history("khong_co"), [])
        self.assertIn("n_findings", h[0])

    def test_top_errors_sum_lost_points_across_sessions(self):
        for uid in ("a_20261201_100000", "b_20261202_100000"):
            self.db.save_session_from_report(self._write(fake_report(uid)), "HV001")
        top = self.db.get_top_errors("HV001")
        self.assertEqual(top[0]["feature_key"], "wrist_height")                       # 2 × 7,2 > 2 × 4,0
        self.assertAlmostEqual(top[0]["total_lost_points"], 14.4)
        self.assertEqual((top[0]["n_sessions"], top[0]["n_occurrences"]), (2, 2))
        self.assertEqual(self.db.get_top_errors("HV001", limit=1)[0]["feature_key"], "wrist_height")
        self.assertEqual(self.db.get_top_errors("HV002"), [])

    def test_cascade_delete(self):
        self.db.save_session_from_report(self._write(fake_report()), "HV001")
        self.assertTrue(self.db.delete_session("trainee_serve_01_20261204_231000"))
        with self.db._connect() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM session_findings").fetchone()[0], 0)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM session_phases").fetchone()[0], 0)

    def test_unscored_report_and_missing_file(self):
        rep = {"video": "x_ready_1", "session_uid": "x_ready_1_20261204_100000", "status": "NO_REFERENCE", "exercise": "ready", "processing_time_s": 1.0}
        self.db.save_session_from_report(self._write(rep), "HV001")
        s = self.db.get_session("x_ready_1_20261204_100000")
        self.assertIsNone(s["overall_score"])
        self.assertEqual((s["phases"], s["findings"]), ([], []))
        with self.assertRaises(FileNotFoundError):
            self.db.save_session_from_report(self.root / "nope.json", "HV001")

    def test_quiet_save_never_raises(self):
        self.assertIsNone(save_report_quietly(self.root / "nope.json", "HV001", db_path=self.root / "x.db"))


if __name__ == "__main__":
    unittest.main()
