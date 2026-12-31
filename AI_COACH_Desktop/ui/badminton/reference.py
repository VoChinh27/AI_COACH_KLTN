from pathlib import Path
import hashlib
import sqlite3

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QMessageBox,
                             QHBoxLayout, QListWidget, QListWidgetItem, QPlainTextEdit, QSpinBox, QTabWidget,
                             QVBoxLayout, QWidget)

from ...core.result_schema import file_hash
from ...core.sport_registry import exercise_name
from ...database.repositories import people
from ...engines.badminton_engine import BadmintonEngine
from ...services.badminton_workspace import workspace_inputs
from ...services.reference_service import add_reference_video, reference_info, reference_videos
from ...services.report_service import display, phase_name
from ...workers.qt_process import ProcessJob
from ..widgets.common import button, card, combo, fill_table, label, populate, scroll, selected, table, translate
from ..widgets.image_viewer import open_image_files
from ..widgets.workspace import VIDEO_FILTER, play_clip, workspace_panel
from .video import ACTIONS


class BadmintonReference(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.job = ProcessJob(self)
        self.cfg_job = ProcessJob(self)
        self.job.progress.connect(window.status)
        self.job.result.connect(self.built)
        self.job.failed.connect(lambda error: window.message("Không dựng được chuẩn", error))
        self.job.idle.connect(self.refresh)
        self.cfg_job.result.connect(self.config_read)
        self.cfg_job.failed.connect(lambda error: window.message("Lỗi cấu hình", error))
        body, layout = workspace_panel("Chuẩn HLV & Cấu hình")
        self.refs = QTabWidget()
        self.places = {}
        for exercise in ACTIONS:
            panel, grid = workspace_panel()
            source = label("", "muted", True)
            view = table(["Pha", "Tiêu chí", "Giá trị chuẩn", "Dung sai", "Cận dưới", "Cận trên", "Mức", "Trọng số"], 170)
            grid.addWidget(source)
            grid.addWidget(view, 1)
            self.refs.addTab(panel, exercise_name(exercise, window.locale))
            self.places[exercise] = (source, view)
        self.refs.setMinimumHeight(270)
        layout.addWidget(self.refs)
        box, directory = card("Video HLV và dựng lại chuẩn")
        coach_row = QHBoxLayout()
        self.coach = combo()
        self.coach_create = button("Tạo hồ sơ HLV…", self.create_coach)
        self.coach_lookup = button("Tra cứu hồ sơ…", self.open_coach_lookup)
        self.reference_hand = combo([("Chọn tay cầm vợt…", None), ("Tay trái", "left"), ("Tay phải", "right")])
        coach_row.addWidget(label("Hồ sơ HLV"))
        coach_row.addWidget(self.coach, 1)
        coach_row.addWidget(self.coach_create)
        coach_row.addWidget(self.coach_lookup)
        coach_row.addWidget(label("Tay HLV"))
        coach_row.addWidget(self.reference_hand)
        directory.addLayout(coach_row)
        self.library = table(["Video", "Nguồn"], 136)
        self.library.cellDoubleClicked.connect(lambda *_: self.play())
        self.library.itemSelectionChanged.connect(self.update_delete_video_button)
        directory.addWidget(self.library)
        row = QHBoxLayout()
        row.addWidget(button("Mở video", self.play))
        row.addWidget(button("Mở ảnh tư thế…", lambda: open_image_files(self)))
        row.addWidget(button("Tải video HLV…", self.upload))
        self.delete_video_button = button("Xóa khỏi thư viện", self.delete_video)
        self.delete_video_button.setEnabled(False)
        row.addWidget(self.delete_video_button)
        self.rebuild = button("Dựng lại bộ chuẩn", self.build, True)
        row.addWidget(self.rebuild)
        row.addStretch()
        directory.addLayout(row)
        layout.addWidget(box)
        settings, cfg = card("Cấu hình ngưỡng")
        self.config_origin = label("", "muted", True)
        cfg.addWidget(self.config_origin)
        controls = QHBoxLayout()
        controls.addWidget(button("Cấu hình nhanh…", self.quick))
        controls.addWidget(button("Tất cả tham số (nâng cao)…", self.advanced))
        controls.addStretch()
        cfg.addLayout(controls)
        layout.addWidget(settings)
        layout.addStretch()
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().addWidget(scroll(body))
        self.refs.currentChanged.connect(self.refresh)
        self.coach.currentIndexChanged.connect(self.refresh)
        self.config_data = None
        self.cfg_saving = False

    @property
    def exercise(self):
        return ACTIONS[self.refs.currentIndex()]

    def refresh(self):
        current_coach = self.coach.currentData()
        allowed = self.window.badminton_person_ids("coaches")
        coaches = [(f"{p['code']} · {p['name']}", p["id"]) for p in people(self.window.db, "coaches", active=True)
                   if p["id"] in allowed]
        populate(self.coach, [("Chọn hồ sơ HLV…", None), *coaches], current=current_coach)
        for exercise, (source, grid) in self.places.items():
            try:
                info = reference_info(self.window.db, self.window.config.values, exercise)
                source.setText(f"{display(info['sources'])}\n{info['path']}")
                reference = info["criteria_metadata"]
                fill_table(grid, [(phase_name(ph), name, f"{display((lo + hi) / 2)} {unit}", display(tol),
                                   display(lo), display(hi), reference.get((ph, name)), display(weight))
                                  for ph, name, lo, hi, tol, unit, weight, _ in info["rows"]])
            except (OSError, ValueError, KeyError, TypeError) as err:
                source.setText(str(err))
                grid.setRowCount(0)
        engine = BadmintonEngine(self.window.config.values, self.window.db.storage)
        self.config_origin.setText(str(engine.config_path()))
        rows = {p.resolve(): (p.stem, p.parent.name) for p in workspace_inputs(engine, self.exercise, "coach")}
        self.video_sources = {p.resolve(): {"kind": "input"} for p in workspace_inputs(engine, self.exercise, "coach")}
        hidden = {row["key"] for row in self.window.db.rows(
            "SELECT key FROM app_settings WHERE key LIKE ?", ("badminton.hidden_reference_video.%",))}
        for v in reference_videos(self.window.db, exercise=self.exercise, coach=self.coach.currentData()):
            path = (self.window.db.storage / v["path"]).resolve()
            rows[path] = (v["source_name"], v["name"])
            self.video_sources[path] = {"kind": "linked", "content_hash": v["content_hash"]}
        self.paths = [p for p in rows if p.is_file() and
                      (self.video_sources[p]["kind"] == "linked" or self.hidden_video_key(p) not in hidden)]
        fill_table(self.library, [rows[p] for p in self.paths], self.paths)
        self.update_delete_video_button()
        self.rebuild.setEnabled(bool(self.paths) and self.coach.currentData() is not None and not self.job.busy)

    @staticmethod
    def hidden_video_key(path):
        canonical = str(Path(path).resolve()).casefold().encode("utf-8")
        return "badminton.hidden_reference_video." + hashlib.sha256(canonical).hexdigest()

    def update_delete_video_button(self):
        if hasattr(self, "delete_video_button"):
            path = selected(self.library)
            self.delete_video_button.setEnabled(path is not None and not self.job.busy)

    def delete_video(self):
        path = selected(self.library)
        if path is None:
            self.window.status("Chọn video HLV cần xóa khỏi thư viện.")
            return
        answer = QMessageBox.question(
            self, "Xóa khỏi thư viện",
            "Gỡ video khỏi thư viện HLV hiện tại? Tệp video gốc sẽ được giữ lại. Bộ chuẩn đang hoạt động chỉ thay đổi sau khi dựng lại.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        try:
            source = self.video_sources.get(Path(path).resolve(), {"kind": "input"})
            with self.window.db.connect() as conn:
                if source["kind"] == "linked":
                    conn.execute("DELETE FROM reference_videos WHERE coach_id=? AND exercise_id=? AND content_hash=?",
                                 (self.coach.currentData(), self.exercise, source["content_hash"]))
                else:
                    key = self.hidden_video_key(path)
                    conn.execute("INSERT INTO app_settings(key,value) VALUES (?,?) "
                                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                                 (key, str(Path(path).resolve())))
        except sqlite3.Error as error:
            self.window.message("Không xóa được video khỏi thư viện", str(error))
            return
        self.refresh()
        self.window.status("Đã xóa khỏi thư viện HLV. Tệp đầu vào vẫn được giữ; hãy dựng lại chuẩn nếu muốn cập nhật nguồn.")

    def create_coach(self):
        person_id = self.window.edit_person("coaches")
        if person_id is not None:
            self.refresh()
            index = self.coach.findData(person_id)
            if index >= 0:
                self.coach.setCurrentIndex(index)

    def open_coach_lookup(self):
        if self.window.badminton is None:
            return
        self.window.badminton.setCurrentWidget(self.window.lookup)
        self.window.lookup.setCurrentWidget(self.window.lookup.coaches)

    def play(self):
        if path := selected(self.library):
            play_clip(self, path)

    def upload(self):
        if self.coach.currentData() is None:
            self.window.message("Chưa chọn hồ sơ HLV", "Hãy chọn hoặc tạo hồ sơ HLV trước khi gắn video mẫu.")
            return
        hand = self.reference_hand.currentData()
        if hand not in ("left", "right"):
            self.window.message("Chưa chọn tay cầm vợt", "Chọn tay trái hoặc tay phải để gắn thủ công cho video HLV.")
            return
        paths, _ = QFileDialog.getOpenFileNames(self, translate("Tải video HLV…"), "", VIDEO_FILTER)
        if paths:
            for path in paths:
                try:
                    add_reference_video(self.window.db, self.coach.currentData(), self.exercise, path, racket_hand=hand)
                except (OSError, ValueError, sqlite3.Error) as error:
                    self.window.message("Không nhập được video", str(error))
            self.refresh()

    def build(self):
        if self.coach.currentData() is None:
            self.window.message("Chưa chọn hồ sơ HLV", "Chọn hoặc tạo hồ sơ HLV trước khi dựng chuẩn.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(translate("Dựng lại bộ chuẩn"))
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("Chọn video HLV thực hiện đúng.", wrap=True))
        listing = QListWidget()
        for path in self.paths:
            item = QListWidgetItem(path.name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            listing.addItem(item)
        layout.addWidget(listing)
        actions = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        actions.accepted.connect(dialog.accept)
        actions.rejected.connect(dialog.reject)
        layout.addWidget(actions)
        if dialog.exec_():
            chosen = [p for i, p in enumerate(self.paths) if listing.item(i).checkState() == Qt.Checked]
            if chosen:
                self.build_from(chosen)

    def build_from(self, chosen):
        try:
            coach_id = self.coach.currentData()
            if coach_id is None:
                raise ValueError("Chọn hồ sơ HLV trước khi dựng chuẩn để video được gắn đúng người.")
            hand = self.reference_hand.currentData()
            if hand not in ("left", "right"):
                raise ValueError("Chọn tay trái hoặc tay phải cho video HLV trước khi dựng chuẩn.")
            videos = []
            for path in chosen:
                add_reference_video(self.window.db, coach_id, self.exercise, path, racket_hand=hand)
                videos.append({"path": str(path), "source_name": path.stem, "content_hash": file_hash(path),
                               "racket_hand": hand})
            self.job.start("build_reference", {"exercise": self.exercise, "videos": videos}, self.window.config.values)
            self.rebuild.setEnabled(False)
            self.update_delete_video_button()
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
            self.window.message("Không dựng được chuẩn", str(error))

    def built(self, data):
        self.window.status(f"{translate('Video dùng dựng chuẩn')}  {', '.join(data['used'])}")
        self.refresh()
        self.window.check_health()

    def quick(self):
        self.open_config("quick")

    def advanced(self):
        self.open_config("advanced")

    def open_config(self, mode):
        if not self.cfg_job.busy:
            self.cfg_mode = mode
            self.cfg_saving = False
            self.cfg_job.start("badminton_settings", {}, self.window.config.values)

    def config_read(self, data):
        if self.cfg_saving:
            self.window.status(translate("Đã lưu YAML và bản sao lưu."))
            self.refresh()
            self.window.check_health()
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(translate("Cấu hình ngưỡng"))
        dialog.resize(800, 650)
        layout = QVBoxLayout(dialog)
        if self.cfg_mode == "advanced":
            editor = QPlainTextEdit()
            editor.setPlainText(data["text"])
            layout.addWidget(editor, 1)
            edited = editor.toPlainText
        else:
            page, form_layout = workspace_panel()
            setters = []
            entries = {tuple(v["keys"]): v["value"] for v in data["leaves"]}
            for group in data["groups"]:
                box, items = card(group["title"])
                items.addWidget(label(group["help"], "muted", True))
                form = QFormLayout()
                for spec in group["items"]:
                    keys = tuple(spec["keys"])
                    old = entries.get(keys)
                    field = self.config_field(spec, old)
                    form.addRow(label(spec["label"]), field)
                    setters.append((keys, old, field))
                items.addLayout(form)
                form_layout.addWidget(box)
            layout.addWidget(scroll(page), 1)
            edited = lambda: [{"keys": keys, "value": field.value()} for keys, old, field in setters if field.value() != old]
        actions = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        actions.accepted.connect(dialog.accept)
        actions.rejected.connect(dialog.reject)
        layout.addWidget(actions)
        if dialog.exec_():
            changes = edited()
            if changes != data["text"] and changes:
                self.cfg_saving = True
                self.cfg_job.start("badminton_settings", {"text" if self.cfg_mode == "advanced" else "changes": changes},
                                   self.window.config.values)

    def config_field(self, spec, old):
        kind = spec["kind"]
        if kind == "bool":
            field = QCheckBox()
            field.setChecked(bool(old))
            field.value = field.isChecked
            return field
        if kind == "int_or_null":
            editor = combo([("Tắt", False), ("Bật", True)])
            editor.setCurrentIndex(0 if old is None else 1)
            number = QSpinBox()
            number.setRange(spec["min"], spec["max"])
            number.setValue(spec["default"] if old is None else old)
            field = QWidget()
            row = QHBoxLayout(field)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(editor)
            row.addWidget(number)
            field.value = lambda: number.value() if editor.currentData() else None
            return field
        field = QDoubleSpinBox()
        field.setRange(spec["min"], spec["max"])
        field.setSingleStep(spec["step"])
        field.setDecimals(3)
        field.setValue(old if old is not None else spec["min"])
        return field

