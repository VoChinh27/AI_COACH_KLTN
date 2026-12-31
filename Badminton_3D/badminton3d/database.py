"""CSDL SQLite độc lập của Cầu lông 3D: lịch sử tập luyện từng học viên (app_data/badminton3d.db, nằm trong thư mục gốc dự án).

    students ─< sessions ─< session_phases
                   └────< session_findings

Mọi đường dẫn file lưu trong CSDL là đường dẫn TƯƠNG ĐỐI so với thư mục gốc dự án (dấu "/"), nên chép cả thư mục dự án sang máy khác vẫn dùng được;
đổi lại thành đường dẫn thật bằng `BadmintonDB.resolve(path)`.

    db = BadmintonDB()                                            # app_data/badminton3d.db
    db.save_session_from_report("Output/trainee_serve_01_20261204_231000/report.json", "HV001", "Nguyễn Văn A")
    db.get_student_history("HV001", exercise="serve")             # các buổi tập, ngày tập tăng dần
    db.get_top_errors("HV001")                                    # lỗi hay gặp nhất, xếp theo tổng điểm bị mất
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from badminton3d.session import ROOT, from_root, rel_to_root

DB_RELATIVE = "app_data/badminton3d.db"
DEFAULT_STUDENT_CODE = "HV_MAC_DINH"
DEFAULT_STUDENT_NAME = "Học viên mặc định"
PathLike = Union[str, "os.PathLike[str]"]

PHASE_VN = {"chuan_bi": "Chuẩn bị", "rut_vot": "Rút vợt", "danh_cau": "Chạm cầu", "ket_thuc": "Kết thúc"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    student_code  TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS student_input_videos (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id       INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    exercise         TEXT,
    input_video_path TEXT NOT NULL UNIQUE,
    created_at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS coaches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    coach_code  TEXT NOT NULL UNIQUE,
    full_name   TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS coach_reference_videos (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    coach_id         INTEGER NOT NULL REFERENCES coaches(id) ON DELETE CASCADE,
    exercise         TEXT,
    input_video_path TEXT NOT NULL UNIQUE,
    created_at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uid        TEXT NOT NULL UNIQUE,
    student_id         INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    exercise           TEXT,
    racket_hand        TEXT,
    recorded_at        TEXT,
    scored_at          TEXT,
    input_file_name    TEXT,
    input_video_path   TEXT,
    output_dir         TEXT,
    overlay_video_path TEXT,
    report_html_path   TEXT,
    report_json_path   TEXT,
    overall_score      REAL,
    grade              TEXT,
    processing_time_s  REAL
);
CREATE TABLE IF NOT EXISTS session_phases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    phase_name  TEXT NOT NULL,
    start_frame INTEGER,
    end_frame   INTEGER,
    score       REAL,
    is_scored   INTEGER NOT NULL DEFAULT 0,
    summary     TEXT
);
CREATE TABLE IF NOT EXISTS session_findings (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    phase_name       TEXT,
    feature_key      TEXT NOT NULL,
    display_name     TEXT,
    status           TEXT,
    student_value    REAL,
    reference_center REAL,
    tolerance        REAL,
    score            REAL,
    lost_points      REAL,
    message          TEXT,
    pause_frame      INTEGER,
    snapshot_path    TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_student          ON sessions(student_id);
CREATE INDEX IF NOT EXISTS idx_sessions_student_exercise ON sessions(student_id, exercise);
CREATE INDEX IF NOT EXISTS idx_sessions_scored_at        ON sessions(scored_at);
CREATE INDEX IF NOT EXISTS idx_phases_session            ON session_phases(session_id);
CREATE INDEX IF NOT EXISTS idx_findings_session          ON session_findings(session_id);
CREATE INDEX IF NOT EXISTS idx_findings_feature          ON session_findings(feature_key);
CREATE INDEX IF NOT EXISTS idx_coach_videos_coach         ON coach_reference_videos(coach_id);
CREATE INDEX IF NOT EXISTS idx_coach_videos_exercise      ON coach_reference_videos(exercise);
CREATE INDEX IF NOT EXISTS idx_student_videos_student     ON student_input_videos(student_id);
CREATE INDEX IF NOT EXISTS idx_student_videos_exercise    ON student_input_videos(exercise);
"""


def _num(x: Any) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and v not in (float("inf"), float("-inf")) else None


def _int(x: Any) -> Optional[int]:
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def _canonical_time(value: str) -> Optional[str]:
    """Convert ISO timestamps to a sortable local timestamp (YYYY-MM-DD HH:MM:SS)."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt.replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def _video_recorded_at(video_path: Optional[PathLike], root: Path) -> Optional[str]:
    """Use container creation_time via ffprobe; fall back to the video file mtime."""
    if not video_path:
        return None
    path = Path(video_path)
    if not path.is_absolute():
        path = root / path
    if not path.is_file():
        return None
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            proc = subprocess.run(
                [ffprobe, "-v", "quiet", "-print_format", "json", "-show_entries",
                 "format_tags=creation_time:stream_tags=creation_time", str(path)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10, check=False,
            )
            if proc.returncode == 0:
                metadata = json.loads(proc.stdout or "{}")
                candidates = []
                for stream in metadata.get("streams", []):
                    candidates.append((stream.get("tags") or {}).get("creation_time"))
                candidates.append(((metadata.get("format") or {}).get("tags") or {}).get("creation_time"))
                for candidate in candidates:
                    normalized = _canonical_time(candidate)
                    if normalized:
                        return normalized
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except OSError:
        return None


class BadmintonDB:
    """Lớp truy cập CSDL. Mỗi thao tác mở/đóng kết nối riêng nên dùng an toàn giữa giao diện Streamlit và dòng lệnh chạy cùng lúc."""

    def __init__(self, db_path: Optional[PathLike] = None, root: Optional[PathLike] = None):
        self.root = Path(root) if root is not None else ROOT
        self.path = Path(db_path) if db_path is not None else self.root / DB_RELATIVE
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as con, con:
            con.executescript(SCHEMA)
            columns = {row[1] for row in con.execute("PRAGMA table_info(sessions)")}
            if "recorded_at" not in columns:
                con.execute("ALTER TABLE sessions ADD COLUMN recorded_at TEXT")
            con.execute("CREATE INDEX IF NOT EXISTS idx_sessions_student_exercise_recorded_at ON sessions(student_id, exercise, recorded_at)")
            # Preserve old rows and backfill their best available capture date once.
            legacy = con.execute("SELECT id, input_video_path, scored_at FROM sessions WHERE recorded_at IS NULL OR recorded_at = ''").fetchall()
            for row in legacy:
                capture_time = _video_recorded_at(row["input_video_path"], self.root)
                con.execute("UPDATE sessions SET recorded_at = ? WHERE id = ?", (capture_time or _canonical_time(row["scored_at"]) or row["scored_at"], row["id"]))

    # ---------------------------------------------------------------- nền tảng
    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.path), timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON;")             # SQLite tắt khoá ngoại theo mặc định: phải bật ở MỖI kết nối
        return con

    def rel(self, path: PathLike) -> str:
        """Đường dẫn tương đối so với thư mục gốc dự án (để lưu)."""
        return rel_to_root(path, self.root)

    def resolve(self, rel: Optional[str]) -> Optional[Path]:
        """Đường dẫn đã lưu -> đường dẫn thật trên máy hiện tại."""
        return from_root(rel, self.root)

    # ---------------------------------------------------------------- học viên
    def get_or_create_student(self, student_code: str, full_name: Optional[str] = None) -> int:
        """Trả `id` học viên; chưa có thì tạo. Có full_name khác tên đang lưu thì cập nhật tên."""
        code = (student_code or "").strip()
        if not code:
            raise ValueError("Mã học viên (student_code) không được để trống.")
        with closing(self._connect()) as con, con:
            row = con.execute("SELECT id, full_name FROM students WHERE student_code = ?", (code,)).fetchone()
            if row is not None:
                if full_name and full_name.strip() and full_name.strip() != row["full_name"]:
                    con.execute("UPDATE students SET full_name = ? WHERE id = ?", (full_name.strip(), row["id"]))
                return int(row["id"])
            cur = con.execute("INSERT INTO students(student_code, full_name, created_at) VALUES (?, ?, ?)",
                              (code, (full_name or code).strip(), datetime.now().isoformat(timespec="seconds")))
            return int(cur.lastrowid)

    def get_student(self, student_code: str) -> Optional[dict]:
        with closing(self._connect()) as con:
            row = con.execute("SELECT * FROM students WHERE student_code = ?", (student_code,)).fetchone()
        return dict(row) if row else None

    def list_students(self) -> List[dict]:
        with closing(self._connect()) as con:
            rows = con.execute("SELECT s.*, (SELECT COUNT(*) FROM sessions x WHERE x.student_id = s.id) AS n_sessions, "
                               "(SELECT COUNT(*) FROM student_input_videos v WHERE v.student_id = s.id) AS n_videos "
                               "FROM students s ORDER BY s.student_code").fetchall()
        return [dict(r) for r in rows]

    def get_student_videos(self, student_code: str) -> List[dict]:
        with closing(self._connect()) as con:
            rows = con.execute("SELECT v.* FROM student_input_videos v JOIN students s ON s.id = v.student_id "
                               "WHERE s.student_code = ? ORDER BY v.exercise, v.input_video_path", (student_code.strip(),)).fetchall()
        return [dict(r) for r in rows]

    def unlink_student_video(self, student_code: str, video_path: PathLike) -> bool:
        """Gỡ video khỏi hồ sơ học viên; không xoá file video hoặc kết quả chấm trên đĩa."""
        p = Path(video_path)
        if not p.is_absolute():
            p = self.root / p
        relative = self.rel(p)
        with closing(self._connect()) as con, con:
            return con.execute(
                "DELETE FROM student_input_videos WHERE input_video_path = ? AND student_id = "
                "(SELECT id FROM students WHERE student_code = ?)",
                (relative, student_code.strip()),
            ).rowcount > 0

    def link_student_video(self, student_code: str, full_name: Optional[str], video_path: PathLike, exercise: Optional[str] = None) -> None:
        path = Path(video_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Không tìm thấy video học viên: {path}")
        try:
            relative = path.relative_to(self.root.resolve()).as_posix()
        except ValueError as exc:
            raise ValueError("Video học viên phải nằm bên trong thư mục dự án để lưu đường dẫn tương đối.") from exc
        student_id = self.get_or_create_student(student_code, full_name)
        with closing(self._connect()) as con, con:
            con.execute("INSERT INTO student_input_videos(student_id, exercise, input_video_path, created_at) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(input_video_path) DO UPDATE SET student_id = excluded.student_id, exercise = excluded.exercise",
                        (student_id, exercise, relative, datetime.now().isoformat(timespec="seconds")))
            con.execute("UPDATE sessions SET student_id = ? WHERE input_video_path = ?", (student_id, relative))

    def get_student_for_video(self, video_path: PathLike) -> Optional[dict]:
        relative = self.rel(video_path)
        if Path(relative).is_absolute() or relative.startswith("../"):
            return None
        with closing(self._connect()) as con:
            row = con.execute("SELECT s.student_code, s.full_name FROM student_input_videos v "
                              "JOIN students s ON s.id = v.student_id WHERE v.input_video_path = ?", (relative,)).fetchone()
        return dict(row) if row else None

    # ---------------------------------------------------------------- huấn luyện viên và video tham chiếu
    def get_or_create_coach(self, coach_code: str, full_name: Optional[str] = None) -> int:
        code = (coach_code or "").strip()
        if not code:
            raise ValueError("Mã huấn luyện viên (coach_code) không được để trống.")
        with closing(self._connect()) as con, con:
            row = con.execute("SELECT id, full_name FROM coaches WHERE coach_code = ?", (code,)).fetchone()
            if row:
                if full_name and full_name.strip() and full_name.strip() != row["full_name"]:
                    con.execute("UPDATE coaches SET full_name = ? WHERE id = ?", (full_name.strip(), row["id"]))
                return int(row["id"])
            cur = con.execute("INSERT INTO coaches(coach_code, full_name, created_at) VALUES (?, ?, ?)",
                              (code, (full_name or code).strip(), datetime.now().isoformat(timespec="seconds")))
            return int(cur.lastrowid)

    def list_coaches(self) -> List[dict]:
        with closing(self._connect()) as con:
            rows = con.execute("SELECT c.*, (SELECT COUNT(*) FROM coach_reference_videos v WHERE v.coach_id = c.id) AS n_videos "
                               "FROM coaches c ORDER BY c.coach_code").fetchall()
        return [dict(r) for r in rows]

    def get_coach(self, coach_code: str) -> Optional[dict]:
        with closing(self._connect()) as con:
            row = con.execute("SELECT * FROM coaches WHERE coach_code = ?", (coach_code.strip(),)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["videos"] = [dict(v) for v in con.execute(
                "SELECT * FROM coach_reference_videos WHERE coach_id = ? ORDER BY exercise, input_video_path", (row["id"],)
            ).fetchall()]
        return result

    def unlink_coach_video(self, coach_code: str, video_path: PathLike) -> bool:
        """Gỡ video tham chiếu khỏi hồ sơ HLV; không xoá file video hoặc chuẩn đã dựng."""
        p = Path(video_path)
        if not p.is_absolute():
            p = self.root / p
        relative = self.rel(p)
        with closing(self._connect()) as con, con:
            return con.execute(
                "DELETE FROM coach_reference_videos WHERE input_video_path = ? AND coach_id = "
                "(SELECT id FROM coaches WHERE coach_code = ?)",
                (relative, coach_code.strip()),
            ).rowcount > 0

    def link_coach_video(self, coach_code: str, full_name: Optional[str], video_path: PathLike, exercise: Optional[str] = None) -> None:
        path = Path(video_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Không tìm thấy video tham chiếu: {path}")
        try:
            relative = path.relative_to(self.root.resolve()).as_posix()
        except ValueError as exc:
            raise ValueError("Video HLV phải nằm bên trong thư mục dự án để lưu đường dẫn tương đối.") from exc
        coach_id = self.get_or_create_coach(coach_code, full_name)
        with closing(self._connect()) as con, con:
            con.execute("INSERT INTO coach_reference_videos(coach_id, exercise, input_video_path, created_at) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(input_video_path) DO UPDATE SET coach_id = excluded.coach_id, exercise = excluded.exercise",
                        (coach_id, exercise, relative, datetime.now().isoformat(timespec="seconds")))

    # ---------------------------------------------------------------- lưu một phiên từ report.json
    def save_session_from_report(self, report_json_path: PathLike, student_code: str, full_name: Optional[str] = None, recorded_at: Optional[str] = None) -> int:
        """Đọc report.json rồi ghi học viên (nếu mới), buổi tập, các pha và các lỗi. Gọi lại với cùng session_uid thì GHI ĐÈ bản ghi cũ của phiên đó (không nhân đôi).
        Trả `sessions.id`."""
        rp = Path(report_json_path)
        if not rp.is_file():
            raise FileNotFoundError(f"Không thấy report.json: {rp}")
        rep = json.loads(rp.read_text(encoding="utf-8"))
        out_dir = rp.parent
        uid = rep.get("session_uid") or out_dir.name
        sc = rep.get("score") or {}
        scored_at = rep.get("scored_at") or datetime.fromtimestamp(rp.stat().st_mtime).isoformat(timespec="seconds")
        explicit_recorded_at = recorded_at or rep.get("recorded_at")
        if explicit_recorded_at:
            capture_time = _canonical_time(explicit_recorded_at)
            if capture_time is None:
                raise ValueError("recorded_at phải theo định dạng YYYY-MM-DD HH:MM:SS")
        else:
            capture_time = _video_recorded_at(rep.get("input_video_path"), self.root)
        capture_time = capture_time or _canonical_time(scored_at) or scored_at
        html, overlay = out_dir / "report.html", out_dir / "overlay.mp4"
        input_name = rep.get("input_file_name") or (rep.get("video") and f"{rep['video']}.mp4")
        row = {"session_uid": uid, "exercise": rep.get("exercise"), "racket_hand": rep.get("racket_hand"), "recorded_at": capture_time, "scored_at": scored_at, "input_file_name": input_name,
               "input_video_path": rep.get("input_video_path"), "output_dir": self.rel(out_dir), "overlay_video_path": self.rel(overlay) if overlay.is_file() else None,
               "report_html_path": self.rel(html) if html.is_file() else None, "report_json_path": self.rel(rp), "overall_score": _num(sc.get("overall")),
               "grade": sc.get("grade"), "processing_time_s": _num(rep.get("processing_time_s"))}
        student_id = self.get_or_create_student(student_code, full_name)
        with closing(self._connect()) as con, con:                    # một giao dịch: lỗi giữa chừng thì không để lại bản ghi dở
            old = con.execute("SELECT id FROM sessions WHERE session_uid = ?", (uid,)).fetchone()
            cols = list(row)
            if old is not None:
                sid = int(old["id"])
                con.execute(f"UPDATE sessions SET student_id = ?, {', '.join(c + ' = ?' for c in cols)} WHERE id = ?", (student_id, *[row[c] for c in cols], sid))
                con.execute("DELETE FROM session_phases WHERE session_id = ?", (sid,))
                con.execute("DELETE FROM session_findings WHERE session_id = ?", (sid,))
            else:
                cur = con.execute(f"INSERT INTO sessions(student_id, {', '.join(cols)}) VALUES (?, {', '.join('?' for _ in cols)})", (student_id, *[row[c] for c in cols]))
                sid = int(cur.lastrowid)
            con.executemany("INSERT INTO session_phases(session_id, phase_name, start_frame, end_frame, score, is_scored, summary) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            [(sid, *r) for r in self._phase_rows(rep)])
            con.executemany("INSERT INTO session_findings(session_id, phase_name, feature_key, display_name, status, student_value, reference_center, tolerance, score,"
                            " lost_points, message, pause_frame, snapshot_path) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            [(sid, *r) for r in self._finding_rows(sc, out_dir)])
        return sid

    @staticmethod
    def _phase_rows(rep: dict) -> List[tuple]:
        """(phase_name, start_frame, end_frame, score, is_scored, summary) cho từng pha của từng lần phát (serve) hoặc từng đoạn sẵn sàng (ready)."""
        rows = []
        for u in (rep.get("score") or {}).get("units", []):
            if "phases" in u:                                           # phát cầu: mỗi lần phát có tối đa 4 pha
                for ph, p in u["phases"].items():
                    bad = [r.get("label") or r["feature"] for r in p.get("features", []) if r.get("status") in ("HIGH", "LOW")]
                    sc = _num(p.get("score"))
                    txt = f"Lần phát {u['id']} – {PHASE_VN.get(ph, ph)}: " + ("chưa đủ dữ liệu để chấm" if sc is None else f"{sc:.0f} điểm" + (f"; lệch: {', '.join(bad)}" if bad else "; các góc đều đạt"))
                    fr = p.get("frames") or [None, None]
                    rows.append((ph, _int(fr[0]), _int(fr[1]), sc, int(sc is not None), txt))
            else:                                                       # sẵn sàng: một đoạn = một "pha"
                bad = [r.get("label") or r["feature"] for r in u.get("features", []) if r.get("status") in ("HIGH", "LOW")]
                sc = _num(u.get("score"))
                txt = f"Đoạn {u['id']} ({u.get('duration_s', 0):.1f} s): " + ("chưa đủ dữ liệu để chấm" if sc is None else f"{sc:.0f} điểm" + (f"; lệch: {', '.join(bad)}" if bad else "; các góc đều đạt"))
                fr = u.get("frames") or [None, None]
                rows.append((f"san_sang_{u['id']}", _int(fr[0]), _int(fr[1]), sc, int(sc is not None), txt))
            for f in u.get("faults", []) or []:                         # lỗi riêng ghi nhận như một dòng tóm tắt của lần phát
                fr = f.get("frames") or [None, None]
                rows.append((f["feature"], _int(fr[0]), _int(fr[1]), None, 0, f"Lần phát {u['id']} – {f.get('label')}: trừ {f.get('penalty', 0):.0f} điểm"))
        return rows

    def _finding_rows(self, sc: dict, out_dir: Path) -> List[tuple]:
        rows = []
        for e in sc.get("errors", []) or []:
            snap = e.get("snapshot_path")
            rows.append((e.get("phase") or e.get("where"), e["feature"], e.get("label"), "HIGH" if float(e.get("dev") or 0.0) >= 0 else "LOW", _num(e.get("value")), _num(e.get("center")),
                         _num(e.get("tol")), _num(e.get("score")), _num(e.get("lost_points")), e.get("advice"), _int(e.get("pause_frame")),
                         self.rel(out_dir / snap) if snap else None))       # snapshot_path trong report.json tính từ thư mục kết quả -> đổi sang tính từ thư mục gốc dự án
        return rows

    # ---------------------------------------------------------------- truy vấn
    def get_student_history(self, student_code: str, exercise: Optional[str] = None) -> List[dict]:
        """Các buổi tập theo recorded_at tăng dần để vẽ xu hướng tiến bộ. Mỗi dòng kèm n_findings và n_phases_scored."""
        sql = ("SELECT s.*, st.student_code, st.full_name,"
               " (SELECT COUNT(*) FROM session_findings f WHERE f.session_id = s.id) AS n_findings,"
               " (SELECT COUNT(*) FROM session_phases p WHERE p.session_id = s.id AND p.is_scored = 1) AS n_phases_scored"
               " FROM sessions s JOIN students st ON st.id = s.student_id WHERE st.student_code = ?")
        args: list = [student_code]
        if exercise:
            sql += " AND s.exercise = ?"
            args.append(exercise)
        sql += " ORDER BY s.recorded_at ASC, s.id ASC"
        with closing(self._connect()) as con:
            return [dict(r) for r in con.execute(sql, args).fetchall()]

    def get_top_errors(self, student_code: str, exercise: Optional[str] = None, limit: int = 10) -> List[dict]:
        """Lỗi học viên hay mắc nhất, xếp theo TỔNG điểm bị mất: feature_key, tên, số buổi mắc, số lần xuất hiện, tổng/TB điểm mất, giá trị TB, lần gần nhất."""
        sql = ("SELECT f.feature_key AS feature_key, MAX(f.display_name) AS display_name, COUNT(DISTINCT f.session_id) AS n_sessions, COUNT(*) AS n_occurrences,"
               " ROUND(SUM(COALESCE(f.lost_points, 0)), 2) AS total_lost_points, ROUND(AVG(COALESCE(f.lost_points, 0)), 2) AS avg_lost_points,"
               " AVG(f.student_value) AS avg_student_value, AVG(f.reference_center) AS reference_center, MAX(s.scored_at) AS last_seen,"
               " GROUP_CONCAT(DISTINCT f.phase_name) AS phases"
               " FROM session_findings f JOIN sessions s ON s.id = f.session_id JOIN students st ON st.id = s.student_id WHERE st.student_code = ?")
        args: list = [student_code]
        if exercise:
            sql += " AND s.exercise = ?"
            args.append(exercise)
        sql += " GROUP BY f.feature_key ORDER BY total_lost_points DESC, n_sessions DESC LIMIT ?"
        args.append(int(limit))
        with closing(self._connect()) as con:
            return [dict(r) for r in con.execute(sql, args).fetchall()]

    def get_session(self, session_uid: str) -> Optional[dict]:
        """Một buổi tập đầy đủ: thông tin + danh sách pha + danh sách lỗi."""
        with closing(self._connect()) as con:
            s = con.execute("SELECT s.*, st.student_code, st.full_name FROM sessions s JOIN students st ON st.id = s.student_id WHERE s.session_uid = ?", (session_uid,)).fetchone()
            if s is None:
                return None
            out = dict(s)
            out["phases"] = [dict(r) for r in con.execute("SELECT * FROM session_phases WHERE session_id = ? ORDER BY id", (s["id"],)).fetchall()]
            out["findings"] = [dict(r) for r in con.execute("SELECT * FROM session_findings WHERE session_id = ? ORDER BY lost_points DESC, id", (s["id"],)).fetchall()]
        return out

    def delete_session(self, session_uid: str) -> bool:
        """Xoá bản ghi một buổi tập (pha và lỗi xoá theo nhờ ON DELETE CASCADE). Không xoá file kết quả."""
        with closing(self._connect()) as con, con:
            return con.execute("DELETE FROM sessions WHERE session_uid = ?", (session_uid,)).rowcount > 0

    def delete_student(self, student_code: str) -> bool:
        """Xoá hồ sơ, các liên kết video và lịch sử trong CSDL; không xoá tệp trên đĩa."""
        with closing(self._connect()) as con, con:
            return con.execute("DELETE FROM students WHERE student_code = ?", (student_code,)).rowcount > 0

    def delete_coach(self, coach_code: str) -> bool:
        """Xoá hồ sơ HLV và liên kết video tham chiếu trong CSDL; không xoá tệp trên đĩa."""
        with closing(self._connect()) as con, con:
            return con.execute("DELETE FROM coaches WHERE coach_code = ?", (coach_code,)).rowcount > 0


def save_report_quietly(report_json_path: PathLike, student_code: Optional[str] = None, full_name: Optional[str] = None,
                        db_path: Optional[PathLike] = None, recorded_at: Optional[str] = None) -> Optional[int]:
    """Dùng ở cuối luồng chạy: ghi CSDL nhưng KHÔNG BAO GIỜ làm hỏng việc chấm điểm (lỗi CSDL chỉ in cảnh báo). Trả sessions.id hoặc None."""
    try:
        return BadmintonDB(db_path).save_session_from_report(report_json_path, student_code or DEFAULT_STUDENT_CODE,
                                                              full_name or (DEFAULT_STUDENT_NAME if not student_code else None), recorded_at)
    except (sqlite3.Error, OSError, ValueError, KeyError) as exc:
        print(f"  ⚠ Chưa lưu được vào CSDL lịch sử ({type(exc).__name__}: {exc}). Kết quả chấm điểm vẫn nguyên vẹn.")
        return None
