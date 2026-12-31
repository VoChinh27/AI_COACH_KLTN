"""Phiên chấm điểm (session): mã `session_uid` chống ghi đè, tìm lại phiên mới nhất của một video, đường dẫn tương đối so với thư mục gốc dự án.

    session_uid = <tên_video_gốc>_<YYYYMMDD_HHMMSS>        ví dụ  trainee_serve_01_20261204_231000
    Output/<session_uid>/  chứa report.json, report.html, overlay.mp4, angles.csv, pose.csv, snapshots/ ...

`--no-timestamp` (hoặc timestamp=False) giữ lại cách đặt tên cũ Output/<tên_video_gốc>/ để chạy đánh giá hàng loạt.
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

# Thư mục gốc dự án (chứa gói badminton3d/, Input/, Output/, app_data/). Mọi đường dẫn lưu trong CSDL và report.json là TƯƠNG ĐỐI so với thư mục này.
ROOT = Path(__file__).resolve().parents[1]
TS_FORMAT = "%Y%m%d_%H%M%S"
_TS = r"\d{8}_\d{6}"

PathLike = Union[str, "os.PathLike[str]"]


def make_session_uid(stem: str, now: Optional[datetime] = None) -> str:
    """`<tên_video_gốc>_<YYYYMMDD_HHMMSS>`; `now` chỉ để kiểm thử."""
    return f"{stem}_{(now or datetime.now()).strftime(TS_FORMAT)}"


def unique_session_uid(out_root: PathLike, stem: str, now: Optional[datetime] = None) -> str:
    """Như make_session_uid nhưng không bao giờ trùng thư mục có sẵn (hai lần chạy cùng một giây -> thêm hậu tố _2, _3...)."""
    uid = make_session_uid(stem, now)
    cand, k = uid, 1
    while os.path.exists(os.path.join(out_root, cand)):
        k += 1
        cand = f"{uid}_{k}"
    return cand


def session_pattern(stem: str) -> "re.Pattern[str]":
    return re.compile(rf"^{re.escape(stem)}_{_TS}(?:_\d+)?$")


def parse_session_time(session_uid: str) -> Optional[datetime]:
    m = re.search(rf"_({_TS})(?:_\d+)?$", session_uid)
    return datetime.strptime(m.group(1), TS_FORMAT) if m else None


def sessions_of(out_root: PathLike, stem: str) -> List[Path]:
    """Mọi thư mục kết quả của video `stem` trong out_root: các phiên có mốc thời gian và thư mục cũ Output/<stem>/. Cũ nhất -> mới nhất."""
    root = Path(out_root)
    if not root.is_dir():
        return []
    pat = session_pattern(stem)
    found = [d for d in root.iterdir() if d.is_dir() and (pat.match(d.name) or d.name == stem)]

    def key(d: Path):
        rj = d / "report.json"
        t = rj.stat().st_mtime if rj.is_file() else d.stat().st_mtime
        return (t, d.name)
    return sorted(found, key=key)


def latest_session_dir(out_root: PathLike, stem: str, need: str = "report.json") -> Optional[Path]:
    """Thư mục kết quả MỚI NHẤT của video `stem` có file `need` (None nếu chưa có)."""
    for d in reversed(sessions_of(out_root, stem)):
        if (d / need).is_file():
            return d
    return None


def find_pose_cache(out_root: PathLike, stem: str) -> Optional[Path]:
    """pose.csv đã trích trước đó của video này (phiên nào cũng được, mới nhất ưu tiên) để không phải chạy lại MediaPipe."""
    for d in reversed(sessions_of(out_root, stem)):
        if (d / "pose.csv").is_file():
            return d / "pose.csv"
    return None


def rel_to_root(path: PathLike, root: Optional[PathLike] = None) -> str:
    """Đường dẫn tương đối (dấu / ) so với thư mục gốc dự án; nằm ngoài thư mục gốc thì giữ nguyên đường dẫn tuyệt đối."""
    base = Path(root) if root is not None else ROOT
    p = Path(path)
    try:
        return p.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        try:
            r = os.path.relpath(p.resolve(), base.resolve())
        except ValueError:                                  # khác ổ đĩa (Windows)
            return p.resolve().as_posix()
        return Path(r).as_posix() if not r.startswith("..") else p.resolve().as_posix()


def from_root(rel: Optional[str], root: Optional[PathLike] = None) -> Optional[Path]:
    """Đổi đường dẫn lưu trong CSDL/report về đường dẫn thật trên máy hiện tại."""
    if not rel:
        return None
    p = Path(rel)
    return p if p.is_absolute() else (Path(root) if root is not None else ROOT) / p
