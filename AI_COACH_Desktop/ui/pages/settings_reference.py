from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                             QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QSpinBox, QVBoxLayout, QWidget)

from ...core.sport_registry import EXERCISES, exercise_name
from ...services.reference_service import reference_info, reference_videos
from ...services.report_service import display, phase_name
from ...workers.qt_process import ProcessJob
from ..widgets.common import button, card, combo, fill_table, label, page, scroll, selected, table
from ..widgets.image_viewer import open_image_files
from .people import play_video


class ReferencePage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.job = ProcessJob(self)
        self.job.progress.connect(window.status)
        self.job.result.connect(self.built)
        self.job.failed.connect(lambda error: window.message("Không dựng được chuẩn", error))
        self.job.idle.connect(self.refresh)
        body, layout = page()
        box, desc = card()
        self.exercise = combo([(exercise_name(e, window.locale), e) for e in EXERCISES])
        self.exercise.currentIndexChanged.connect(self.refresh)
        self.source = label("", "muted", True)
        desc.addWidget(self.exercise)
        desc.addWidget(self.source)
        layout.addWidget(box)
        self.criteria = table(["Pha", "Tiêu chí", "Cận dưới", "Cận trên", "Dung sai", "Đơn vị", "Trọng số tiêu chí", "Trọng số pha"], 210)
        self.criteria.setColumnWidth(1, 190)
        layout.addWidget(self.criteria, 2)
        library, box = card("Video HLV trong thư viện")
        self.videos = table(["HLV", "Video", "Vai trò"], 140)
        box.addWidget(self.videos)
        row = QHBoxLayout()
        row.addWidget(button("Mở video", self.play))
        row.addWidget(button("Mở ảnh tư thế…", lambda: open_image_files(self)))
        self.rebuild = button("Dựng phiên bản chuẩn…", self.build, True)
        row.addWidget(self.rebuild)
        row.addStretch()
        box.addLayout(row)
        layout.addWidget(library, 1)
        self.note = label("", "muted", True)
        layout.addWidget(self.note)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(scroll(body))

    def refresh(self):
        exercise = self.exercise.currentData()
        db = self.window.db
        self.video_rows = reference_videos(db, exercise=exercise)
        sources = []
        hashes = {}
        self.note.setText("Chuẩn Sprint Start được xem theo cấu hình V3.2 của engine." if exercise == "sprint_start" else
                          "Thêm video ở trang Huấn luyện viên. Mỗi lần dựng thành công tạo một phiên bản chuẩn Desktop.")
        try:
            info = reference_info(db, self.window.config.values, exercise)
            sources, hashes = info.get("sources", []), info.get("content_hashes", {})
            self.source.setText(f"Phiên bản {info['version']}\n{info['path']}\n"
                                f"Nguồn {display(sources)} · Ngày xây dựng {display(info['built_on'])}\n{info['note']}")
            fill_table(self.criteria, [(phase_name(ph), name, display(lo), display(hi), display(tol), unit,
                                        display(weight), f"{phase_weight:.0%}" if phase_weight is not None else "—")
                                       for ph, name, lo, hi, tol, unit, weight, phase_weight in info["rows"]])
        except (KeyError, OSError, ValueError, AttributeError) as exc:
            self.source.setText(f"Không đọc được chuẩn · {exc}")
            self.criteria.setRowCount(0)
        roles = []
        for r in self.video_rows:
            if hashes.get(r["source_name"]) == r["content_hash"]:
                roles.append("Nguồn chuẩn")
            elif r["source_name"] in sources:
                roles.append("Trùng tên trong nguồn chuẩn · chưa xác minh")
            else:
                roles.append("Thư viện")
        fill_table(self.videos, [(f"{r['code']} · {r['name']}", r["source_name"], role)
                                 for r, role in zip(self.video_rows, roles)], [r["path"] for r in self.video_rows])
        self.rebuild.setEnabled(exercise != "sprint_start" and bool(self.video_rows) and not self.job.busy)

    def play(self):
        path = selected(self.videos)
        if path:
            play_video(self.window.db.storage / path, self, self.window.config.values["play_speed"])
        else:
            self.window.status("Chọn một video HLV.")

    def build(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Dựng chuẩn từ video HLV")
        dialog.resize(505, 355)
        box = QVBoxLayout(dialog)
        box.addWidget(label("Chọn video HLV thực hiện đúng. Bản mới sẽ được dùng cho các phiên tiếp theo.", wrap=True))
        listing = QListWidget()
        for row in self.video_rows:
            item = QListWidgetItem(f"{row['code']} · {row['source_name']}")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            listing.addItem(item)
        box.addWidget(listing)
        confirm = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        confirm.button(QDialogButtonBox.Ok).setText("Dựng và dùng chuẩn mới")
        confirm.button(QDialogButtonBox.Cancel).setText("Hủy")
        confirm.accepted.connect(dialog.accept)
        confirm.rejected.connect(dialog.reject)
        box.addWidget(confirm)
        if not dialog.exec_():
            return
        videos = [row for i, row in enumerate(self.video_rows) if listing.item(i).checkState() == Qt.Checked]
        if not videos:
            self.window.status("Chọn ít nhất một video HLV.")
            return
        try:
            self.job.start("build_reference", {"videos": videos, "exercise": self.exercise.currentData()},
                           self.window.config.values)
        except (OSError, RuntimeError) as exc:
            self.window.message("Không thể chạy", str(exc))
        self.refresh()

    def built(self, data):
        text = f"Đã dùng {len(data['used'])} video để dựng chuẩn."
        if data["skipped"]:
            text += " Video bị bỏ qua do thiếu đoạn phù hợp: " + ", ".join(data["skipped"])
        self.window.status(text)
        self.window.check_health()


class SettingsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        body, layout = page()
        preferences, pref = card(window.tr_text("Giao diện và phát lại"))
        form = QFormLayout()
        self.fields = {
            "theme": combo([("Sáng · Light", "light"), ("Tối · Dark", "dark")]),
            "language": combo([("Tiếng Việt", "vi"), ("English", "en")]),
            "font_size": QSpinBox(),
            "play_speed": combo([(f"{x:g}×", x) for x in (.25, .5, 1., 2.)]),
            "auto_pause": QCheckBox(window.tr_text("Tạm dừng video khi đến mốc lỗi")),
            "export_format": combo([(x, x) for x in ("PDF", "CSV", "JSON", "PNG", "MP4")]),
        }
        self.fields["font_size"].setRange(8, 16)
        for name, title in (("theme", "Chủ đề"), ("language", "Ngôn ngữ"), ("font_size", "Cỡ chữ"),
                            ("play_speed", "Tốc độ video"), ("auto_pause", "Tự dừng tại lỗi"), ("export_format", "Xuất mặc định")):
            form.addRow(window.tr_text(title), self.fields[name])
        pref.addLayout(form)
        layout.addWidget(preferences)
        advanced, adv = card(window.tr_text("Đường dẫn và môi trường"))
        advanced_form = QFormLayout()
        self.fields["device"] = combo([("CPU", "cpu"), ("CUDA · GPU 0", "cuda:0")])
        advanced_form.addRow("Thiết bị Sprint", self.fields["device"])
        path_keys = [("data_dir", "Thư mục dữ liệu", True), ("sprint_root", "Engine điền kinh", True),
                     ("badminton_root", "Engine cầu lông", True), ("sprint_onnx", "RTMPose-M (.onnx)", False),
                     ("sprint_yolo", "YOLO (.pt)", False), ("sprint_phase_registry", "Thư mục registry LightGBM", True),
                     ("badminton_model", "MediaPipe (.task)", False)]
        for key, title, is_dir in path_keys:
            edit = QLineEdit()
            edit.setPlaceholderText("Theo cấu hình engine" if key not in ("data_dir", "sprint_root", "badminton_root") else "")
            self.fields[key] = edit
            line = QHBoxLayout()
            line.addWidget(edit, 1)
            line.addWidget(button("Duyệt…", lambda _, e=edit, d=is_dir: self.browse(e, d)))
            advanced_form.addRow(window.tr_text(title), line)
        adv.addLayout(advanced_form)
        adv.addWidget(label("Đường dẫn tương đối tính từ thư mục ứng dụng. Đổi thư mục dữ liệu sẽ mở kho dữ liệu tại vị trí mới.", "muted", True))
        commands = QHBoxLayout()
        commands.addWidget(button(window.tr_text("Kiểm tra dependency"), window.check_health))
        commands.addWidget(button(window.tr_text("Lưu thiết lập"), self.save, True))
        commands.addStretch()
        adv.addLayout(commands)
        self.health = label("", "muted", True)
        adv.addWidget(self.health)
        layout.addWidget(advanced)
        layout.addStretch()
        host = QVBoxLayout(self)
        host.setContentsMargins(0, 0, 0, 0)
        host.addWidget(scroll(body))
        self.refresh()

    def browse(self, edit, is_dir):
        if is_dir:
            path = QFileDialog.getExistingDirectory(self, "Chọn thư mục", edit.text())
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Chọn mô hình", edit.text())
        if path:
            edit.setText(path)

    def refresh(self):
        config = self.window.config.values
        for name, widget in self.fields.items():
            value = config[name]
            if hasattr(widget, "findData"):
                widget.setCurrentIndex(max(0, widget.findData(value)))
            elif isinstance(widget, QSpinBox):
                widget.setValue(value)
            elif isinstance(widget, QCheckBox):
                widget.setChecked(value)
            else:
                widget.setText(str(value))
        self.refresh_health()

    def refresh_health(self):
        parts = []
        for key, data in self.window.health.items():
            deps = " · ".join(f"{name} {'✓' if good else 'thiếu'}" for name, good in data["dependencies"].items())
            resources = " · ".join(f"{name} {'✓' if entry['present'] else 'thiếu'}" for name, entry in data["resources"].items())
            parts.append(f"{exercise_name(key, self.window.locale)} · {data['device']}\n{deps}\n{resources}")
            if data["warnings"]:
                parts.append(" · ".join(data["warnings"]))
        self.health.setText("\n\n".join(parts) or "Đang kiểm tra môi trường…")

    def save(self):
        new = {}
        for key, item in self.fields.items():
            if hasattr(item, "currentData"):
                new[key] = item.currentData()
            elif isinstance(item, QSpinBox):
                new[key] = item.value()
            elif isinstance(item, QCheckBox):
                new[key] = item.isChecked()
            else:
                new[key] = item.text().strip()
        self.window.apply_settings(new)

