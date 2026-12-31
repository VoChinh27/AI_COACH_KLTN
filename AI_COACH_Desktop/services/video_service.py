from math import isfinite
from pathlib import Path

import cv2


VIDEO_EXTENSIONS = (".mp4", ".mov", ".avi", ".mkv", ".m4v", ".webm")


def probe_video(path):
    path = Path(path)
    if not path.is_file() or path.suffix.lower() not in VIDEO_EXTENSIONS:
        raise ValueError("Chọn một tệp video hợp lệ (.mp4, .mov, .avi, .mkv, .m4v, .webm).")
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError("Không đọc được video. Kiểm tra tệp và codec.")
        ok, frame = cap.read()
        fps = cap.get(cv2.CAP_PROP_FPS)
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not ok or not isfinite(fps) or fps <= 0 or frames <= 0:
            raise ValueError("Không đọc được khung hình, tốc độ hoặc tổng số khung hình.")
        h, w = frame.shape[:2]
        return {"fps": fps, "width": w, "height": h, "frames": frames,
                "duration_s": frames / fps, "original_name": path.name}
    finally:
        cap.release()

