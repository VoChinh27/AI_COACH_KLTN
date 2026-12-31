from collections import Counter
from pathlib import Path
from statistics import median

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices, QImage
from PyQt5.QtWidgets import (QDialog, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QPlainTextEdit,
                             QTabWidget, QVBoxLayout, QWidget)

from ...core.sport_registry import EXERCISES, SPORTS, STATUS, exercise_name, sport_name
from ...services.verification import NO_BADMINTON_TRUTH, REVIEW_NOTICE, matches
from ...services.verification_charts import render_chart
from ...services.verification_export import value_text
from ...services.verification_metrics import mean_available
from ...services.verification_sessions import DATA_LIMITED, FAILED
from ...workers.qt_process import ProcessJob
from ..widgets.common import button, card, combo, fill_table, label, page, populate, scroll, selected, table
from ..widgets.image_viewer import ImageItem, ImageViewer
from ..widgets.media import MediaSurface


FILTERS = (("sport", "Môn thể thao"), ("exercise", "Bài tập"), ("engine", "Engine"),
           ("model", "Phiên bản mô hình"), ("config", "Phiên bản cấu hình"), ("dataset", "Bộ dữ liệu"))
TABS = ("Tổng quan hệ thống", "Điền kinh", "Cầu lông", "Chất lượng dữ liệu", "Hiệu suất xử lý", "Nguồn dữ liệu và giới hạn")
MISSING = "—"


class SourceDialog(QDialog):
    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.setWindowTitle(path.name)
        self.resize(935, 660)
        layout = QVBoxLayout(self)
        layout.addWidget(label(str(path), "muted", True))
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(path.read_text(encoding="utf-8-sig", errors="replace"))
        layout.addWidget(text)


class VerificationPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.job = ProcessJob(self)
        self.job.result.connect(self.loaded)
        self.job.failed.connect(lambda error: self.state.setText(f"Không đọc được dữ liệu kiểm định · {error}"))
        self.catalog = None
        self.pending_result = None
        self.phase = "overall"
        self.cache = {}
        view, layout = page()
        filter_card, filters = card("Bộ lọc kiểm định")
        self.filter_grid = QGridLayout()
        self.filter_labels = {}
        self.filter_columns = 0
        self.filters = {}
        for key, name in FILTERS:
            field = combo([("Tất cả", None)])
            field.currentIndexChanged.connect(self.filter_changed)
            self.filters[key] = field
            self.filter_labels[key] = label(name, "muted")
        self.arrange_filters(3)
        filters.addLayout(self.filter_grid)
        layout.addWidget(filter_card)
        toolbar = QHBoxLayout()
        self.state = label("Đang chờ dữ liệu kiểm định…", "muted", True)
        toolbar.addWidget(self.state, 1)
        toolbar.addWidget(button("Xóa bộ lọc", self.clear_filters))
        self.reload = button("Làm mới dữ liệu", self.refresh)
        toolbar.addWidget(self.reload)
        self.export = button("Xuất báo cáo kiểm định…", self.export_report, True)
        self.export.setEnabled(False)
        toolbar.addWidget(self.export)
        layout.addLayout(toolbar)
        self.tabs = QTabWidget()
        self.tab_areas = []
        for name in TABS:
            area = scroll(QWidget())
            self.tabs.addTab(area, name)
            self.tab_areas.append(area)
        self.tabs.currentChanged.connect(self.render_selected)
        layout.addWidget(self.tabs, 1)
        host = QVBoxLayout(self)
        host.setContentsMargins(0, 0, 0, 0)
        host.addWidget(view)
        self.render_selected()

    def arrange_filters(self, columns):
        if columns == self.filter_columns:
            return
        self.filter_columns = columns
        for index, (key, _) in enumerate(FILTERS):
            column = index % columns
            row = (index // columns) * 2
            self.filter_grid.addWidget(self.filter_labels[key], row, column)
            self.filter_grid.addWidget(self.filters[key], row + 1, column)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_filters(6 if event.size().width() >= 1000 else 3)

    def refresh(self):
        if self.job.busy:
            return
        self.state.setText("Đang đọc hồ sơ đánh giá, phiên bản và lịch sử…")
        try:
            self.job.start("verification", {}, self.window.config.values)
        except (OSError, RuntimeError) as error:
            self.state.setText(str(error))

    def loaded(self, catalog):
        self.catalog = catalog
        self.cache.clear()
        options = [*catalog["blocks"], *catalog["sessions"], *catalog["attempts"]]
        for key, _ in FILTERS:
            values = sorted({row.get(key) or "" for row in options})
            populate(self.filters[key], [("Tất cả", None)] + [(self.filter_name(key, v), v) for v in values])
        if self.pending_result:
            result, self.pending_result = self.pending_result, None
            self.select_result(result)
        self.export.setEnabled(True)
        self.filter_changed()

    def select_result(self, result):
        if self.catalog is None:
            self.pending_result = result
            return
        for key in ("sport", "exercise"):
            field = self.filters[key]
            field.blockSignals(True)
            field.setCurrentIndex(max(0, field.findData(result.get(key))))
            field.blockSignals(False)
        self.tabs.setCurrentIndex(3)
        self.filter_changed()

    def filter_name(self, key, value):
        if not value:
            return "Chưa ghi phiên bản"
        if key == "sport":
            return sport_name(value, self.window.locale)
        if key == "exercise":
            return exercise_name(value, self.window.locale)
        return value if len(value) < 44 else f"{value[:20]}…{value[-10:]}"

    def clear_filters(self):
        for field in self.filters.values():
            field.blockSignals(True)
            field.setCurrentIndex(0)
            field.blockSignals(False)
        self.filter_changed()

    def current_filters(self):
        return {key: field.currentData() for key, field in self.filters.items()}

    def visible(self):
        filters = self.current_filters()
        return [[row for row in self.catalog[key] if matches(row, filters)] for key in ("blocks", "sessions", "attempts")]

    def filter_changed(self):
        if self.catalog is None:
            return
        blocks, sessions, attempts = self.visible()
        self.state.setText(f"{len(blocks)} nhóm bằng chứng  ·  {len(sessions)} phiên đã lưu  ·  {len(attempts)} lượt lỗi")
        self.render_selected()

    def render_selected(self):
        index = self.tabs.currentIndex()
        if index < 0:
            return
        view = QWidget()
        body = QVBoxLayout(view)
        body.setContentsMargins(12, 12, 12, 12)
        body.setSpacing(12)
        if self.catalog is None:
            body.addWidget(label("Dữ liệu kiểm định sẽ hiển thị sau khi đọc các tệp nguồn.", "muted", True))
        else:
            blocks, sessions, attempts = self.visible()
            render = (self.overview, self.athletics, self.badminton, self.quality, self.performance, self.sources)
            render[index](body, blocks, sessions, attempts)
        body.addStretch()
        area = self.tab_areas[index]
        vertical = area.verticalScrollBar().value()
        old = area.takeWidget()
        area.setWidget(view)
        area.verticalScrollBar().setValue(vertical)
        if old:
            old.deleteLater()

    def open_source(self, path):
        if not path:
            self.window.status("Chưa có nguồn cho mục này.")
            return
        source = Path(path)
        if not source.exists():
            self.window.status(f"Không tìm thấy nguồn · {source}")
            return
        try:
            if source.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                ImageViewer([ImageItem(source.name, source)], parent=self).exec_()
            elif source.suffix.lower() in (".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".log"):
                SourceDialog(source, self).exec_()
            elif source.is_dir() or source.suffix.lower() in (".html", ".pdf", ".db"):
                if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(source))):
                    self.window.status(f"Windows chưa có ứng dụng mở nguồn · {source}")
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(source.parent)))
        except OSError as error:
            self.window.status(str(error))

    def show_table(self, layout, headers, rows, paths=None, height=180):
        if not rows:
            layout.addWidget(label("Chưa có dữ liệu phù hợp.", "muted"))
            return None
        grid = table(headers, height)
        grid.setMaximumHeight(max(height, min(420, 40 + len(rows) * 35)))
        fill_table(grid, rows, paths)
        grid.horizontalHeader().setStretchLastSection(True)
        if paths:
            grid.cellDoubleClicked.connect(lambda *_: self.open_source(selected(grid)))
        layout.addWidget(grid)
        return grid

    def stats(self, layout, values, columns=4):
        grid = QGridLayout()
        grid.setSpacing(9)
        for index, (name, value) in enumerate(values):
            panel, items = card()
            items.addWidget(label(name, "muted", True))
            items.addWidget(label(value_text(value), "metric", True))
            grid.addWidget(panel, index // columns, index % columns)
            grid.setColumnStretch(index % columns, 1)
        layout.addLayout(grid)

    def provenance(self, layout, item, heading=None):
        panel, contents = card(heading or item["title"])
        layout.addWidget(panel)
        location = "  ·  ".join(f"{label_} {item.get(key) or 'Chưa ghi nhận'}"
                               for label_, key in (("Bộ dữ liệu", "dataset"), ("Mô hình", "model"),
                                                   ("Cấu hình", "config"), ("Ngày đánh giá", "date")))
        contents.addWidget(label(location, "muted", True))
        for key in ("method", "conditions", "limits"):
            if item.get(key):
                contents.addWidget(label(item[key], "warning" if key == "limits" else "muted", True))
        contents.addWidget(label(item["source"], "muted", True))
        actions = QHBoxLayout()
        actions.addWidget(button("Xem nguồn dữ liệu", lambda _, p=item["source"]: self.open_source(p)))
        if item.get("document"):
            actions.addWidget(button("Mở báo cáo gốc", lambda _, p=item["document"]: self.open_source(p)))
        if item.get("method_source"):
            actions.addWidget(button("Mở tài liệu phương pháp", lambda _, p=item["method_source"]: self.open_source(p)))
        actions.addStretch()
        contents.addLayout(actions)
        return contents

    def chart(self, layout, kind, payload, title):
        ids = tuple(row.get("uid", "") for row in payload) if isinstance(payload, list) and payload and "uid" in payload[0] else None
        key = (kind, title, ids)
        if key not in self.cache:
            if len(self.cache) >= 12:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = QImage.fromData(render_chart(kind, payload), "PNG")
        image = self.cache[key]
        preview = MediaSurface("Chưa có biểu đồ")
        preview.setMinimumHeight(275 if kind in ("quality", "scores") else 175)
        preview.setMaximumHeight(490 if kind in ("quality", "scores") else 260)
        preview.put(image)
        open_view = lambda: ImageViewer([ImageItem(title, image=image)], parent=self).exec_()
        preview.activated.connect(open_view)
        layout.addWidget(preview)
        layout.addWidget(button("Mở biểu đồ lớn…", open_view), alignment=Qt.AlignLeft)

    def metric_rows(self, layout, metrics):
        self.show_table(layout, ["Chỉ số", "Giá trị", "Đơn vị", "Số mẫu"],
                        [[m["name"], value_text(m["value"], 2 if m["unit"] == "điểm" else 3), m["unit"], m["n"]]
                         for m in metrics])

    def overview(self, layout, blocks, sessions, attempts):
        versions = self.catalog["versions"]
        timings = [r["processing_s"] for r in sessions if r["processing_s"] is not None]
        scores = [r for r in sessions if r["status"] == "SCORED"]
        measured = sum(any(r[k] is not None for k in ("joint_mean", "tracked_pct", "proxy", "feature_mean")) for r in scores)
        current_models = set(versions.get("registered_models") or [])
        if versions.get("badminton_model"):
            current_models.add(f"Badminton3D {versions['badminton_model']}")
        evidence = any(m["value"] is not None for block in blocks for m in block["metrics"])
        self.stats(layout, [("Môn hỗ trợ", len(SPORTS)), ("Bài tập hỗ trợ", len(EXERCISES)),
                            ("Engine", 2), ("Phiên bản mô hình đã ghi nhận", len(current_models)),
                            ("Phiên phân tích đã lưu", len(sessions)), ("Phiên đã chấm có chỉ báo chất lượng", measured),
                            ("Xử lý trung bình (giây)", mean_available(timings)),
                            ("Trạng thái kiểm định", "Có bằng chứng" if evidence else "Chưa đánh giá")])
        comparison = self.catalog["comparison"]
        if self.current_filters()["sport"] in (None, "athletics"):
            layout.addWidget(label(comparison["text"], "warning", True))
            for reason in comparison["reasons"]:
                layout.addWidget(label(reason, "muted", True))
        panel, contents = card("Mô hình và cấu hình đang vận hành")
        layout.addWidget(panel)
        entries = []
        for k, state in self.window.health.items():
            entries.append([exercise_name(k), state["model"], state["version"], state["device"],
                            "Sẵn sàng" if state["ready"] else "Thiếu tài nguyên"])
        self.show_table(contents, ["Bài tập", "Pipeline", "Phiên bản", "Thiết bị", "Trạng thái"], entries, height=145)
        ref = versions["references"]
        info = ((f"RTMPose-M · {versions.get('pose_backend') or MISSING} · {versions.get('sprint_pose_path') or MISSING}"),
                (f"YOLO · ByteTrack {versions.get('tracker') or MISSING} · {versions.get('yolo_path') or MISSING}"),
                (f"LightGBM {versions.get('sprint_model') or MISSING} · HSMM · cấu hình Sprint {versions.get('sprint_config_path') or MISSING}"),
                (f"MediaPipe Pose Landmarker · Badminton3D {versions.get('badminton_model') or MISSING}"),
                (f"Chuẩn Ready {(ref.get('ready') or {}).get('sha') or MISSING}"),
                (f"Chuẩn Serve {(ref.get('serve') or {}).get('sha') or MISSING}"))
        for line in info:
            contents.addWidget(label(line, "muted", True))
        if any(r["score"] is not None for r in sessions):
            self.chart(layout, "sessions", sessions, "Điểm kỹ thuật của các phiên Desktop")
        layout.addWidget(label("Đối chiếu kiểm định nằm ở hai tab theo môn. Chất lượng dữ liệu và hiệu suất dùng lịch sử Desktop.", "muted", True))

    def athletics(self, layout, blocks, sessions, attempts):
        layout.addWidget(label(REVIEW_NOTICE, "warning", True))
        layout.addWidget(label(self.catalog["comparison"]["text"], "warning", True))
        items = [item for item in blocks if item["sport"] == "athletics"]
        if not items:
            layout.addWidget(label("Chưa tìm thấy bằng chứng Điền kinh phù hợp với bộ lọc.", "muted", True))
        for item in items:
            content = self.provenance(layout, item)
            if item.get("phases"):
                phase = next((p for p in item["phases"] if p["id"] == self.phase), item["phases"][-1])
                choices = combo([(p["label"], p["id"]) for p in item["phases"]])
                choices.setCurrentIndex(max(0, choices.findData(phase["id"])))
                choices.currentIndexChanged.connect(lambda _, c=choices: self.choose_phase(c.currentData()))
                summary = [[p["label"], f"{p['n']}/{p['total']}",
                            *[value_text(m["value"], 2 if m["unit"] == "điểm" else 3) for m in p["values"]]]
                           for p in item["phases"]]
                self.show_table(content, ["Pha", "Cặp HLV/clip", "MAE", "RMSE", "Bias", "Pearson",
                                          "Spearman", "ICC(A,1)", "Trong ±10 (%)"], summary, height=180)
                content.addWidget(choices, alignment=Qt.AlignLeft)
                self.chart(content, "scores", {"phase": phase, "phases": item["phases"]},
                           f"{phase['label']} · AI và HLV · {item['dataset']}")
                if phase["loa"]:
                    content.addWidget(label(f"Giới hạn đồng thuận Bland–Altman {value_text(phase['loa'])} điểm", "muted"))
                self.show_table(content, ["Video", "HLV A", "HLV B", "Trung bình HLV", "AI", "Sai lệch"],
                                [[row[k] if k == "code" else value_text(row[k]) if row[k] is not None else None
                                  for k in ("code", "a", "b", "coach", "ai", "delta")] for row in phase["rows"]])
            else:
                self.metric_rows(content, item["metrics"])
                if item.get("headers"):
                    self.show_table(content, item["headers"], [[value_text(x) if isinstance(x, float) else x for x in r]
                                                               for r in item["rows"]])

    def choose_phase(self, phase):
        self.phase = phase
        self.render_selected()

    def badminton(self, layout, blocks, sessions, attempts):
        layout.addWidget(label(NO_BADMINTON_TRUTH, "warning", True))
        entries = [item for item in blocks if item["sport"] == "badminton"]
        if not entries:
            layout.addWidget(label("Chưa tìm thấy bằng chứng Cầu lông phù hợp với bộ lọc.", "muted", True))
        for item in entries:
            title = f"{exercise_name(item['exercise'])} · {item['title']}"
            content = self.provenance(layout, item, title)
            self.metric_rows(content, item["metrics"])
            reference = item.get("reference")
            if reference:
                content.addWidget(label(f"Nguồn chuẩn · {', '.join(reference['videos']) or MISSING}  ·  {reference['date'] or MISSING}",
                                        "muted", True))
                content.addWidget(button("Mở chuẩn tham chiếu", lambda _, source=reference["source"]: self.open_source(source)),
                                  alignment=Qt.AlignLeft)
            if item.get("chart_rows"):
                self.chart(content, "badminton", item["chart_rows"], title)
            self.show_table(content, item["headers"], [[value_text(x) if isinstance(x, float) else x for x in row]
                                                        for row in item["rows"]], item.get("paths"))
            if item.get("images"):
                assets = [ImageItem(Path(p).stem, Path(p)) for p in item["images"]]
                content.addWidget(button("Xem biểu đồ từ báo cáo gốc…", lambda _, images=assets: ImageViewer(images, parent=self).exec_()),
                                  alignment=Qt.AlignLeft)

    def quality(self, layout, blocks, sessions, attempts):
        layout.addWidget(label("Độ phủ khớp, đặc trưng và Pose Reliability Proxy là chỉ báo chất lượng dữ liệu. "
                               "Các cột trống thể hiện số đo chưa có trong phiên.", "muted", True))
        self.stats(layout, [("Phiên theo bộ lọc", len(sessions)), ("Thiếu dữ liệu", sum(r["status"] in DATA_LIMITED for r in sessions)),
                            ("Phiên có độ phủ khớp", sum(r["joint_mean"] is not None for r in sessions)),
                            ("Phiên có proxy", sum(r["proxy"] is not None for r in sessions))])
        if sessions:
            self.chart(layout, "quality", sessions, "Chất lượng theo phiên và theo khớp")
        fields = (("fps", "FPS"), ("resolution", "Độ phân giải"), ("tracked_pct", "Frame bắt người (%)"),
                  ("legacy_valid_pct", "Hợp lệ theo chuẩn cũ (%)"), ("joint_mean", "Khớp hợp lệ (%)"),
                  ("feature_mean", "Đặc trưng hợp lệ (%)"), ("proxy", "Proxy (0–1)"), ("interpolated_pct", "Nội suy khớp–frame (%)"),
                  ("substituted_pct", "Dùng đặc trưng thay thế (%)"), ("yaw", "Góc quay (°)"),
                  ("shake", "Rung RMS (% rộng khung)"), ("subject_height", "Cao người (% khung)"), ("bone_cv", "CV chiều dài xương (%)"))
        self.show_table(layout, ["Phiên", "Bài tập", "Trạng thái", *[name for _, name in fields]],
                        [[r["uid"][:9], exercise_name(r["exercise"]), STATUS.get(r["status"], r["status"]),
                          *[value_text(r[key]) if r[key] is not None else None for key, _ in fields]] for r in sessions],
                        [r["source"] for r in sessions])
        warnings = Counter(w for r in sessions for w in r["alerts"])
        if warnings:
            panel, box = card("Phân bố cảnh báo đã ghi nhận")
            layout.addWidget(panel)
            self.show_table(box, ["Cảnh báo từ phiên phân tích", "Số phiên"], list(warnings.most_common()))

    def performance(self, layout, blocks, sessions, attempts):
        success = sum(r["status"] == "SCORED" for r in sessions)
        incomplete = sum(r["status"] in DATA_LIMITED for r in sessions)
        failed_saved = sum(r["status"] in FAILED for r in sessions)
        times = [r["processing_s"] for r in sessions if r["processing_s"] is not None]
        self.stats(layout, [("Phiên đã lưu", len(sessions)), ("Đã chấm", success), ("Thiếu dữ liệu", incomplete),
                            ("Phiên lưu có trạng thái lỗi", failed_saved), ("Lượt lỗi ghi nhận từ V1.1", len(attempts)),
                            ("Xử lý trung bình (giây)", mean_available(times)),
                            ("Xử lý trung vị (giây)", median(times) if times else None)])
        layout.addWidget(label("Thời gian lấy từ báo cáo phiên. Tỷ số xử lý/video chỉ tính khi có đủ hai thời lượng. "
                               "Nhật ký lỗi V1.1 ghi theo lượt chạy worker phân tích, tách khỏi số phiên lưu.", "muted", True))
        if times:
            self.chart(layout, "performance", sessions, "Thời gian xử lý và thời lượng video")
        self.show_table(layout, ["Phiên", "Bài tập", "Trạng thái", "Xử lý (s)", "Video (s)", "Xử lý / video", "Thiết bị", "Mô hình"],
                        [[r["uid"][:9], exercise_name(r["exercise"]), STATUS.get(r["status"], r["status"]),
                          *[value_text(r[key]) if r[key] is not None else None for key in
                            ("processing_s", "video_s", "processing_ratio", "device", "model")]] for r in sessions],
                        [r["source"] for r in sessions])
        if attempts:
            self.show_table(layout, ["Thời điểm", "Bài tập", "Công đoạn", "Lỗi"],
                            [[r["date"], exercise_name(r["exercise"]), r["mode"], r["reason"]] for r in attempts],
                            [r["source"] for r in attempts])

    def sources(self, layout, blocks, sessions, attempts):
        comparison = self.catalog["comparison"]
        if self.current_filters()["sport"] in (None, "athletics"):
            layout.addWidget(label(comparison["text"], "warning", True))
            for reason in comparison["reasons"]:
                layout.addWidget(label(reason, "muted", True))
        versions = self.catalog["versions"]
        items = [
            ("Cấu hình Sprint đang dùng", versions["sprint_config_path"], versions["sprint_config"]),
            ("Cấu hình Sprint trong báo cáo", next((b.get("document") for b in blocks if b.get("config_sha256")), None), versions["evaluated_config"]),
            ("Checkpoint RTMPose đang dùng", versions["sprint_pose_path"], versions["sprint_pose"]),
            ("Checkpoint YOLO đang dùng", versions["yolo_path"], versions["yolo_sha"]),
            ("Checkpoint phân pha", versions["phase_path"], versions["phase_sha"]),
            ("Registry phân pha", versions["registry"], versions["sprint_model"]),
            ("Badminton3D", versions["badminton_source"], versions["badminton_model"]),
            *((f"Chuẩn {exercise_name(k)}", v["source"], v["sha"]) for k, v in versions["references"].items()),
        ]
        labels = [[name, path or MISSING, sha or "Chưa ghi nhận"] for name, path, sha in items]
        self.show_table(layout, ["Tài nguyên", "File nguồn", "Phiên bản hoặc SHA-256"], labels,
                        [p for _, p, _ in items], height=240)
        for item in blocks:
            self.provenance(layout, item, f"{item['title']} · {exercise_name(item['exercise'])}")
        layout.addWidget(label("Điểm HLV/học viên trong Cầu lông được phân theo vai trò và nguồn tham chiếu. "
                               "Kết quả độ phủ, proxy và điểm kỹ thuật không được dùng để tính accuracy.", "muted", True))
        for warning in self.catalog["warnings"]:
            layout.addWidget(label(warning, "warning", True))

    def export_report(self):
        blocks, sessions, attempts = self.visible()
        target, _ = QFileDialog.getSaveFileName(self, "Xuất báo cáo kiểm định", str(self.window.db.storage / "AI-Verification.html"),
                                                "Báo cáo HTML (*.html)")
        if not target:
            return
        if not target.lower().endswith(".html"):
            target += ".html"
        active = [f"{name} {self.filter_name(k, v)}" for k, name in FILTERS if (v := self.filters[k].currentData()) is not None]
        payload = {"blocks": blocks, "sessions": sessions, "attempts": attempts, "filters": " · ".join(active) or "Tất cả bằng chứng",
                   "comparison": self.catalog["comparison"], "versions": self.catalog["versions"],
                   "warnings": self.catalog["warnings"], "phase": self.phase}
        self.window.export_verification(target, payload)

