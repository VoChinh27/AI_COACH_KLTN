"""Ảnh chụp khoảnh khắc mắc lỗi: chọn frame tiêu biểu (`pause_frame`) cho từng lỗi rồi ghi đường dẫn ảnh vào report.json.

Quy tắc chọn pause_frame (mỗi lỗi một frame):
  * Lỗi góc/khoảng (score.errors, kind "LỖI CƠ BẢN"): trong các đoạn mà chính lỗi đó bị đánh dấu HIGH/LOW (một pha của một lần phát; hoặc một đoạn sẵn sàng),
    lấy frame có ĐỘ LỆCH LỚN NHẤT so với giá trị chuẩn, theo đúng chiều lệch của lỗi (cao hơn chuẩn -> giá trị lớn nhất, thấp hơn chuẩn -> nhỏ nhất).
    Không đo được frame nào -> frame ĐỈNH của pha lỗi (pha chạm cầu: frame chạm; pha khác: giữa pha).
  * Lỗi riêng của phát cầu (vung xả đà, nhấc gót): frame đỉnh của lỗi (cổ tay cao nhất so với vai / gót nhấc cao nhất) của lần phát tệ nhất.
Ảnh được vẽ bởi render.py (khung xương + đoạn lệch màu đỏ + nhãn lỗi đỏ) và lưu ở <thư mục kết quả>/snapshots/err_<stt>_<feature>.png.
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

import numpy as np

from badminton3d.analyze import Context

FAULT_FEATURES = ("follow_through", "heel_lift")
SNAP_DIR = "snapshots"


def _finite_best(series: np.ndarray, a: int, b: int, center: float, sign: float) -> Optional[int]:
    """Frame trong [a, b] có độ lệch (theo chiều `sign`) lớn nhất so với center; None nếu không có giá trị hợp lệ."""
    a, b = max(0, int(a)), min(int(b), len(series) - 1)
    if b < a:
        return None
    seg = sign * (np.asarray(series[a:b + 1], float) - center)
    if not np.isfinite(seg).any():
        return None
    return int(a + np.nanargmax(seg))


def _phase_peak(ctx: Context, unit_index: int, phase: str, a: int, b: int) -> int:
    """Frame đỉnh của pha: pha chạm cầu = frame chạm (peak của lần phát), pha khác = giữa pha."""
    if ctx.exercise == "serve" and phase == "danh_cau" and ctx.serve_seg is not None and unit_index < len(ctx.serve_seg.reps):
        return int(min(max(ctx.serve_seg.reps[unit_index].peak, a), b))
    return int((a + b) // 2)


def _candidate_ranges(res: dict, err: dict) -> List[Tuple[int, int, int, Optional[str]]]:
    """[(chỉ số đơn vị, frame đầu, frame cuối, pha)] nơi lỗi `err` thật sự bị đánh dấu HIGH/LOW."""
    out = []
    feat, phase = err["feature"], err.get("phase")
    for ui, u in enumerate((res.get("score") or {}).get("units", [])):
        if u.get("score") is None:
            continue
        if "phases" in u:                                        # phát cầu: theo từng pha
            for ph, p in u["phases"].items():
                if phase and ph != phase:
                    continue
                if any(r["feature"] == feat and r.get("status") in ("HIGH", "LOW") for r in p.get("features", [])):
                    out.append((ui, p["frames"][0], p["frames"][1], ph))
        elif any(r["feature"] == feat and r.get("status") in ("HIGH", "LOW") for r in u.get("features", [])):   # sẵn sàng: theo đoạn
            out.append((ui, u["frames"][0], u["frames"][1], None))
    return out


def _angle_pause(ctx: Context, res: dict, err: dict) -> Optional[int]:
    feat = err["feature"]
    ranges = _candidate_ranges(res, err)
    f = ctx.feats.get(feat)
    sign = 1.0 if err.get("dev", 0.0) >= 0 else -1.0
    best, best_dev = None, -np.inf
    if f is not None:
        for _, a, b, _ph in ranges:
            fr = _finite_best(f["value"], a, b, float(err["center"]), sign)
            if fr is None:
                continue
            d = sign * (float(f["value"][fr]) - float(err["center"]))
            if d > best_dev:
                best, best_dev = fr, d
    if best is not None:
        return best
    if ranges:                                                   # không có số đo theo frame: dùng frame đỉnh của pha lỗi đầu tiên
        ui, a, b, ph = ranges[0]
        return _phase_peak(ctx, ui, ph or "", a, b)
    return None


def _fault_pause(ctx: Context, unit_index: int, feature: str, cfg: dict) -> Optional[int]:
    from badminton3d.faults import follow_through_frame, heel_lift_frame
    if ctx.serve_seg is None or unit_index >= len(ctx.serve_seg.reps) or not ctx.arm:
        return None
    rep = ctx.serve_seg.reps[unit_index]
    try:
        return follow_through_frame(ctx, rep, cfg) if feature == "follow_through" else heel_lift_frame(ctx, rep, cfg)
    except (KeyError, IndexError, ValueError):
        return None


def locate_pause_frames(ctx: Context, res: dict, cfg: dict) -> List[dict]:
    """Gán `pause_frame` cho từng phần tử score.errors và từng lỗi riêng trong score.units[*].faults. Trả danh sách yêu cầu chụp ảnh (chưa có tên file)."""
    sc = res.get("score")
    if not sc:
        return []
    # 1) lỗi riêng của từng lần phát
    fault_best: Dict[str, Tuple[float, dict]] = {}
    for ui, u in enumerate(sc.get("units", [])):
        for fl in u.get("faults", []) or []:
            fr = _fault_pause(ctx, ui, fl["feature"], cfg)
            if fr is None:
                a, b = fl["frames"]
                fr = int((a + b) // 2)                           # không đo lại được: giữa đoạn lỗi
            fl["pause_frame"] = int(fr)
            fl.setdefault("snapshot_path", None)
            cur = fault_best.get(fl["feature"])
            if cur is None or float(fl["value"]) > cur[0]:
                fault_best[fl["feature"]] = (float(fl["value"]), fl)
    # 2) bảng lỗi
    reqs = []
    for stt, e in enumerate(sc.get("errors", []), 1):
        e.setdefault("snapshot_path", None)
        if e["feature"] in FAULT_FEATURES and e["feature"] in fault_best:
            pf = fault_best[e["feature"]][1]["pause_frame"]
        else:
            pf = _angle_pause(ctx, res, e)
        e["pause_frame"] = None if pf is None else int(pf)
        if pf is not None:
            reqs.append({"stt": stt, "frame": int(pf), "feature": e["feature"], "target": e, "error": e})
    for u in sc.get("units", []):
        for fl in u.get("faults", []) or []:
            if fl.get("pause_frame") is not None:
                st = next((r["stt"] for r in reqs if r["feature"] == fl["feature"]), None)
                if st is not None:
                    reqs.append({"stt": st, "frame": int(fl["pause_frame"]), "feature": fl["feature"], "target": fl, "error": fl, "unit": u["id"]})
    return reqs


def plan_snapshots(reqs: List[dict], out_dir: str) -> Dict[int, List[dict]]:
    """Đặt tên file ảnh: err_<stt>_<feature>.png. Các yêu cầu cùng (frame, feature) dùng chung một ảnh; lỗi riêng ở lần phát khác frame thêm hậu tố _<mã lần phát>.
    Trả {frame: [yêu cầu có 'file' (đường dẫn đầy đủ) và 'rel' (tương đối so với thư mục kết quả)]} để vòng lặp video chụp đúng frame."""
    names: Dict[Tuple[int, str], str] = {}
    by_frame: Dict[int, List[dict]] = {}
    for r in reqs:
        key = (r["frame"], r["feature"])
        if key not in names:
            base = f"err_{r['stt']}_{r['feature']}"
            name = base + (f"_{r['unit']}" if r.get("unit") else "") + ".png"
            while name in names.values():
                name = name[:-4] + "_b.png"
            names[key] = name
            by_frame.setdefault(r["frame"], []).append({**r, "rel": f"{SNAP_DIR}/{name}", "file": os.path.join(out_dir, SNAP_DIR, name)})
        r["rel"] = f"{SNAP_DIR}/{names[key]}"
    return by_frame


def apply_paths(reqs: List[dict], out_dir: str) -> int:
    """Ghi `snapshot_path` (tương đối so với thư mục kết quả) vào lỗi nếu file ảnh thật sự đã được ghi. Trả số ảnh đã có."""
    n = 0
    for r in reqs:
        ok = os.path.isfile(os.path.join(out_dir, r["rel"]))
        r["target"]["snapshot_path"] = r["rel"] if ok else None
        n += int(ok)
    return n
