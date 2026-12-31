from collections import Counter
from pathlib import Path
import sqlite3

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox,
                             QVBoxLayout, QWidget)

from ...core.result_schema import artifact_path
from ...core.sport_registry import EXERCISES, exercise_name
from ...database.repositories import archive_person, delete_session, list_sessions, people
from ...services.progress_service import fault_frequency
from ...services.reference_service import add_reference_video, reference_info, reference_videos
from ...services.report_service import display
from ...services.video_service import probe_video
from ..widgets.common import button, card, combo, fill_table, label, page, populate, selected, table
from ..widgets.image_viewer import open_image_files
from ..widgets.video import VideoPlayer
from .analysis import VIDEO_FILTER


class PeoplePage(QWidget):
    def __init__(self, window, table_name, sport=None):
        super().__init__()
        self.window, self.table_name = window, table_name
        self.coach = table_name == "coaches"
        self.sport = sport
        body, layout = page()
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm theo mã hoặc họ tên…")
        self.search.textChanged.connect(self.refresh)
        self.active = combo([("Đang hoạt động", True), ("Đã lưu trữ", False), ("Tất cả", None)])
        self.active.currentIndexChanged.connect(self.refresh)
        tools.addWidget(self.search, 1)
        tools.addWidget(self.active)
        tools.addWidget(button("Tạo hồ sơ", self.create, True))
        tools.addWidget(button("Chỉnh sửa", self.edit))
        tools.addWidget(button("Lưu trữ / Khôi phục", self.toggle_archive))
        self.delete_profile_button = button("Xóa hồ sơ", self.delete_profile)
        tools.addWidget(self.delete_profile_button)
        layout.addLayout(tools)
        self.directory = table(["Mã", "Họ tên", "Ghi chú", "Trạng thái"], 157)
        self.directory.setColumnWidth(1, 210)
        self.directory.setColumnWidth(2, 255)
        layout.addWidget(self.directory, 1)
        self.directory.itemSelectionChanged.connect(self.select_profile)
        self.directory.cellDoubleClicked.connect(lambda *_: self.edit())
        detail, info = card("Hồ sơ và video" if self.coach else "Hồ sơ và lịch tập")
        self.description = label("Chọn hồ sơ để xem chi tiết.", "muted", True)
        info.addWidget(self.description)
        self.links = table(["Bài tập", "Video", "Dùng trong chuẩn hiện tại"] if self.coach else
                           ["Bài tập", "Video / ngày chấm", "Điểm", "Loại"], 147)
        self.links.cellDoubleClicked.connect(lambda *_: self.open_link())
        self.links.itemSelectionChanged.connect(self.update_delete_actions)
        if sport:
            from ..widgets.layout import adjustable_splitter
            self.inline = VideoPlayer(window.config.values["play_speed"])
            self.inline.surface.setMinimumHeight(95)
            self.sources = combo()
            self.sources.currentIndexChanged.connect(self.change_inline)
            media, media_layout = card()
            media_layout.addWidget(self.sources)
            media_layout.addWidget(self.inline, 1)
            info.addWidget(adjustable_splitter(Qt.Horizontal, window.db.storage, "lookup-" + table_name,
                                               (self.links, media), [480, 650]), 1)
        else:
            info.addWidget(self.links)
        row = QHBoxLayout()
        row.addWidget(button("Liên kết video mẫu" if self.coach else "Liên kết video tập", self.link_video))
        self.unlink_button = button("Bỏ liên kết / xóa phiên", self.unlink_selected)
        self.unlink_button.setEnabled(False)
        row.addWidget(self.unlink_button)
        row.addWidget(button("Xem mục đã chọn", self.open_link))
        if sport and not self.coach:
            row.addWidget(button("Xem kết quả phiên", self.open_session))
        if self.coach:
            row.addWidget(button("Mở ảnh HLV…", lambda: open_image_files(self)))
        else:
            row.addWidget(button("Theo dõi tiến bộ", self.open_progress))
        row.addStretch()
        info.addLayout(row)
        layout.addWidget(detail, 1)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(body)

    def refresh(self):
        old = selected(self.directory)
        self.persons = people(self.window.db, self.table_name, self.search.text(), self.active.currentData())
        if self.sport:
            ids = self.window.badminton_person_ids(self.table_name)
            self.persons = [p for p in self.persons if p["id"] in ids]
        fill_table(self.directory, [(p["code"], p["name"], p["notes"], "Đang hoạt động" if p["active"] else "Đã lưu trữ")
                                    for p in self.persons], [p["id"] for p in self.persons])
        for index, person in enumerate(self.persons):
            if person["id"] == old:
                self.directory.selectRow(index)
                break
        self.select_profile()

    def profile(self):
        person_id = selected(self.directory)
        return next((p for p in self.persons if p["id"] == person_id), None)

    def create(self):
        self.window.edit_person(self.table_name)

    def edit(self):
        person = self.profile()
        if person:
            self.window.edit_person(self.table_name, person)
        else:
            self.window.status("Chọn một hồ sơ.")

    def toggle_archive(self):
        person = self.profile()
        if not person:
            self.window.status("Chọn một hồ sơ.")
            return
        verb = "Lưu trữ" if person["active"] else "Khôi phục"
        if QMessageBox.question(self, verb, f"{verb} hồ sơ {person['code']} {person['name']}?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            archive_person(self.window.db, self.table_name, person["id"], not person["active"])
            self.window.refresh_data()

    def update_delete_actions(self):
        if hasattr(self, "unlink_button"):
            self.unlink_button.setEnabled(selected(self.links) is not None)
        if hasattr(self, "delete_profile_button"):
            self.delete_profile_button.setEnabled(self.profile() is not None)

    def delete_profile(self):
        person = self.profile()
        if not person:
            self.window.status("Chọn một hồ sơ.")
            return
        if self.coach:
            count = self.window.db.rows("SELECT COUNT(*) AS n FROM reference_videos WHERE coach_id=?", (person["id"],))[0]["n"]
            detail = f"{count} video mẫu đang gắn" if count else "không còn video mẫu"
        else:
            sessions = self.window.db.rows("SELECT COUNT(*) AS n FROM sessions WHERE student_id=?", (person["id"],))[0]["n"]
            videos = self.window.db.rows("SELECT COUNT(*) AS n FROM student_videos WHERE student_id=?", (person["id"],))[0]["n"]
            if sessions or videos:
                self.window.message("Chưa thể xóa hồ sơ", "Hồ sơ còn lịch sử chấm hoặc video liên kết. Hãy bỏ liên kết/xóa phiên trước, hoặc lưu trữ hồ sơ để giữ lịch sử.")
                return
            detail = "không còn phiên chấm hoặc video liên kết"
        if self.coach and count:
            self.window.message("Chưa thể xóa hồ sơ", "Hãy bỏ liên kết các video HLV trước. Tệp video sẽ được giữ trong kho.")
            return
        answer = QMessageBox.question(self, "Xóa hồ sơ", f"Xóa hồ sơ {person['code']} · {person['name']} ({detail})?",
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        try:
            with self.window.db.connect() as conn:
                conn.execute(f"DELETE FROM {self.table_name} WHERE id=?", (person["id"],))
                conn.execute("DELETE FROM app_settings WHERE key=?", (f"badminton.{self.table_name}.{person['id']}",))
        except sqlite3.IntegrityError:
            self.window.message("Chưa thể xóa hồ sơ", "Hồ sơ đang được dữ liệu khác tham chiếu. Hãy lưu trữ thay vì xóa.")
            return
        self.refresh()

    def unlink_selected(self):
        person = self.profile()
        item = selected(self.links)
        if not person or not item:
            self.window.status("Chọn một video hoặc phiên trong hồ sơ.")
            return
        kind, key = item
        if kind == "session":
            prompt = "Xóa phiên này khỏi lịch sử học viên? Các video và báo cáo trong thư mục phiên sẽ được giữ nguyên."
        else:
            prompt = "Bỏ liên kết video này khỏi hồ sơ? Tệp video trong kho sẽ được giữ nguyên."
        answer = QMessageBox.question(self, "Xác nhận", prompt, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        try:
            if kind == "session":
                delete_session(self.window.db, key)
            elif self.coach:
                with self.window.db.connect() as conn:
                    conn.execute("DELETE FROM reference_videos WHERE coach_id=? AND path=?", (person["id"], key))
            else:
                with self.window.db.connect() as conn:
                    conn.execute("DELETE FROM student_videos WHERE student_id=? AND path=?", (person["id"], key))
        except sqlite3.Error as error:
            self.window.message("Không xóa được dữ liệu", str(error))
            return
        self.select_profile()
        self.update_delete_actions()

    def select_profile(self):
        if self.sport:
            self.inline.release()
            populate(self.sources, [])
        person = self.profile()
        if not person:
            self.description.setText("Chọn hồ sơ để xem chi tiết.")
            self.links.setRowCount(0)
            self.update_delete_actions()
            return
        db = self.window.db
        name = f"{person['code']} · {person['name']}"
        if self.coach:
            videos = [v for v in reference_videos(db, coach=person["id"])
                      if not self.sport or EXERCISES[v["exercise_id"]][0] == self.sport]
            sources = {}
            for exercise in set(r["exercise_id"] for r in videos):
                try:
                    info = reference_info(db, self.window.config.values, exercise)
                except (ValueError, OSError, KeyError):
                    continue
                sources[exercise] = (info.get("sources", []), info.get("content_hashes") or {})
            flags = []
            for v in videos:
                titles, hashes = sources.get(v["exercise_id"], ([], {}))
                if hashes and hashes.get(v["source_name"]) == v["content_hash"]:
                    flags.append("Dùng trong chuẩn")
                elif v["source_name"] in titles:
                    flags.append("Trùng tên trong nguồn chuẩn · chưa xác minh")
                else:
                    flags.append("Lưu trong thư viện")
            self.description.setText(f"{name}  ·  {len(videos)} video mẫu")
            fill_table(self.links, [(exercise_name(v["exercise_id"], self.window.locale), v["source_name"], active)
                                    for v, active in zip(videos, flags)], [("video", v["path"]) for v in videos])
        else:
            sessions = list_sessions(db, sport=self.sport, student=person["id"])
            latest = next((s for s in sessions if s["score"] is not None), {})
            faults = [v for _, v, _ in fault_frequency(sessions)[:3]]
            self.description.setText(f"{name}  ·  {len(sessions)} phiên  ·  Điểm gần nhất {display(latest.get('score'))}"
                                     + ("  ·  Lỗi thường gặp  " + ", ".join(faults) if faults else ""))
            videos = db.rows("SELECT * FROM student_videos WHERE student_id=? ORDER BY id DESC", (person["id"],))
            if self.sport:
                videos = [v for v in videos if EXERCISES.get(v["exercise_id"], (None,))[0] == self.sport]
            rows = [(exercise_name(s["exercise_id"], self.window.locale), s["scored_at"], display(s["score"]), "Phiên phân tích")
                    for s in sessions]
            rows += [(exercise_name(v["exercise_id"], self.window.locale), Path(v["path"]).name, "—", "Video liên kết")
                     for v in videos]
            fill_table(self.links, rows, [("session", s["uid"]) for s in sessions] + [("video", v["path"]) for v in videos])
        self.update_delete_actions()

    def link_video(self):
        person = self.profile()
        if not person:
            self.window.status("Chọn hồ sơ để liên kết video.")
            return
        exercises = {exercise_name(key, self.window.locale): key for key, (sport, _) in EXERCISES.items()
                     if not self.sport or sport == self.sport}
        desc, ok = QInputDialog.getItem(self, "Bài tập", "Phân loại video", list(exercises), editable=False)
        if not ok:
            return
        video, _ = QFileDialog.getOpenFileName(self, "Liên kết video", "", VIDEO_FILTER)
        if not video:
            return
        db = self.window.db
        exercise = exercises[desc]
        try:
            if self.coach:
                racket_hand = None
                if EXERCISES.get(exercise, (None,))[0] == "badminton":
                    hand, ok = QInputDialog.getItem(self, "Tay cầm vợt", "Chọn tay HLV thực hiện video",
                                                    ["Tay trái", "Tay phải"], editable=False)
                    if not ok:
                        return
                    racket_hand = "left" if hand == "Tay trái" else "right"
                add_reference_video(db, person["id"], exercise, video, racket_hand=racket_hand)
            else:
                probe_video(video)
                path = Path(video).resolve()
                stored = path.relative_to(db.storage).as_posix() if db.storage in path.parents else str(path)
                with db.connect() as conn:
                    conn.execute("INSERT OR IGNORE INTO student_videos(student_id,exercise_id,path) VALUES (?,?,?)",
                                 (person["id"], exercise, stored))
        except (OSError, ValueError) as exc:
            self.window.message("Không liên kết được video", str(exc))
        self.select_profile()

    def open_link(self):
        item = selected(self.links)
        if not item:
            self.window.status("Chọn video hoặc phiên trong bảng.")
            return
        kind, key = item
        if self.sport:
            sources = []
            if kind == "session":
                from ...database.repositories import get_session
                result, directory, _ = get_session(self.window.db, key)
                for asset, title in (("input", "Video gốc"), ("overlay", "Video overlay")):
                    path = artifact_path(directory, result["artifacts"].get(asset))
                    if path:
                        sources.append((title, path))
            else:
                sources = [("Video gốc", self.window.db.storage / key)]
            populate(self.sources, sources, current=sources[0][1] if sources else None)
            self.change_inline(keep=False)
            return
        if kind == "session":
            self.window.open_saved(key)
        else:
            play_video(self.window.db.storage / key, self, self.window.config.values["play_speed"])

    def change_inline(self, *_args, keep=True):
        path = self.sources.currentData()
        if path:
            self.inline.load(path, keep_frame=keep)
        else:
            self.inline.release()

    def open_session(self):
        item = selected(self.links)
        if item and item[0] == "session":
            self.window.open_saved(item[1])

    def open_progress(self):
        person = self.profile()
        if person:
            if self.sport:
                self.window.show_badminton_progress(person)
                return
            self.window.navigate(5)
            page = self.window.pages[5]
            page.student.setCurrentIndex(page.student.findData(person["id"]))

    def hideEvent(self, event):
        if self.sport:
            self.inline.pause()
        super().hideEvent(event)


def play_video(path, parent, speed):
    popup = QDialog(parent)
    popup.setWindowTitle(Path(path).name)
    popup.resize(740, 500)
    layout = QVBoxLayout(popup)
    player = VideoPlayer(speed)
    layout.addWidget(player)
    player.load(path)
    try:
        popup.exec_()
    finally:
        player.release()

