from pathlib import Path

from PyQt5.QtCore import QDateTime, Qt, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QDateTimeEdit, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit,
                             QMessageBox, QProgressBar, QVBoxLayout, QWidget)

from ...core.config_manager import read_json
from ...core.result_schema import local_timestamp
from ...core.sport_registry import EXERCISES, SPORTS, exercise_name, sport_name
from ...database.repositories import people
from ...services.video_service import VIDEO_EXTENSIONS, probe_video
from ...workers.qt_process import ProcessJob
from ..dialogs.camera import CameraDialog
from ..widgets.common import button, card, combo, label, page, populate
from ..widgets.layout import adjustable_splitter
from ..widgets.phase_review import PhaseReview
from ..widgets.video import VideoPlayer


VIDEO_FILTER = "Video (*.mp4 *.mov *.avi *.mkv *.m4v *.webm)"


class AnalysisPage(QWidget):
    result_ready = pyqtSignal(str)

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.source = None
        self.meta = None
        self.uid = None
        self.review = None
        self.built = False
        self.setAcceptDrops(True)
        self.job = ProcessJob(self)
        self.job.progress.connect(self.handle_progress)
        self.job.result.connect(self.handle_result)
        self.job.failed.connect(self.handle_error)
        self.job.idle.connect(self.update_actions)

        locale = window.locale
        self.steps = [label(text, "step") for text in (
            window.tr_text("1  Nhập video"), window.tr_text("2  Trích pose"),
            window.tr_text("3  Duyệt pha"), window.tr_text("4  Chấm điểm"), window.tr_text("5  Kết quả"))]
        tabs = QHBoxLayout()
        for widget in self.steps:
            tabs.addWidget(widget, 1)

        self.sport = combo([(sport_name(k, locale), k) for k in SPORTS])
        self.exercise = combo()
        self.student = combo()
        self.sport.currentIndexChanged.connect(self.change_sport)
        self.exercise.currentIndexChanged.connect(self.refresh_exercise)
        self.student.currentIndexChanged.connect(self.invalidate)
        self.when = QDateTimeEdit(QDateTime.fromString(local_timestamp(), "yyyy-MM-dd HH:mm:ss"))
        self.when.setDisplayFormat("dd/MM/yyyy HH:mm:ss")
        self.when.setCalendarPopup(True)
        self.when.dateTimeChanged.connect(self.invalidate)
        self.notes = QLineEdit()
        self.notes.textEdited.connect(self.invalidate)
        self.hand = combo([("Tự động", "auto"), ("Theo chú thích video", "sidecar"), ("Trái", "left"), ("Phải", "right")])
        self.hand.currentIndexChanged.connect(self.invalidate)
        self.hand.setCurrentIndex(1)
        self.roi = QLineEdit()
        self.roi.setPlaceholderText("x0, y0, x1, y1")
        self.roi.textEdited.connect(self.invalidate)
        self.use_sidecar = QCheckBox("Đọc ROI và mốc phát từ tệp JSON đi kèm nếu có")
        self.use_sidecar.setChecked(True)
        self.use_sidecar.toggled.connect(self.invalidate)
        self.guide = label("", "muted", True)
        self.environment = label("", "warning", True)
        self.file_info = label("Kéo video vào đây hoặc bấm Chọn video.", "muted", True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        self.message = label("", "muted", True)
        self.choose = button(window.tr_text("Chọn video"), self.pick)
        self.capture = button(window.tr_text("Quay video"), self.camera)
        self.start = button(window.tr_text("Bắt đầu phân tích"), self.analyze, True)
        self.reopen = button("Mở kết quả", self.reopen_result)
        self.cancel = button(window.tr_text("Hủy"), self.job.cancel)
        self.player = VideoPlayer(window.config.values["play_speed"])
        self.player.error.connect(self.handle_error)

        settings_card, settings = card(window.tr_text("Thiết lập buổi tập"))
        form = QFormLayout()
        form.addRow(window.tr_text("Môn thể thao"), self.sport)
        form.addRow(window.tr_text("Bài tập"), self.exercise)
        row = QHBoxLayout()
        row.addWidget(self.student, 1)
        row.addWidget(button("+", self.new_student))
        form.addRow(window.tr_text("Học viên"), row)
        form.addRow(window.tr_text("Ngày quay"), self.when)
        form.addRow(window.tr_text("Ghi chú"), self.notes)
        self.hand_label = label(window.tr_text("Tay cầm vợt"))
        self.roi_label = label(window.tr_text("Vùng người tập"))
        form.addRow(self.hand_label, self.hand)
        form.addRow(self.roi_label, self.roi)
        settings.addLayout(form)
        settings.addWidget(self.use_sidecar)
        settings.addWidget(self.guide)
        settings.addWidget(self.environment)
        settings.addStretch()

        video_card, video = card(window.tr_text("Video đầu vào"))
        video.addWidget(self.player, 1)
        video.addWidget(self.file_info)
        buttons = QHBoxLayout()
        buttons.addWidget(self.choose)
        buttons.addWidget(self.capture)
        buttons.addStretch()
        self.expand = button("Mở rộng", self.toggle_expanded)
        buttons.addWidget(self.expand)
        video.addLayout(buttons)
        top = adjustable_splitter(Qt.Horizontal, window.db.storage, "analysis-columns",
                                  (settings_card, video_card), [360, 720])

        self.review_panel = QWidget()
        self.review_panel.hide()
        self.review_area = QVBoxLayout(self.review_panel)
        self.review_area.setContentsMargins(0, 0, 0, 0)
        panes = adjustable_splitter(Qt.Vertical, window.db.storage, "analysis-timeline",
                                    (top, self.review_panel), [470, 220])
        self.review_panel.hide()
        actions = QHBoxLayout()
        actions.addWidget(self.message, 1)
        actions.addWidget(self.cancel)
        actions.addWidget(self.reopen)
        actions.addWidget(self.start)
        _, body = page()
        body.addLayout(tabs)
        body.addWidget(panes, 1)
        body.addWidget(self.progress)
        body.addLayout(actions)
        body.addStretch()
        content = body.parentWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(content)
        self.settings_card = settings_card
        self.built = True
        self.change_sport()
        self.refresh_students()
        self.set_stage(0)

    def toggle_expanded(self):
        expanded = not self.settings_card.isHidden()
        self.settings_card.setVisible(not expanded)
        self.expand.setText("Bố cục thường" if expanded else "Mở rộng")

    def refresh_students(self, selected=None):
        options = [("Chọn học viên", None)] + [(f"{x['code']}  {x['name']}", x["id"])
                  for x in people(self.window.db, "students", active=True)]
        populate(self.student, options, selected)
        self.update_actions()

    def new_student(self):
        person = self.window.edit_person("students")
        if person:
            self.refresh_students(person)

    def change_sport(self):
        if not self.built:
            return
        sport = self.sport.currentData()
        populate(self.exercise, [(exercise_name(key, self.window.locale), key) for key in SPORTS[sport]["exercises"]])
        self.refresh_exercise()

    def refresh_exercise(self):
        if not self.built:
            return
        badminton = self.sport.currentData() == "badminton"
        for w in (self.hand, self.hand_label, self.roi, self.roi_label, self.use_sidecar):
            w.setVisible(badminton)
        self.guide.setText(EXERCISES[self.exercise.currentData()][1]["guide"])
        self.invalidate()
        self.refresh_environment()

    def refresh_environment(self):
        if not self.built:
            return
        health = self.window.health.get(self.exercise.currentData())
        if not health:
            self.environment.setText("Đang kiểm tra tài nguyên engine…")
        elif health["ready"]:
            self.environment.setText(f"{health['model']}  ·  {health['device']}")
        else:
            self.environment.setText(" · ".join(health["warnings"]))
        self.update_actions()

    def invalidate(self):
        if not self.built or self.job.busy:
            return
        if self.review is not None:
            self.review.setParent(None)
            self.review.deleteLater()
            self.review = None
            self.review_panel.hide()
        self.uid = None
        self.set_stage(0)
        self.update_actions()

    def set_stage(self, stage):
        for i, step in enumerate(self.steps):
            step.setProperty("active", i == stage)
            step.style().unpolish(step)
            step.style().polish(step)

    def update_actions(self):
        if not self.built:
            return
        busy = self.job.busy
        status = self.window.health.get(self.exercise.currentData(), {})
        self.start.setEnabled(not busy and self.review is None and self.source is not None
                              and self.student.currentData() is not None and status.get("ready", True))
        self.choose.setEnabled(not busy)
        self.capture.setEnabled(not busy)
        self.settings_card.setEnabled(not busy)
        self.cancel.setVisible(busy)
        self.reopen.setVisible(not busy and self.uid is not None and
                               (self.window.db.storage / "sessions" / self.uid / "report.json").is_file())
        self.progress.setVisible(busy)
        if self.review is not None:
            self.review.setEnabled(not busy and self.reopen.isHidden())
        if not busy and self.source and self.student.currentData() is None:
            self.message.setText("Chọn hoặc tạo học viên để phân tích.")

    def pick(self):
        path, _ = QFileDialog.getOpenFileName(self, "Chọn video", "", VIDEO_FILTER)
        if path:
            self.load_video(path)

    def camera(self):
        dialog = CameraDialog(self.window.db.storage, self)
        if dialog.exec_():
            self.load_video(str(dialog.path))

    def dragEnterEvent(self, event):
        if not self.job.busy and any(url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in VIDEO_EXTENSIONS
                                     for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        if not self.job.busy:
            for url in event.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in VIDEO_EXTENSIONS:
                    self.load_video(url.toLocalFile())
                    event.acceptProposedAction()
                    return

    def load_video(self, path):
        try:
            meta = probe_video(path)
        except (ValueError, OSError) as exc:
            self.handle_error(str(exc))
            return False
        self.source, self.meta = path, meta
        self.invalidate()
        self.player.load(path)
        self.file_info.setText(f"{meta['original_name']}  ·  {meta['width']}×{meta['height']}  ·  "
                               f"{meta['fps']:.2f} FPS  ·  {meta['frames']} frame  ·  {meta['duration_s']:.2f} s\n{path}")
        self.message.setText("")
        self.update_actions()
        return True

    def analyze(self):
        try:
            payload = {"exercise": self.exercise.currentData(), "student_id": self.student.currentData(),
                       "source": self.source, "recorded_at": self.when.dateTime().toString("yyyy-MM-dd HH:mm:ss"),
                       "notes": self.notes.text(), "use_sidecar": self.use_sidecar.isChecked()}
            if self.sport.currentData() == "badminton":
                roi = [float(v.strip()) for v in self.roi.text().split(",")] if self.roi.text().strip() else None
                payload.update(hand=self.hand.currentData(), roi=roi)
            self.player.pause()
            self.job.start("prepare", payload, self.window.config.values)
            self.set_stage(1)
            self.message.setText("Chuẩn bị phân tích…")
            self.update_actions()
        except (ValueError, OSError, RuntimeError) as exc:
            self.handle_error(str(exc))

    def score(self, review):
        self.player.pause()
        try:
            self.job.start("score", {"uid": self.uid, "review": review}, self.window.config.values)
        except (ValueError, OSError, RuntimeError) as exc:
            self.handle_error(str(exc))
            return
        self.set_stage(3)
        self.update_actions()

    def handle_progress(self, text):
        self.message.setText(text)
        if text.startswith(("Chấm", "Lưu")):
            self.set_stage(3)

    def handle_result(self, value):
        self.uid = value["uid"]
        if value["stage"] == "review":
            self.set_stage(2)
            self.meta = value["video_metadata"]
            saved = self.window.db.storage / "sessions" / self.uid / value["input"]
            self.player.load(saved)
            self.review = PhaseReview(value["proposal"], self.meta["frames"])
            self.review.seek.connect(self.player.seek)
            self.player.frame_changed.connect(self.review.timeline.show_frame)
            self.review.accepted.connect(self.score)
            self.review_area.addWidget(self.review)
            self.review_panel.show()
            self.message.setText("Kiểm tra đề xuất và xác nhận trước khi chấm.")
        else:
            self.set_stage(4)
            self.message.setText("Đã tạo kết quả. Mở lại kết quả để lưu lịch sử hoặc xuất báo cáo.")
            self.result_ready.emit(self.uid)

    def handle_error(self, text):
        self.message.setText(text)
        self.set_stage(2 if self.review else 0)
        self.update_actions()

    def reopen_result(self):
        if self.uid:
            self.result_ready.emit(self.uid)

