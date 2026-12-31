"""Phản hồi tư thế tức thời cho cửa sổ camera; điểm chính thức vẫn tính sau khi quay xong."""
from __future__ import annotations

import json
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

import cv2
import numpy as np

from badminton3d.angles import choose_arm, ready_features, serve_features
from badminton3d.cleaning import clean_pose
from badminton3d.pose_io import JOINTS, MP_IDX
from badminton3d.render import FrameEval, _skeleton, draw_panel, draw_status_icon, draw_texts_pil
from badminton3d.scoring import feature_score, severity

SERVE_PHASES = {
    "chuan_bi": "Chuẩn bị",
    "rut_vot": "Rút vợt",
    "danh_cau": "Chạm cầu",
    "ket_thuc": "Kết thúc",
}


class LiveFeedback:
    """Chấm từng khung hình đang xem theo khoảng chuẩn, không thay cho phân tích toàn video."""

    def __init__(self, exercise: str, cfg: dict, model_path: str, reference_path: str, racket_hand: str = "right"):
        import mediapipe as mp
        from mediapipe.tasks import python as mpp
        from mediapipe.tasks.python import vision

        self.exercise = exercise
        self.cfg = cfg
        self.racket_hand = racket_hand if racket_hand in ("left", "right") else "right"
        self.reference = json.loads(Path(reference_path).read_text(encoding="utf-8"))
        p = cfg["pose"]
        self.landmarker = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=mpp.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.IMAGE,
            num_poses=max(1, int(p.get("num_poses", 1))),
            min_pose_detection_confidence=float(p.get("min_detection_conf", 0.5)),
            min_pose_presence_confidence=float(p.get("min_presence_conf", 0.5)),
            min_tracking_confidence=float(p.get("min_tracking_conf", 0.5)),
        ))
        self.mp = mp
        self.min_rel = float(cfg["quality"].get("min_reliability_to_score", 0.4))
        self.value_history: dict[str, deque] = {}

    def close(self) -> None:
        self.landmarker.close()

    @staticmethod
    def _candidate_area(landmarks, width: int, height: int) -> float:
        ids = (11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)
        points = [(landmarks[i].x * width, landmarks[i].y * height) for i in ids if landmarks[i].visibility >= 0.3]
        if len(points) < 4:
            return 0.0
        points = np.asarray(points)
        return float(np.ptp(points[:, 0]) * np.ptp(points[:, 1]))

    def _pose_and_features(self, frame: np.ndarray):
        h, w = frame.shape[:2]
        result = self.landmarker.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB,
                                                       data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        if not result.pose_landmarks or not result.pose_world_landmarks:
            return None
        idx = max(range(len(result.pose_landmarks)), key=lambda i: self._candidate_area(result.pose_landmarks[i], w, h))
        image_lms, world_lms = result.pose_landmarks[idx], result.pose_world_landmarks[idx]
        xy, vis, presence, world = {}, {}, {}, {}
        for name, landmark_idx in MP_IDX.items():
            p, q = image_lms[landmark_idx], world_lms[landmark_idx]
            xy[name] = np.asarray([[p.x * w, p.y * h]], dtype=float)
            vis[name] = np.asarray([float(getattr(p, "visibility", 0.0))])
            present = getattr(p, "presence", None)
            presence[name] = np.asarray([float(p.visibility if present is None else present)])
            world[name] = np.asarray([[q.x, q.y, q.z]], dtype=float)

        pose = SimpleNamespace(n=1, fps=30.0, frames=np.asarray([0]), detected=np.asarray([True]),
                               xy=xy, vis=vis, presence=presence, w=world, width=w, height=h)
        clean = clean_pose(pose, self.cfg, interpolate=False, smooth=False)
        if self.exercise == "ready":
            arm = None
            features = ready_features(clean, self.cfg)
        else:
            arm = choose_arm(clean, self.racket_hand, self.min_rel)
            features = serve_features(clean, self.cfg, arm)
        return pose, clean, arm, features

    @staticmethod
    def _value(features: dict, name: str) -> tuple[float, float]:
        feature = features.get(name)
        if feature is None:
            return float("nan"), 0.0
        return float(feature["value"][0]), float(feature["rel"][0])

    def _select_reference(self, features: dict) -> tuple[str, dict]:
        if self.exercise == "ready":
            return "", self.reference.get("features", {})
        phases = self.reference.get("phases", {})
        best_name, best_refs, best_fit = "", {}, float("inf")
        for phase, refs in phases.items():
            offsets = []
            for name, ref in refs.items():
                value, rel = self._value(features, name)
                if not np.isfinite(value) or rel < self.min_rel:
                    continue
                tol = max(float(ref.get("tol", 0.0)), 1e-6)
                offsets.append(max(0.0, abs(value - float(ref["center"])) - tol) / tol)
            fit = float(np.mean(offsets)) if offsets else float("inf")
            if fit < best_fit:
                best_name, best_refs, best_fit = phase, refs, fit
        return best_name, best_refs

    def _frame_eval(self, features: dict) -> tuple[Optional[FrameEval], str]:
        phase, refs = self._select_reference(features)
        level_weights = self.cfg["scoring"]["level_weights"]
        decay = float(self.cfg["scoring"]["decay_factor"])
        rows, numerator, denominator = {}, 0.0, 0.0
        for name, ref in refs.items():
            value, rel = self._value(features, name)
            center, tol = float(ref["center"]), float(ref["tol"])
            row = {"feature": name, "label": ref.get("label", name), "level": ref.get("level", "SECONDARY"),
                   "unit": ref.get("unit", "°"), "center": center, "tol": tol, "rel": rel}
            if not np.isfinite(value) or rel < self.min_rel:
                row.update(status="NOT_ASSESSED", score=None, value=None if not np.isfinite(value) else value, dev=None)
            else:
                dev = value - center
                score = feature_score(value, center, tol, decay)
                row.update(status="OK" if abs(dev) <= tol else ("HIGH" if dev > 0 else "LOW"),
                           value=value, dev=dev, score=score, severity=severity(score))
                weight = float(level_weights.get(row["level"], 1.0)) * rel
                numerator += weight * score
                denominator += weight
            rows[name] = row
        if denominator <= 0:
            return None, phase
        label_map = self.cfg.get("features", {}).get("serve", {}).get("phase_labels", SERVE_PHASES)
        label = label_map.get(phase, SERVE_PHASES.get(phase, phase)) if phase else ""
        return FrameEval(numerator / denominator, label, rows), phase

    def _stabilize(self, features: dict) -> None:
        """Làm dịu dao động tức thời bằng trung vị 5 frame; frame thiếu khớp không bị nội suy."""
        for name, feature in features.items():
            value, rel = self._value(features, name)
            if not np.isfinite(value) or rel < self.min_rel:
                continue
            history = self.value_history.setdefault(name, deque(maxlen=5))
            history.append(value)
            feature["value"][0] = float(np.median(history))

    def draw(self, frame: np.ndarray) -> np.ndarray:
        detected = self._pose_and_features(frame)
        if detected is None:
            out = frame.copy()
            h, w = out.shape[:2]
            scale = min(h, w) / 540.0
            return draw_texts_pil(out, [("CHƯA THẤY TOÀN THÂN · HÃY ĐỨNG TRỌN TRONG KHUNG", (int(16 * scale), int(18 * scale)),
                                        max(16, int(20 * scale)), (255, 220, 90), True),
                                   ("PHẢN HỒI TỨC THỜI · KHÔNG PHẢI ĐIỂM CUỐI", (int(16 * scale), int(48 * scale)),
                                    max(13, int(16 * scale)), (255, 255, 255), True)])

        pose, clean, arm, features = detected
        self._stabilize(features)
        ctx = SimpleNamespace(pose=pose, clean=clean, exercise=self.exercise, feats=features, arm=arm)
        fe, phase = self._frame_eval(features)
        out = frame.copy()
        _skeleton(out, ctx, 0, 1.0, fe)
        idle = "Khớp chưa đủ rõ · chỉnh ánh sáng/góc máy" if fe is None else ""
        out = draw_panel(out, ctx, 0, fe, idle)
        if fe is not None:
            draw_status_icon(out, fe.passed)
        h, w = out.shape[:2]
        scale = min(h, w) / 540.0
        phase_text = f" · {SERVE_PHASES.get(phase, phase)}" if phase else ""
        out = draw_texts_pil(out, [(f"PHẢN HỒI TỨC THỜI{phase_text} · ĐIỂM CUỐI SAU KHI DỪNG", (int(w * 0.35), int(12 * scale)),
                                   max(13, int(16 * scale)), (255, 255, 255), True)])
        return out
