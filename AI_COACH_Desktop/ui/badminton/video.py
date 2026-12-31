from pathlib import Path
import sqlite3

from PyQt5.QtCore import QDateTime, Qt
from PyQt5.QtWidgets import (QCheckBox, QDateTimeEdit, QFileDialog, QFormLayout, QHBoxLayout,
                             QLineEdit, QVBoxLayout, QWidget)

from ...core.config_manager import read_json, read_yaml
from ...core.sport_registry import exercise_name
from ...database.repositories import people
from ...engines.badminton_engine import BadmintonEngine
from ...services.badminton_workspace import store_video, workspace_inputs
from ...services.video_service import probe_video
from ...workers.qt_process import ProcessJob
from ..dialogs.camera import CameraDialog
from ..widgets.common import button, card, combo, label, populate, translate
from ..widgets.layout import adjustable_splitter
from ..widgets.video import VideoPlayer
from ..widgets.workspace import VIDEO_FILTER, show_archived_report, workspace_panel


ACTIONS = ("ready", "serve")
HANDS = [("Chọn tay cầm vợt…", None), ("Tay trái", "left"), ("Tay phải", "right")]


class BadmintonVideo(QWidget):
    def __init__(self, window, live=False):
        super().__init__()
        self.window = window
        self.live = live
        self.source = None
        self.job = ProcessJob(self)
        self.job.progress.connect(self.show_progress)
        self.job.result.connect(lambda result: window.open_unsaved(result["uid"], badminton_page=self))
        self.job.failed.connect(self.show_progress)
        self.job.idle.connect(self.update_actions)
        body, outer = workspace_panel("Quay video trực tiếp rồi chấm" if live else "Chấm điểm Video")
        self.outer = outer
        self.result_host = None
        options, form_box = card("Thiết lập")
        form = QFormLayout()
        self.exercise = combo([(exercise_name(k, "vi"), k) for k in ACTIONS])
        self.student = combo()
        profile_row = QHBoxLayout()
        profile_row.addWidget(self.student, 1)
        self.create_student_button = button("Tạo hồ sơ…", self.create_student)
        self.lookup_student_button = button("Tra cứu…", self.open_student_lookup)
        profile_row.addWidget(self.create_student_button)
        profile_row.addWidget(self.lookup_student_button)
        self.hand = combo(HANDS)
        self.when = QDateTimeEdit(QDateTime.currentDateTime())
        self.when.setDisplayFormat("dd/MM/yyyy HH:mm:ss")
        self.when.setCalendarPopup(True)
        self.notes = QLineEdit()
        self.roi = QLineEdit()
        self.roi.setPlaceholderText("x0,y0,x1,y1  (0–1)")
        self.sidecar = QCheckBox(translate("Sử dụng chú thích video"))
        self.sidecar.setChecked(True)
        self.force = QCheckBox(translate("Trích lại khung xương từ đầu"))
        for name, widget in (("Bài tập", self.exercise),
                             ("Tay cầm vợt (chọn thủ công)", self.hand), ("Ngày giờ quay", self.when),
                             ("Ghi chú", self.notes), ("Vùng người tập (ROI)", self.roi)):
            form.addRow(label(name), widget)
        form.addRow(label("Hồ sơ học viên"), profile_row)
        form.addRow(self.sidecar)
        form.addRow(self.force)
        form_box.addLayout(form)
        form_box.addStretch()
        preview, video = card("Video đầu vào")
        self.player = VideoPlayer()
        self.player.surface.setMinimumHeight(140)
        self.selector = combo()
        self.video_info = label("Chưa chọn video", "muted", True)
        controls = QHBoxLayout()
        if live:
            controls.addWidget(button("Mở Camera & Bắt đầu quay", self.record, True))
            video.addWidget(label("Video được chấm sau khi dừng và lưu.", "muted", True))
        else:
            controls.addWidget(self.selector, 1)
            controls.addWidget(button("Tải video từ máy…", self.upload))
        video.addLayout(controls)
        video.addWidget(self.video_info)
        video.addWidget(self.player, 1)
        self.archived_report = None
        if not live:
            self.archive_button = button("Xem kết quả đã có", self.open_archive)
            self.archive_button.hide()
            video.addWidget(self.archive_button, alignment=Qt.AlignLeft)
        self.form_split = adjustable_splitter(Qt.Horizontal, window.db.storage,
                                              "badminton-camera" if live else "badminton-video", (options, preview), [380, 710])
        outer.addWidget(self.form_split, 1)
        row = QHBoxLayout()
        self.progress = label("", "muted", True)
        self.run = button("Bắt đầu Phân tích & Chấm điểm", self.analyze, True)
        self.cancel = button("Hủy tác vụ", self.job.cancel)
        row.addWidget(self.progress, 1)
        row.addWidget(self.cancel)
        row.addWidget(self.run)
        outer.addLayout(row)
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().addWidget(body)
        self.setup = body
        self.exercise.currentIndexChanged.connect(self.refresh_inputs)
        self.student.currentIndexChanged.connect(self.refresh_inputs)
        self.student.currentIndexChanged.connect(self.update_actions)
        self.hand.currentIndexChanged.connect(self.update_actions)
        self.selector.activated.connect(self.choose_input)
        self.refresh()
        self.update_actions()

    def refresh(self):
        current_student = self.student.currentData()
        allowed = self.window.badminton_student_ids()
        students = [(f"{p['code']} · {p['name']}", p["id"]) for p in people(self.window.db, "students", active=True)
                    if p["id"] in allowed]
        populate(self.student, [("Chọn hồ sơ học viên…", None), *students], current=current_student)
        self.refresh_inputs()

    def create_student(self):
        person_id = self.window.edit_person("students")
        if person_id is not None:
            self.refresh()
            index = self.student.findData(person_id)
            if index >= 0:
                self.student.setCurrentIndex(index)

    def open_student_lookup(self):
        if self.window.badminton is None:
            return
        self.window.badminton.setCurrentWidget(self.window.lookup)
        self.window.lookup.setCurrentWidget(self.window.lookup.students)

    def refresh_inputs(self):
        engine = BadmintonEngine(self.window.config.values, self.window.db.storage)
        paths = {p.resolve(): p for p in workspace_inputs(engine, self.exercise.currentData())}
        student_id = self.student.currentData()
        if student_id is not None:
            linked = self.window.db.rows("SELECT path FROM student_videos WHERE student_id=? AND exercise_id=? ORDER BY id DESC",
                                         (student_id, self.exercise.currentData()))
            for row in linked:
                path = Path(row["path"])
                if not path.is_absolute():
                    path = self.window.db.storage / path
                if path.is_file():
                    paths[path.resolve()] = path
        current = str(self.source) if self.source else None
        options = [("Chọn video trong Input / hồ sơ…", None)] + [(p.name, str(p)) for p in paths.values()]
        populate(self.selector, options, current=current)
        if not self.live and self.source and self.source.name.split("_")[1:2] != [self.exercise.currentData()]:
            self.source = None
            self.player.release()
            self.player.surface.empty(translate("Chưa chọn video"))
            self.video_info.setText(translate("Chưa chọn video"))
            self.update_archive()
            self.update_actions()

    def choose_input(self):
        if path := self.selector.currentData():
            self.load_video(path)

    def upload(self):
        path, _ = QFileDialog.getOpenFileName(self, translate("Tải video từ máy…"), "", VIDEO_FILTER)
        if path:
            self.import_video(path)

    def import_video(self, path):
        try:
            engine = BadmintonEngine(self.window.config.values, self.window.db.storage)
            target = store_video(engine, path, "trainee", self.exercise.currentData())
            self.load_video(target)
            self.refresh_inputs()
            self.selector.setCurrentIndex(self.selector.findData(str(target)))
        except (OSError, ValueError) as error:
            self.show_progress(str(error))

    def record(self):
        if self.student.currentData() is None:
            self.show_progress("Hãy chọn hoặc tạo hồ sơ học viên trước khi quay.")
            return
        if self.hand.currentData() not in ("left", "right"):
            self.show_progress("Chọn tay cầm vợt trái hoặc phải trước khi mở camera.")
            return
        try:
            engine = BadmintonEngine(self.window.config.values, self.window.db.storage)
            config_path = engine.config_path()
            cfg = read_yaml(config_path)
            model_path = engine.model_path(cfg)
            reference_path = engine.reference_path(self.exercise.currentData())
            if not reference_path.is_file():
                raise FileNotFoundError(f"Chưa có chuẩn HLV: {reference_path}")
            feedback = {"root": str(engine.root), "config_path": str(config_path),
                        "model_path": str(model_path), "reference_path": str(reference_path),
                        "exercise": self.exercise.currentData(), "hand": self.hand.currentData()}
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
            self.show_progress(str(error))
            return
        dialog = CameraDialog(self.window.db.storage, self, allow_stream=True, feedback=feedback)
        if dialog.exec_() and dialog.recorded:
            time = self.when.dateTime()
            self.import_video(dialog.path)
            self.when.setDateTime(time)
            if self.source:
                self.analyze()

    def load_video(self, path):
        try:
            self.meta = probe_video(path)
            self.source = Path(path)
            self.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(self.source.stat().st_mtime)))
        except (OSError, ValueError) as error:
            self.show_progress(str(error))
            return
        m = self.meta
        self.video_info.setText(f"{self.source.name}  ·  {m['width']} × {m['height']}  ·  {m['fps']:.2f} FPS  ·  {m['duration_s']:.2f} s")
        self.player.load(self.source)
        self.update_archive()
        self.update_actions()

    def update_archive(self):
        if self.live:
            return
        self.archived_report = None
        dates = []
        if self.source:
            output = self.window.config.path_for("badminton_root") / "Output"
            for path in output.glob("*/report.json"):
                if not path.with_name("report.html").is_file():
                    continue
                try:
                    result = read_json(path)
                    if result.get("video") == self.source.stem and result.get("exercise") == self.exercise.currentData():
                        dates.append((result.get("scored_at") or "", path.parent))
                except (OSError, ValueError):
                    continue
        if dates:
            self.archived_report = max(dates)[1]
        self.archive_button.setVisible(self.archived_report is not None)

    def open_archive(self):
        if self.archived_report:
            show_archived_report(self, self.archived_report, self.source)

    def update_actions(self):
        free = not self.job.busy
        valid_hand = self.hand.currentData() in ("left", "right")
        self.run.setEnabled(free and bool(self.source) and self.student.currentData() is not None and valid_hand)
        self.cancel.setEnabled(not free)
        self.form_split.setEnabled(free)

    def show_progress(self, text):
        self.progress.setText(text)
        self.window.status(text)

    def analyze(self):
        if not self.source or self.job.busy:
            return
        try:
            roi = [float(value.strip()) for value in self.roi.text().split(",")] if self.roi.text().strip() else None
            student = self.student.currentData()
            if student is None:
                raise ValueError("Hãy chọn hoặc tạo hồ sơ học viên trước khi chấm.")
            if self.hand.currentData() not in ("left", "right"):
                raise ValueError("Chọn tay cầm vợt trái hoặc phải trước khi chấm.")
            options = {"exercise": self.exercise.currentData(), "source": str(self.source), "student_id": student,
                       "hand": self.hand.currentData(), "notes": self.notes.text(), "use_sidecar": self.sidecar.isChecked(),
                       "force_pose": self.force.isChecked(), "roi": roi,
                       "recorded_at": self.when.dateTime().toString("yyyy-MM-dd HH:mm:ss")}
            self.player.pause()
            self.job.start("prepare", options, self.window.config.values)
            self.update_actions()
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
            self.show_progress(str(error))

    def show_result(self, view):
        if self.result_host:
            self.result_host.player.release()
            self.result_host.deleteLater()
        self.result_host = view
        self.setup.hide()
        self.layout().addWidget(view)

    def back(self):
        if self.result_host:
            self.result_host.hide()
        self.setup.show()

    def close_players(self):
        self.player.release()
        if self.result_host:
            self.result_host.player.release()

    def hideEvent(self, event):
        self.player.pause()
        super().hideEvent(event)

