"""Chạy 1 video từ Input -> Output/<session_uid>/ (pose, chuẩn, chấm điểm, biểu đồ, báo cáo, overlay, ảnh chụp lỗi).

session_uid = <tên_video_gốc>_<YYYYMMDD_HHMMSS> nên chạy lại cùng một video không ghi đè kết quả cũ; timestamp=False (--no-timestamp) giữ Output/<tên_video_gốc>/."""
from __future__ import annotations

import json
import os
import sqlite3
import shutil
import time
from datetime import datetime
from typing import Optional, Tuple

import pandas as pd

from badminton3d import charts, snapshots as snaps
from badminton3d.analyze import Context, analyze_context, build_context, exercise_of, load_annotation, make_warnings, role_of
from badminton3d.config import resolve
from badminton3d.pose_io import JOINTS, extract_pose, load_pose, save_pose
from badminton3d.reference import load_reference
from badminton3d.render import render_overlay, save_snapshots
from badminton3d.report import build_html, to_py, write_angles_csv
from badminton3d.session import find_pose_cache, rel_to_root, unique_session_uid


def _load_pose_with_presence(path: str) -> Optional[pd.DataFrame]:
    """Old pose caches lack per-landmark presence; re-extract those once for the stricter quality gate."""
    try:
        columns = set(pd.read_csv(path, nrows=0).columns)
        if not all(f"{joint}_presence" in columns for joint in JOINTS):
            return None
        return load_pose(path)
    except (OSError, ValueError, pd.errors.ParserError):
        return None


def get_pose(video_path: str, cfg: dict, out_dir: str, force: bool = False, roi=None, share_cache: bool = True, store: bool = True) -> pd.DataFrame:
    """Pose được lưu ở <out_dir>/pose.csv. Chạy lại video đã từng trích (ở bất kỳ phiên nào của cùng video) thì dùng lại bản đã lưu và chép vào thư mục này
    (--force-pose để trích lại). share_cache=False: chỉ nhìn đúng <out_dir>/pose.csv (hành vi cũ, dùng với --no-timestamp). store=False: tìm được bản cũ thì chỉ đọc, không chép."""
    cache = os.path.join(out_dir, "pose.csv")
    if not force:
        if os.path.isfile(cache):
            cached = _load_pose_with_presence(cache)
            if cached is not None:
                return cached
        if share_cache:
            old = find_pose_cache(os.path.dirname(os.path.abspath(out_dir)), os.path.splitext(os.path.basename(video_path))[0])
            if old is not None:
                cached = _load_pose_with_presence(str(old))
                if cached is not None:
                    if store:
                        os.makedirs(out_dir, exist_ok=True)
                        shutil.copyfile(old, cache)
                        return load_pose(cache)
                    return cached
    df = extract_pose(video_path, str(resolve(cfg["pose"]["model_path"])), cfg["pose"], roi=roi)
    save_pose(df, cache)
    return df


def try_reference(reference_dir: str, exercise: str) -> Optional[dict]:
    p = os.path.join(reference_dir, f"{exercise}.json")
    return load_reference(p) if os.path.isfile(p) else None


def process_video(video_path: str, cfg: dict, out_root: str, reference_dir: str, racket_hand: Optional[str] = None, render: bool = True,
                  force_pose: bool = False, reference: Optional[dict] = None, exercise: Optional[str] = None, timestamp: bool = True,
                  session_uid: Optional[str] = None, recorded_at: Optional[str] = None) -> Tuple[dict, Optional[Context]]:
    """Chấm một video. timestamp=True (mặc định): kết quả vào Output/<tên_video>_<YYYYMMDD_HHMMSS>/ (không bao giờ ghi đè); False: Output/<tên_video>/.
    `session_uid` ép một mã phiên cụ thể. report.json có thêm: session_uid, scored_at, processing_time_s, các đường dẫn tương đối, pause_frame/snapshot_path của từng lỗi."""
    if recorded_at:
        from badminton3d.database import _canonical_time
        canonical_recorded_at = _canonical_time(recorded_at)
        if canonical_recorded_at is None or len(recorded_at) != 19 or "T" in recorded_at:
            raise ValueError("--recorded-at phải theo định dạng YYYY-MM-DD HH:MM:SS")
    else:
        canonical_recorded_at = None
    t0 = time.perf_counter()
    stem = os.path.splitext(os.path.basename(video_path))[0]
    uid = session_uid or (unique_session_uid(out_root, stem) if timestamp else stem)
    ex = exercise or exercise_of(stem)
    out_dir = os.path.join(out_root, uid)
    os.makedirs(out_dir, exist_ok=True)
    shutil.rmtree(os.path.join(out_dir, snaps.SNAP_DIR), ignore_errors=True)       # chạy lại với --no-timestamp: bỏ ảnh lỗi của lần trước
    ident = {"session_uid": uid, "scored_at": datetime.now().isoformat(timespec="seconds"), "input_file_name": os.path.basename(video_path),
             "input_video_path": rel_to_root(video_path), "output_dir": rel_to_root(out_dir)}
    if canonical_recorded_at:
        ident["recorded_at"] = canonical_recorded_at
    if ex is None:
        res = {"video": stem, "status": "UNKNOWN_EXERCISE", "message": "Tên file phải chứa 'ready' hoặc 'serve' (vd. trainee_serve_01.mp4).", **ident}
        res["processing_time_s"] = round(time.perf_counter() - t0, 2)
        with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=2)
        return res, None
    ann = load_annotation(video_path)
    hand = ann.get("racket_hand") if ann.get("racket_hand") in ("left", "right") else racket_hand or cfg["camera_protocol"]["racket_hand"]
    df = get_pose(video_path, cfg, out_dir, force_pose, ann.get("person_roi"), share_cache=bool(timestamp or session_uid))
    ctx = build_context(df, cfg, ex, hand, ann.get("serve_windows_s"))
    ref = reference if reference is not None else try_reference(reference_dir, ex)
    res = analyze_context(ctx, cfg, ref, stem)
    res.update(ident)
    res["racket_hand"] = ctx.arm["side"] if ctx.arm else None
    res["warnings"] = make_warnings(res, ctx, ref, cfg)
    res["annotation_used"] = bool(ann)
    if "n_people" in df:                                              # nhiều người trong khung: nói rõ đã chọn người nào
        multi = float((df["n_people"] > 1).mean() * 100)
        if multi >= 10:
            res["warnings"].append(f"Có nhiều người trong khung ({multi:.0f}% frame). Hệ thống chọn người mục tiêu theo '{cfg['pose'].get('select', 'largest')}' "
                                   "và bám theo; nếu chọn sai người, khai báo vùng người tập bằng \"person_roi\": [x0, y0, x1, y1] (tỉ lệ 0–1) trong Input/<video>.json và chạy lại với --force-pose.")
        sw = int(df["switches"].max()) if "switches" in df else 0
        if sw:
            res["warnings"].append(f"Phải chọn lại người mục tiêu {sw} lần (mất dấu người): kiểm tra overlay xem có bám nhầm người khác không.")
    try:
        from badminton3d.videoqc import video_qc
        res["video_qc"] = video_qc(video_path, ctx, cfg)
        res["warnings"].extend(res["video_qc"]["warnings"])
    except Exception as exc:                                            # kiểm tra chất lượng không được làm hỏng việc chấm điểm
        res["video_qc"] = {"error": str(exc)}
    paths = {"report_json": "report.json", "report_html": "report.html", "dashboard": "dashboard.png", "angles_timeline": "angles_timeline.png",
             "quality": "quality.png", "angles_csv": "angles.csv", "pose_csv": "pose.csv"}
    charts.dashboard(ctx, res, cfg, os.path.join(out_dir, "dashboard.png"))
    charts.angles_timeline(ctx, ref, res, cfg, os.path.join(out_dir, "angles_timeline.png"))
    charts.quality_chart(res, cfg, os.path.join(out_dir, "quality.png"))
    write_angles_csv(ctx, os.path.join(out_dir, "angles.csv"))
    # ảnh chụp khoảnh khắc lỗi: chọn frame tiêu biểu (pause_frame) rồi vẽ khi dựng overlay (hoặc đọc riêng video nếu tắt overlay)
    try:
        reqs = snaps.locate_pause_frames(ctx, res, cfg)
        plan = snaps.plan_snapshots(reqs, out_dir)
    except Exception as exc:                                            # tìm frame lỗi không được làm hỏng việc chấm điểm
        reqs, plan = [], {}
        res["warnings"].append(f"Không dựng được ảnh chụp lỗi: {type(exc).__name__}: {exc}")
    if render:
        render_overlay(video_path, ctx, res, cfg, os.path.join(out_dir, "overlay.mp4"), snapshots=plan)
        paths["overlay"] = "overlay.mp4"
    elif plan:
        save_snapshots(video_path, ctx, res, plan)
    if reqs:
        snaps.apply_paths(reqs, out_dir)
        paths["snapshots_dir"] = snaps.SNAP_DIR
    res["files"] = paths
    with open(os.path.join(out_dir, "report.html"), "w", encoding="utf-8") as fh:
        fh.write(build_html(res, cfg, out_dir))
    res["processing_time_s"] = round(time.perf_counter() - t0, 2)        # từ lúc bắt đầu đọc video tới khi xuất xong báo cáo
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(to_py(res), fh, ensure_ascii=False, indent=2)
    return res, ctx


def save_history(res: dict, out_root: str, video_path: str, student_code: Optional[str] = None, full_name: Optional[str] = None,
                 recorded_at: Optional[str] = None) -> Optional[int]:
    """Ghi buổi vừa chấm vào CSDL lịch sử (app_data/badminton3d.db). Học viên lấy theo thứ tự: tham số -> <video>.json ("student_code", "student_name") -> học viên mặc định.
    Không bao giờ làm hỏng kết quả chấm: lỗi CSDL chỉ in cảnh báo."""
    from badminton3d.database import BadmintonDB, save_report_quietly
    uid = res.get("session_uid")
    if not uid:
        return None
    ann = load_annotation(video_path)
    code, name = student_code, full_name
    try:
        linked = BadmintonDB().get_student_for_video(video_path) if not student_code else None
    except (sqlite3.Error, OSError, ValueError):
        linked = None
    if linked:
        code = code or linked["student_code"]
        name = name or linked["full_name"]
    code = code or ann.get("student_code")
    name = name or ann.get("student_name")
    return save_report_quietly(os.path.join(out_root, uid, "report.json"), code, name, recorded_at=recorded_at)
