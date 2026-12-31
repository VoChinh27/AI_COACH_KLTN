import json
from pathlib import Path
import sqlite3

import cv2
from PyQt5.QtCore import QDateTime, QSignalBlocker, Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QCheckBox, QDateTimeEdit, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                             QInputDialog, QLineEdit, QMessageBox, QPlainTextEdit, QShortcut,
                             QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from ...core.config_manager import read_json, read_yaml
from ...database.repositories import list_sessions, save_person
from ...engines.sprint_engine import SprintEngine
from ...services.progress_service import compatible_groups, fault_frequency
from ...services.sprint_report import sprint_html
from ...services.video_service import probe_video
from ...workers.qt_process import ProcessJob
from ..widgets.common import button, caption, combo, label, translate
from ..widgets.layout import adjustable_splitter
from ..widgets.phase_review import PhaseReview
from ..widgets.video import VideoPlayer
from ..widgets.workspace import VIDEO_FILTER, workspace_panel
from .guide import RunningGuide


TABS = ("Hướng dẫn", "① Video & Cấu hình", "② Trích xuất pha", "③ Kết quả", "④ Báo cáo & Lưu")
SKELETON = ((0, 1), (0, 2), (1, 3), (2, 4), (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
            (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16))
PHASE_COLORS = ((180, 180, 180), (0, 220, 255), (0, 140, 255), (80, 220, 80))


class SprintWorkspace(QTabWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("sprintTabs")
        self.window = window
        self.job, self.yaml_job = ProcessJob(self), ProcessJob(self)
        self.job.progress.connect(self.set_progress)
        self.job.result.connect(self.completed)
        self.job.failed.connect(self.failed)
        self.job.idle.connect(self.actions)
        self.yaml_job.result.connect(self.yaml_validated)
        self.yaml_job.failed.connect(self.yaml_failed)
        self.yaml_job.idle.connect(self.validate_pending)
        self.uid = self.source = self.review = self.result = None
        self.yaml_path = self.validation = None
        self.yaml_text = ""
        self.yaml_revision, self.checking_yaml = 0, -1
        self.exported = False
        self.guide = RunningGuide(window)
        self.guide.proceed.connect(lambda: self.unlock(1))
        self.upload = self.upload_tab()
        self.phase = self.phase_tab()
        self.result_host, self.result_layout = workspace_panel()
        self.result_layout.setContentsMargins(0, 0, 0, 0)
        self.result_layout.addWidget(label("Chấm điểm sau khi xác nhận mốc pha và chân trước.", "muted"))
        self.report = self.report_tab()
        for widget, title in zip((self.guide, self.upload, self.phase, self.result_host, self.report), TABS):
            self.addTab(widget, caption(title))
        for i in range(1, 5):
            self.setTabEnabled(i, False)
        self.currentChanged.connect(self.tab_changed)
        engine = SprintEngine(window.config.values, window.db.storage)
        root_config = engine.system_config()
        self.set_yaml(engine.sport_config(read_yaml(root_config) if root_config.is_file() else {}))

    def language_changed(self):
        for i, title in enumerate(TABS):
            self.setTabText(i, caption(title))
        self.guide.language_changed()
        if self.review:
            self.review.refresh()
        if self.result:
            self.result.refresh_language()
            self.refresh_report()

    def upload_tab(self):
        body, outer = workspace_panel()
        outer.setContentsMargins(9, 8, 9, 9)
        video = QGroupBox(translate("Video đầu vào"))
        v = QVBoxLayout(video)
        row = QHBoxLayout()
        pick = button("Chọn video…  (Ctrl+O)", self.choose_video)
        pick.setShortcut("Ctrl+O")
        for widget in (pick, button("Chọn lại", self.choose_video), button("Xóa", self.clear_video)):
            row.addWidget(widget, 1)
        v.addLayout(row)
        self.video_info = label("Chưa chọn video", wrap=True)
        v.addWidget(self.video_info)
        self.preview = VideoPlayer(compact=True)
        self.preview.surface.setMinimumHeight(120)
        v.addWidget(self.preview, 1)
        student = QGroupBox(translate("Học viên"))
        form = QFormLayout(student)
        self.code, self.name, self.notes = QLineEdit(), QLineEdit(), QLineEdit()
        self.code.setPlaceholderText("HV001")
        self.code.editingFinished.connect(self.autofill)
        self.when = QDateTimeEdit(QDateTime.currentDateTime())
        self.when.setCalendarPopup(True)
        self.when.setDisplayFormat("dd/MM/yyyy HH:mm")
        for title, widget in (("Mã học viên *", self.code), ("Họ tên *", self.name), ("Thời gian quay", self.when), ("Ghi chú", self.notes)):
            form.addRow(label(title), widget)
        left, a = workspace_panel()
        a.setContentsMargins(0, 0, 0, 0)
        a.addWidget(video, 1)
        a.addWidget(student)
        right, b = workspace_panel()
        b.setContentsMargins(0, 0, 0, 0)
        group = QGroupBox(translate("Cấu hình môn"))
        group_layout = QVBoxLayout(group)
        paths = QHBoxLayout()
        self.yaml_picker = combo()
        self.yaml_picker.currentIndexChanged.connect(lambda: self.set_yaml(Path(self.yaml_picker.currentData()))
                                                     if self.yaml_picker.currentData() else None)
        paths.addWidget(self.yaml_picker, 1)
        paths.addWidget(button("Chọn file YAML…", self.pick_yaml))
        group_layout.addLayout(paths)
        self.yaml_toggle = button("Hiện nội dung cấu hình")
        self.yaml_toggle.setCheckable(True)
        self.yaml_toggle.toggled.connect(self.toggle_yaml_preview)
        group_layout.addWidget(self.yaml_toggle)
        self.yaml_view = QPlainTextEdit()
        self.yaml_view.setReadOnly(True)
        self.yaml_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.yaml_state = label("", "warning", True)
        group_layout.addWidget(self.yaml_view, 1)
        group_layout.addWidget(self.yaml_state)
        b.addWidget(group, 1)
        self.next_phase = button("Tiếp tục → Trích xuất pha", self.open_phase)
        b.addWidget(self.next_phase)
        panes = adjustable_splitter(Qt.Horizontal, self.window.db.storage, "sprint-upload-reference", (left, right), [630, 420])
        outer.addWidget(panes, 1)
        self.code.textChanged.connect(self.actions)
        self.name.textChanged.connect(self.actions)
        self.next_phase.setEnabled(False)
        return body

    def phase_tab(self):
        body, layout = workspace_panel()
        layout.setContentsMargins(9, 8, 9, 9)
        self.phase_video = VideoPlayer(compact=True)
        self.phase_video.frame_overlay = self.draw_pose
        self.pose = {}
        self.phase_video.surface.setMinimumHeight(100)
        buttons = QHBoxLayout()
        self.extract = button("Trích xuất pha", self.prepare)
        self.cancel = button("Hủy tác vụ", self.job.cancel)
        buttons.addWidget(self.extract)
        buttons.addWidget(self.cancel)
        self.phase_status = label("", "muted", True)
        buttons.addWidget(self.phase_status, 1)
        buttons.addWidget(button("← Quay lại", lambda: self.setCurrentIndex(1)))
        self.phase_footer = buttons
        self.review_panel, self.review_layout = workspace_panel()
        self.review_layout.setContentsMargins(0, 0, 0, 0)
        left, playback = workspace_panel()
        playback.setContentsMargins(0, 0, 0, 0)
        self.phase_left = playback
        timeline, self.timeline_layout = workspace_panel()
        self.timeline_layout.setContentsMargins(0, 0, 0, 0)
        timeline.setMinimumHeight(50)
        playback.addWidget(adjustable_splitter(Qt.Vertical, self.window.db.storage, "sprint-phase-reference-timeline",
                                                (self.phase_video, timeline), [415, 54]), 1)
        layout.addWidget(adjustable_splitter(Qt.Horizontal, self.window.db.storage, "sprint-phase-reference",
                                                (left, self.review_panel), [695, 355]), 1)
        layout.addLayout(buttons)
        for sequence, method in (("Ctrl+Z", "undo"), ("Ctrl+Y", "redo")):
            shortcut = QShortcut(QKeySequence(sequence), body)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda action=method: getattr(self.review, action)()
                                       if self.review and not self.job.busy else None)
        self.cancel.hide()
        self.phase_video.frame_changed.connect(self.phase_frame)
        return body

    def report_tab(self):
        body, layout = workspace_panel()
        layout.setContentsMargins(9, 8, 9, 9)
        self.report_view = QTextBrowser()
        self.report_view.setOpenLinks(False)
        layout.addWidget(self.report_view, 1)
        self.pdf = QCheckBox("PDF")
        self.txt = QCheckBox("TXT")
        self.phase_images = QCheckBox(translate("Kèm ảnh pha"))
        row = QHBoxLayout()
        row.addWidget(label("Tùy chọn xuất"))
        for option in (self.pdf, self.txt, self.phase_images):
            option.setChecked(True)
            row.addWidget(option)
        self.pdf.toggled.connect(self.phase_images.setEnabled)
        row.addStretch()
        row.addWidget(button("Xuất báo cáo", self.export_selection))
        layout.addLayout(row)
        footer = QHBoxLayout()
        self.saved_status = label("")
        footer.addWidget(self.saved_status, 1)
        footer.addWidget(button("Chấm tiếp", self.choose_next_student))
        footer.addWidget(button("Về trang chủ", self.window.go_home))
        layout.addLayout(footer)
        return body

    def tab_changed(self, index):
        if index != 1:
            self.preview.pause()
        if index != 2:
            self.phase_video.pause()
        if index == 4 and self.result:
            self.refresh_report()

    def unlock(self, index):
        self.setTabEnabled(index, True)
        self.setCurrentIndex(index)

    def actions(self, *_):
        if not hasattr(self, "extract"):
            return
        free = not self.job.busy
        self.next_phase.setEnabled(free and bool(self.source and self.validation and not self.validation["errors"]
                                                 and self.code.text().strip() and self.name.text().strip()))
        self.extract.setEnabled(free and bool(self.source))
        self.extract.setText(translate("Trích xuất lại" if self.uid else "Trích xuất pha"))
        self.cancel.setEnabled(not free)
        self.cancel.setVisible(not free)
        if self.review:
            self.review.setEnabled(free)
            self.review.timeline.setEnabled(free)
            self.review.editor.setEnabled(free and not self.review.proposal.get("pending"))
            if free:
                self.review.refresh()
            else:
                self.review.approve.setEnabled(False)
        if not free:
            self.tabBar().setEnabled(False)
        else:
            self.tabBar().setEnabled(True)

    def invalidate(self):
        self.uid = None
        self.pose = {}
        self.phase_video.release()
        if self.review:
            self.remove_review()
            self.review = None
        for i in range(2, 5):
            self.setTabEnabled(i, False)
        self.actions()

    def choose_video(self):
        filename, _ = QFileDialog.getOpenFileName(self, translate("Chọn video"), str(self.source or ""), VIDEO_FILTER)
        if filename:
            self.load_video(filename)

    def load_video(self, path):
        try:
            self.meta = probe_video(path)
            source = Path(path)
            self.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(source.stat().st_mtime)))
        except (OSError, ValueError) as error:
            self.window.message("Không đọc được video", str(error))
            return
        self.source = source
        self.invalidate()
        m = self.meta
        info = f"{source.name}  ·  {m['width']} × {m['height']}  ·  {m['fps']:.2f} FPS  ·  {m['frames']} frame  ·  {m['duration_s']:.2f} s"
        self.video_info.setText(info)
        self.preview.load(source)
        self.quality_warning()
        self.actions()

    def clear_video(self):
        self.source = None
        self.preview.release()
        self.preview.surface.empty(translate("Chưa chọn video"))
        self.video_info.setText(translate("Chưa chọn video"))
        self.invalidate()

    def pick_yaml(self):
        path, _ = QFileDialog.getOpenFileName(self, translate("Chọn file YAML…"), str(self.yaml_path or ""), "YAML (*.yaml *.yml)")
        if path:
            self.set_yaml(Path(path))

    def set_yaml(self, path):
        self.yaml_path, self.validation = path, None
        self.yaml_revision += 1
        self.invalidate()
        with QSignalBlocker(self.yaml_picker):
            current = self.yaml_picker.findData(str(path))
            if current < 0:
                self.yaml_picker.addItem(path.name, str(path))
                current = self.yaml_picker.count() - 1
            self.yaml_picker.setCurrentIndex(current)
            self.yaml_picker.setToolTip(str(path))
        try:
            self.yaml_text = path.read_text(encoding="utf-8-sig")
        except (OSError, ValueError) as error:
            self.yaml_text = ""
            self.yaml_view.clear()
            self.yaml_state.setText(str(error))
            return
        if self.yaml_toggle.isChecked():
            self.yaml_view.setPlainText(self.yaml_text)
        self.yaml_state.setText(translate("Đang kiểm tra YAML…"))
        self.validate_pending()

    def toggle_yaml_preview(self, show):
        self.yaml_toggle.setText(translate("Ẩn nội dung cấu hình" if show else "Hiện nội dung cấu hình"))
        self.yaml_view.setPlainText(self.yaml_text if show else "")

    def validate_pending(self):
        if not self.yaml_job.busy and self.yaml_revision != self.checking_yaml and self.yaml_path.is_file():
            self.checking_yaml = self.yaml_revision
            try:
                self.yaml_job.start("sprint_yaml", {"path": str(self.yaml_path)}, self.window.config.values)
            except (OSError, RuntimeError) as error:
                self.yaml_failed(str(error))

    def yaml_validated(self, result):
        if self.checking_yaml != self.yaml_revision:
            return
        self.validation = result
        text = " · ".join(result["errors"] + result["warnings"])
        self.yaml_state.setText(text or translate("✓ Hợp lệ"))
        self.quality_warning()
        self.actions()

    def yaml_failed(self, error):
        if self.checking_yaml == self.yaml_revision:
            self.yaml_state.setText(error)
            self.actions()

    def quality_warning(self):
        current = self.video_info.text().split("\n", 1)[0]
        if self.source and self.validation and self.meta["fps"] < self.validation["min_fps"]:
            current += "\n" + translate("FPS thấp. Chỉ số thời gian có thể kém tin cậy.")
        self.video_info.setText(current)

    def autofill(self):
        code = self.code.text().strip().upper()
        rows = self.window.db.rows("SELECT name FROM students WHERE code=?", (code,))
        if rows and not self.name.text().strip():
            self.name.setText(rows[0]["name"])

    def open_phase(self):
        self.preview.pause()
        if self.phase_video.path != self.source:
            self.phase_video.load(self.source)
        if self.review is None:
            self.install_review({"pending": True, "boundaries": [0] * 5, "valid_frames": []},
                                self.meta["frames"])
        self.phase_status.clear()
        self.unlock(2)
        self.actions()

    def student(self):
        code, name = self.code.text().strip().upper(), self.name.text().strip()
        rows = self.window.db.rows("SELECT id,name FROM students WHERE code=?", (code,))
        if rows:
            if rows[0]["name"] != name:
                if QMessageBox.question(self, translate("Học viên"), rows[0]["name"] + "\n" + translate("Dùng tên đã lưu cho mã này?")) != QMessageBox.Yes:
                    return None
                self.name.setText(rows[0]["name"])
            return rows[0]["id"]
        return save_person(self.window.db, "students", code, name)

    def prepare(self):
        try:
            student = self.student()
            if student is None:
                return
            payload = {"exercise": "sprint_start", "source": str(self.source), "student_id": student,
                       "recorded_at": self.when.dateTime().toString("yyyy-MM-dd HH:mm:ss"),
                       "notes": self.notes.text(), "sport_yaml": str(self.yaml_path), "manual_fallback": True}
            self.job.start("prepare", payload, self.window.config.values)
            self.actions()
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
            self.failed(str(error))

    def score(self, review):
        if self.job.busy or not self.uid:
            return
        try:
            self.job.start("score", {"uid": self.uid, "review": review, "rescore": True}, self.window.config.values)
            self.actions()
        except (OSError, RuntimeError) as error:
            self.failed(str(error))

    def completed(self, value):
        self.uid = value["uid"]
        if value["stage"] == "review":
            directory = self.window.db.storage / "sessions" / self.uid
            sport = read_yaml(directory / "sprint_start.yaml")
            descriptions = {value["engine_phase"]: value.get("mo_ta", "") for value in sport.get("technique_phases", {}).values()
                            if isinstance(value, dict) and "engine_phase" in value}
            self.install_review(value["proposal"], value["video_metadata"]["frames"], descriptions)
            self.pose = {item["frame_idx"]: item for item in read_json(directory / "pose.json")}
            self.phase_video.load(directory / value["input"], keep_frame=True)
            self.phase_status.clear()
            for index in (3, 4):
                self.setTabEnabled(index, False)
        else:
            self.window.open_unsaved(self.uid)
        self.actions()

    def install_review(self, proposal, frame_count, descriptions=None):
        if self.review:
            self.remove_review()
        self.review = PhaseReview(proposal, frame_count, self.phase_video, descriptions)
        self.review.seek.connect(self.phase_video.seek)
        self.review.accepted.connect(self.score)
        self.review_layout.addWidget(self.review, 1)
        self.timeline_layout.addWidget(self.review.timeline)
        self.phase_left.addWidget(self.review.editor)
        self.phase_footer.addWidget(self.review.approve)

    def remove_review(self):
        for item in (self.review.timeline, self.review.editor, self.review.approve, self.review):
            item.hide()
            item.deleteLater()

    def set_result(self, view):
        if self.result:
            self.result.player.release()
            self.result.deleteLater()
        self.result = view
        self.result_layout.addWidget(view, 1)
        if self.result_layout.count() > 1:
            first = self.result_layout.itemAt(0).widget()
            if first is not view:
                self.result_layout.removeWidget(first)
                first.hide()
                first.deleteLater()
        self.exported = False
        self.unlock(3)
        self.setTabEnabled(4, True)

    def phase_frame(self, frame):
        if self.review:
            self.review.timeline.show_frame(frame)

    def draw_pose(self, frame, index):
        pose = self.pose.get(index)
        if pose and self.review:
            from ...core.sport_registry import SPRINT_PHASES
            for i, phase in enumerate(SPRINT_PHASES):
                a, b = self.review.boundaries[i:i + 2]
                if phase not in self.review.absent and a <= index < b:
                    cv2.rectangle(frame, (0, 0), (frame.shape[1] - 1, frame.shape[0] - 1),
                                  PHASE_COLORS[i], 5)
                    break
            points = {i: tuple(map(round, xy)) for i, (xy, confidence) in enumerate(zip(pose["xy"], pose["conf"]))
                      if confidence > .25}
            for a, b in SKELETON:
                if a in points and b in points:
                    cv2.line(frame, points[a], points[b], (235, 235, 235), 2, cv2.LINE_AA)
            for point in points.values():
                cv2.circle(frame, point, 3, (245, 245, 245), -1, cv2.LINE_AA)
        return frame

    def set_progress(self, text):
        self.phase_status.setText(text)
        self.window.status(text)

    def failed(self, error):
        self.set_progress(error)
        self.actions()

    def history_context(self):
        rows = list_sessions(self.window.db, sport="athletics", student=self.result.data["student_id"])
        current = self.result.data
        series = next((values for key, values in compatible_groups(rows).items()
                       if key[2:] == (current["model_version"], current["config_version"], current["reference_version"])), [])
        progress = []
        for row in series:
            data = json.loads(row["normalized_json"])
            when = row["recorded_at"] or row["scored_at"]
            phase_scores = {p["phase"]: p["score"] for p in data["phases"] if p.get("weight")}
            progress.append({"when": when, "video": data["video_metadata"].get("original_name"), "score": row["score"],
                             "phases": phase_scores, "delta": None})
        for previous, attempt in zip(progress, progress[1:]):
            phases = ("vao_cho", "static", "sprint_start")
            if previous["when"] != attempt["when"] and all(
                    row["phases"].get(phase) is not None for row in (previous, attempt) for phase in phases):
                attempt["delta"] = round(attempt["score"], 2) - round(previous["score"], 2)
        return {
            "faults": [(name, count) for _, name, count in fault_frequency(rows) if count > 1],
            "progress": progress,
        }

    def refresh_report(self):
        if self.result:
            view = self.result
            self.report_view.setHtml(sprint_html(view.data, view.student, self.history_context(),
                                                 dark=self.window.current_theme == "dark", locale=self.window.locale))
            rows = self.window.db.rows("SELECT rowid AS number FROM sessions WHERE uid=?", (view.data["session_uid"],))
            self.saved_status.setText(f"{translate('Đã lưu bản ghi')} #{rows[0]['number']} ✓"
                                      if rows else translate("⚠ Chưa lưu CSDL"))

    def export(self, kind):
        if self.result:
            view = self.result
            self.window.choose_export(view.data, view.directory, view.student, kind,
                                      {"phase_images": self.phase_images.isChecked(), "locale": self.window.locale,
                                       **self.history_context()})

    def export_selection(self):
        if not self.result or self.window.export_job.busy:
            return
        formats = [kind for kind, widget in (("PDF", self.pdf), ("TXT", self.txt)) if widget.isChecked()]
        if not formats:
            self.window.message("Xuất báo cáo", translate("Hãy chọn ít nhất PDF hoặc TXT."))
            return
        view = self.result
        folder = QFileDialog.getExistingDirectory(self, translate("Chọn thư mục lưu báo cáo"), str(view.directory))
        if not folder:
            return
        target = Path(folder)
        names = [f"report.{kind.lower()}" for kind in formats]
        existing = [name for name in names if (target / name).exists()]
        if existing and QMessageBox.question(self, translate("Xuất báo cáo"),
                f"{translate('Ghi đè tệp đã có?')}\n" + ", ".join(existing),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        student = {key: view.student[key] for key in ("code", "name")}
        options = {"phase_images": self.phase_images.isChecked(), "locale": self.window.locale, **self.history_context()}
        self.window.export_uid = view.data["session_uid"]
        try:
            self.window.export_job.start("sprint_reports", {"formats": formats, "target": str(target),
                                         "result": view.data, "directory": str(view.directory),
                                         "student": student, "options": options}, self.window.config.values)
            self.window.status(translate("Đang xuất báo cáo…"))
        except (OSError, RuntimeError, ValueError) as error:
            self.window.message("Xuất báo cáo thất bại", str(error))

    def choose_next_student(self):
        modes = [translate("Cùng học viên (video mới)"), translate("Học viên mới")]
        mode, ok = QInputDialog.getItem(self, translate("Chấm tiếp"), translate("Chấm tiếp cho"), modes, editable=False)
        if ok:
            self.again(mode == modes[0])

    def confirm_leave(self):
        if self.result and not self.exported:
            return QMessageBox.question(self, translate("Báo cáo & Lưu"),
                                        translate("Phiên đã có kết quả và chưa xuất báo cáo. Tiếp tục?"),
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
        return True

    def again(self, same):
        if self.confirm_leave():
            self.window.restart_sprint(self.code.text() if same else "", self.name.text() if same else "")

    def close_players(self):
        self.preview.release()
        self.phase_video.release()
        if self.result:
            self.result.player.release()

