from collections import Counter
import csv
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QCheckBox, QHBoxLayout, QPlainTextEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget

from ...core.result_schema import artifact_path, dumps, error_count
from ...core.sport_registry import STATUS, exercise_name, sport_name
from ...services.report_service import display, phase_name
from ..widgets.common import button, card, combo, fill_table, label, page, scroll, selected, table, translate
from ..widgets.image_viewer import ImageItem, ImageViewer
from ..widgets.layout import adjustable_splitter
from ..widgets.plot import Plot
from ..widgets.timeline import Timeline
from ..widgets.video import VideoPlayer, VideoSurface


class ResultPage(QWidget):
    def __init__(self, window, result, directory, student, persisted, workspace=None, on_report=None, on_edit=None):
        super().__init__()
        self.window, self.data, self.directory, self.student = window, result, Path(directory), student
        self.persisted = persisted
        self.workspace = workspace
        self.setObjectName("resultPage")
        widget, layout = page()
        summary, info = card()
        self.summary = summary
        info.setContentsMargins(14, 8, 14, 8)
        info.setSpacing(5)
        row = QHBoxLayout()
        title = label(exercise_name(result["exercise"], window.locale), "section")
        row.addWidget(title)
        row.addStretch()
        self.save = button("Lưu vào lịch sử", self.save_result, True)
        self.save.setEnabled(not persisted)
        if persisted:
            self.save.setText("Đã lưu")
        row.addWidget(self.save)
        row.addWidget(button("Xuất kết quả", self.export))
        if workspace == "athletics" and self.asset("overlay"):
            row.addWidget(button("Lưu video phân tích", self.export_sprint_video))
        row.addWidget(button("Quay lại", window.back))
        if on_edit:
            row.addWidget(button("Sửa pha", on_edit))
        if on_report:
            row.addWidget(button("Báo cáo & Lưu", on_report, True))
        info.addLayout(row)
        highlights = QHBoxLayout()
        quality = result["quality"]
        status = STATUS.get(result["status"], result["status"])
        parts = [("Điểm tổng", f"{display(result['overall_score'])} / 100" if result["overall_score"] is not None else "—"),
                 ("Xếp loại", result["grade"] or status),
                 ("Đoạn / lần đã chấm" if result["repetitions"] else "Pha tính điểm",
                  sum(r.get("score") is not None for r in result["repetitions"] or
                      [p for p in result["phases"] if p.get("weight") != 0])),
                 ("Lỗi kỹ thuật", error_count(result)), ("Thời gian xử lý", f"{display(result['processing_time_s'])} s"),
                 ("Chất lượng dữ liệu", status)]
        for name, value in parts:
            stack = QVBoxLayout()
            stack.addWidget(label(str(value), "metric", True))
            stack.addWidget(label(name, "muted", True))
            highlights.addLayout(stack, 1)
        info.addLayout(highlights)
        warning_count = f"  ·  {len(result['warnings'])} cảnh báo" if result["warnings"] else ""
        info.addWidget(label(f"{student['code']}  {student['name']}  ·  {sport_name(result['sport'], window.locale)}  ·  "
                             f"Quay {display(result['recorded_at'])}  ·  Chấm {result['scored_at']}{warning_count}", "muted", True))
        if result["exercise"] == "ready":
            info.addWidget(label(f"{len(quality.get('segmentation', {}).get('episodes', []))} đoạn ổn định  ·  "
                                 f"{display(quality.get('scored_seconds'))} s được chấm", "muted"))
        layout.addWidget(summary)

        video_box, video_layout = card("Video và timeline")
        self.player = VideoPlayer(window.config.values["play_speed"])
        self.player.layout().setSpacing(4)
        self.player.surface.setMinimumHeight(100)
        self.player.error.connect(window.status)
        self.timeline = Timeline()
        self.timeline.setFixedHeight(66)
        self.timeline.total = result["video_metadata"].get("frames") or 1
        self.timeline.seek.connect(self.player.seek)
        self.timeline.spans = self.make_spans()
        self.player.frame_changed.connect(self.timeline.show_frame)
        self.player.frame_changed.connect(self.on_frame)
        self.findings = result["findings"]
        self.auto_findings = {f["frame"]: f for f in self.findings
                              if f["frame"] is not None and f["status"] in ("technique_error", "warning")}
        self.player.pauses = sorted(self.auto_findings)
        self.timeline.markers = self.player.pauses
        self.inputs = combo([("Video gốc", "input"), ("Video overlay", "overlay")])
        self.inputs.setMinimumContentsLength(7)
        if not self.asset("overlay"):
            self.inputs.model().item(1).setEnabled(False)
        self.inputs.currentIndexChanged.connect(self.change_video)
        self.pause = QCheckBox(translate("Dừng tại lỗi"))
        self.pause.setChecked(window.config.values["auto_pause"])
        self.pause.toggled.connect(lambda enabled: setattr(self.player, "auto_pause", enabled))
        self.player.auto_pause = self.pause.isChecked()
        self.jump = combo([("Đến pha / đoạn…", None)] + [(name, a) for a, _, name, _ in self.timeline.spans if a is not None])
        self.jump.setMinimumContentsLength(7)
        self.jump.activated.connect(lambda: self.player.seek(self.jump.currentData()) if self.jump.currentData() is not None else None)
        tools = QHBoxLayout()
        for control in (self.inputs, self.pause, self.jump):
            tools.addWidget(control)
        tools.addStretch()
        self.expand = button("Mở rộng", self.toggle_expanded)
        tools.addWidget(self.expand)
        video_layout.addLayout(tools)
        if workspace == "athletics":
            opts = QHBoxLayout()
            self.stop_warnings = QCheckBox(translate("Dừng tại cảnh báo"))
            self.stop_warnings.toggled.connect(self.autopause_warnings)
            self.autopause_warnings(False)
            wait = QSpinBox()
            wait.setRange(0, 30)
            wait.setSpecialValueText(translate("Tiếp tục thủ công"))
            wait.setSuffix(" s")
            wait.valueChanged.connect(lambda n: setattr(self.player, "resume_delay", n or None))
            opts.addWidget(self.stop_warnings)
            opts.addWidget(label("Tự tiếp tục sau"))
            opts.addWidget(wait)
            opts.addWidget(button("Lỗi tiếp theo", self.next_error))
            opts.addStretch()
            video_layout.addLayout(opts)
        video_layout.addWidget(self.player, 1)
        self.player.layout().addWidget(self.timeline)
        video_layout.addWidget(label("Xám · Đoạn chưa chấm      Đỏ · Mốc lỗi      Vạch đứng · Vị trí phát", "muted", True))
        video_layout.addStretch()
        detail_box, detail_layout = card("Xem lại tiêu chí")
        self.detail_box = scroll(detail_box)
        self.detail_box.setMinimumWidth(255)
        self.active_finding = None
        self.picture_findings = [f for f in self.findings if artifact_path(self.directory, f.get("snapshot"))]
        self.detail = label("Chọn một tiêu chí bên dưới để xem giá trị và hướng dẫn.", "muted", True)
        self.snapshot = VideoSurface("Ảnh lỗi xuất hiện khi engine có ảnh xem lại")
        self.snapshot.setMinimumHeight(150)
        self.snapshot.setMaximumHeight(235)
        self.snapshot.activated.connect(self.open_snapshot)
        self.large_snapshot = button("Mở ảnh", self.open_snapshot)
        self.go_to_frame = button("Đến frame", self.jump_to_finding)
        self.next_snapshot = button("Ảnh sau", self.follow_snapshot)
        actions = QHBoxLayout()
        for action in (self.large_snapshot, self.go_to_frame, self.next_snapshot):
            action.setEnabled(False)
            actions.addWidget(action)
        self.next_snapshot.setEnabled(bool(self.picture_findings))
        detail_layout.addWidget(self.detail)
        detail_layout.addWidget(self.snapshot, 1)
        detail_layout.addLayout(actions)
        detail_layout.addStretch()
        self.review_columns = adjustable_splitter(Qt.Horizontal, window.db.storage, "result-columns",
                                                  (video_box, self.detail_box), [680, 350])

        self.tabs = QTabWidget()
        self.tabs.addTab(scroll(self.criteria_tab()), translate("Tiêu chí và lỗi"))
        self.tabs.addTab(scroll(self.scores_tab()), translate("Điểm chi tiết"))
        if workspace == "badminton":
            from ..widgets.workspace import ReportBrowser, image_panel
            self.tabs.addTab(scroll(image_panel(self.asset("dashboard"), "Dashboard phân tích video")), translate("Dashboard phân tích video"))
            self.tabs.addTab(scroll(image_panel(self.asset("angles_timeline"), "Góc theo thời gian")), translate("Góc theo thời gian"))
            self.tabs.addTab(scroll(self.quality_tab()), translate("Chất lượng dữ liệu"))
            browser = ReportBrowser(self.directory)
            browser.load(self.asset("report_html") or self.directory / "report.html")
            self.tabs.addTab(browser, translate("Báo cáo đầy đủ"))
        else:
            self.tabs.addTab(scroll(self.quality_tab()), translate("Chất lượng và độ tin cậy"))
        self.tabs.setMinimumHeight(96)
        self.result_panes = adjustable_splitter(Qt.Vertical, window.db.storage, "result-rows",
                                               (self.review_columns, self.tabs), [440, 320])
        self.result_panes.setStretchFactor(0, 2)
        self.result_panes.setStretchFactor(1, 1)
        layout.addWidget(self.result_panes, 1)
        host = QVBoxLayout(self)
        host.setContentsMargins(0, 0, 0, 0)
        host.addWidget(widget)
        self.change_video()
        self.resize_video_surface()

    def asset(self, key):
        return artifact_path(self.directory, self.data["artifacts"].get(key))

    def autopause_warnings(self, included):
        eligible = [f for f in self.findings if f["frame"] is not None and
                    (f["status"] == "technique_error" and f["severity"] != "Cảnh báo"
                     or included and f["status"] in ("technique_error", "warning"))]
        eligible.sort(key=lambda f: f["severity"] == "Cảnh báo" or f["status"] == "warning", reverse=True)
        self.auto_findings = {f["frame"]: f for f in eligible}
        self.player.pauses = sorted(self.auto_findings)
        self.timeline.markers = self.player.pauses
        self.timeline.update()

    def next_error(self):
        frames = self.player.pauses
        if frames:
            self.player.seek(next((frame for frame in frames if frame > self.player.frame), frames[0]))

    def change_video(self):
        self.player.load(self.asset(self.inputs.currentData()), keep_frame=True)

    def toggle_expanded(self):
        expanded = not self.detail_box.isHidden()
        self.detail_box.setVisible(not expanded)
        self.tabs.setVisible(not expanded)
        self.summary.setVisible(not expanded)
        self.expand.setText(translate("Bố cục thường" if expanded else "Mở rộng"))
        self.resize_video_surface()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "result_panes"):
            self.resize_video_surface()

    def resize_video_surface(self):
        if self.player.fullscreen.dialog is None:
            limit = max(180, self.height() - 248) if self.detail_box.isHidden() else max(125, min(310, self.height() - 430))
            self.player.surface.setMaximumHeight(limit)

    def open_snapshot(self):
        if self.active_finding not in self.picture_findings:
            return
        items = [ImageItem(f"{f['name']} · {phase_name(f['phase'])} · frame {display(f['frame'])}",
                           artifact_path(self.directory, f["snapshot"])) for f in self.picture_findings]
        ImageViewer(items, self.picture_findings.index(self.active_finding), self).exec_()

    def follow_snapshot(self):
        if self.picture_findings:
            next_index = self.picture_findings.index(self.active_finding) + 1 if self.active_finding in self.picture_findings else 0
            self.show_finding(self.picture_findings[next_index % len(self.picture_findings)])

    def jump_to_finding(self):
        if self.active_finding and self.active_finding["frame"] is not None:
            self.player.seek(self.active_finding["frame"])

    def on_frame(self, frame):
        if self.player.timer.isActive() and self.player.auto_pause and frame in self.auto_findings:
            self.show_finding(self.auto_findings[frame], jump=False)

    def make_spans(self):
        spans = []
        result = self.data
        rows = result["phases"] or result["repetitions"]
        for row in rows:
            bounds = row.get("frames")
            if bounds:
                name = phase_name(row["phase"]) if row.get("phase") else f"Đoạn {row.get('id')}"
                if row.get("repetition") is not None:
                    name = f"Lần {row['repetition']} · {name}"
                has_score = row.get("score") is not None
                spans.append((*bounds, name if has_score else f"{name} · Không chấm", has_score))
        cursor = 0
        gaps = []
        for start, end, _, _ in sorted(spans):
            if cursor < start:
                gaps.append((cursor, start - 1, f"Không chấm · frame {cursor}–{start - 1}", False))
            cursor = max(cursor, end + 1)
        total = result["video_metadata"].get("frames") or 0
        if cursor < total:
            gaps.append((cursor, total - 1, f"Không chấm · frame {cursor}–{total - 1}", False))
        return sorted(spans + gaps)

    def criteria_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        filters = QHBoxLayout()
        phases = dict.fromkeys(f["phase"] for f in self.findings if f["phase"] is not None)
        units = dict.fromkeys(f["repetition"] for f in self.findings if f["repetition"] is not None)
        features = {f["code"]: f["name"] for f in self.findings}
        self.by_phase = combo([("Tất cả pha", None)] + [(phase_name(p), p) for p in phases])
        self.by_rep = combo([("Tất cả đoạn/lần", None)] + [(f"Đoạn/lần {i}", i) for i in units])
        self.by_feature = combo([("Tất cả tiêu chí", None)] + [(name, code) for code, name in features.items()])
        self.by_status = combo([("Tất cả trạng thái", None), ("Tổng hợp lỗi", "aggregate")] +
                              [(STATUS.get(k, k), k) for k in dict.fromkeys(f["status"] for f in self.findings)])
        for item in (self.by_phase, self.by_rep, self.by_feature, self.by_status):
            item.currentIndexChanged.connect(self.filter_rows)
            filters.addWidget(item)
        layout.addLayout(filters)
        self.criteria = table(["Pha", "Lần", "Tiêu chí", "Đo được", "Tham chiếu", "Đơn vị", "Độ lệch",
                               "Điểm", "Trạng thái", "Mức độ"], 245)
        self.criteria.setColumnWidth(2, 180)
        self.criteria.itemSelectionChanged.connect(self.finding_selected)
        self.criteria.cellClicked.connect(lambda *_: self.finding_selected())
        layout.addWidget(self.criteria)
        self.filter_rows()
        return widget

    def filter_rows(self):
        phase, rep, feature, status = (w.currentData() for w in (self.by_phase, self.by_rep, self.by_feature, self.by_status))
        shown = []
        for f in self.findings:
            if ((phase is not None and f["phase"] != phase) or (rep is not None and f["repetition"] != rep)
                    or (feature is not None and f["code"] != feature)):
                continue
            if status == "aggregate" and not f["aggregate"]:
                continue
            if status not in (None, "aggregate") and f["status"] != status:
                continue
            shown.append(f)
        ids = list(range(len(shown)))
        self.shown = shown
        fill_table(self.criteria, [(phase_name(f["phase"]), display(f["repetition"]), f["name"], display(f["value"]),
                                    display(f["reference"]), f["unit"] or "", display(f["deviation"]), display(f["score"]),
                                    STATUS.get(f["status"], f["status"]) + (" · Tổng hợp" if f["aggregate"] else ""),
                                    display(f["severity"])) for f in shown], ids)

    def finding_selected(self):
        index = selected(self.criteria)
        if index is not None:
            self.show_finding(self.shown[index])

    def show_finding(self, finding, jump=True):
        self.active_finding = finding
        frame = finding["frame"]
        if jump:
            if frame is None:
                spans = self.data["phases"] if finding["phase"] else self.data["repetitions"]
                related = next((row.get("frames") for row in spans if
                                (not finding["phase"] or row.get("phase") == finding["phase"]) and
                                (finding["repetition"] is None or finding["repetition"] == row.get("repetition", row.get("id")))
                                and row.get("frames")), None)
                if related:
                    frame = related[0]
            if frame is not None:
                self.player.seek(int(frame))
            else:
                self.player.pause()
        reference = display(finding["reference"])
        description = [finding["name"], STATUS.get(finding["status"], finding["status"]),
                       f"Đo được {display(finding['value'])} {finding['unit'] or ''} · Chuẩn {reference}",
                       f"Độ lệch {display(finding['deviation'])} · Độ tin cậy {display(finding['confidence'])}"]
        if finding["frame"] is not None:
            description.insert(2, f"Frame {finding['frame']} · {finding['frame'] / self.player.fps:.2f} s")
        if finding["points_affected"] is not None:
            description.append(f"Điểm ảnh hưởng theo engine  {display(finding['points_affected'])}")
        if finding["advice"]:
            description.append(finding["advice"])
        if finding["representative"] and finding["frame"] is not None:
            description.append(f"Frame {finding['frame']} đại diện để xem lại số đo tổng hợp.")
        self.detail.setText("\n".join(description))
        limits = finding["reference"] or {}
        bounds = (limits["min"], limits["max"]) if limits.get("min") is not None and limits.get("max") is not None else None
        self.comparison.show_data([(finding["name"], [(finding["unit"] or "Số đo", finding["value"])])], "bar", limits=bounds)
        snapshot = artifact_path(self.directory, finding["snapshot"])
        image = QImage(str(snapshot)) if snapshot else QImage()
        self.snapshot.reset()
        self.large_snapshot.setEnabled(not image.isNull())
        self.go_to_frame.setEnabled(finding["frame"] is not None)
        if image.isNull():
            self.snapshot.empty("Chưa có ảnh cho tiêu chí này")
        else:
            self.snapshot.put(image)

    def scores_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        rows = self.data["phases"] or self.data["repetitions"]
        view = table(["Pha / đoạn", "Lần", "Điểm", "Điểm trước giới hạn / trừ",
                      "Trọng số", "Trạng thái", "Ghi chú"], 175)
        fill_table(view, [(phase_name(r["phase"]) if r.get("phase") else r.get("id"), r.get("repetition"),
                           display(r.get("score")), display(r.get("raw_score")),
                           f"{r['weight']:.0%}" if r.get("weight") is not None else "—",
                           STATUS.get(r.get("status"), "Đã chấm" if r.get("score") is not None else "Không đủ dữ liệu"),
                           r.get("note") or r.get("reason")) for r in rows],
                   [row.get("frames", [None])[0] if row.get("frames") else None for row in rows])
        view.cellClicked.connect(lambda *_: self.player.seek(selected(view)) if selected(view) is not None else None)
        layout.addWidget(view)
        if self.data["exercise"] == "serve":
            units = table(["Lần phát", "Điểm", "Điểm gốc", "Giới hạn", "Điểm trừ", "Thời gian chấm"], 115)
            fill_table(units, [(row["id"], display(row.get("score")), display(row.get("raw_score")),
                                display(row.get("capped_to")),
                                display(row.get("penalty")),
                                f"{display(row.get('duration_s'))} s") for row in self.data["repetitions"]],
                       [r["frames"][0] for r in self.data["repetitions"]])
            units.cellClicked.connect(lambda *_: self.player.seek(selected(units)) if selected(units) is not None else None)
            layout.addWidget(units)
        plot = Plot()
        plot.show_data([("Điểm", [(phase_name(r.get("phase")) if r.get("phase") else r.get("id"), r["score"]) for r in rows])],
                       "bar", ceiling=100)
        layout.addWidget(plot)
        return widget

    def quality_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        for alert in dict.fromkeys(self.data["warnings"]):
            layout.addWidget(label("• " + alert, "warning", True))
        quality = self.data["quality"]
        from ...services.verification_sessions import result_quality_notes

        for text in result_quality_notes(self.data):
            layout.addWidget(label(text, "muted", True))
        if not self.workspace:
            layout.addWidget(button("Mở Kiểm định AI", lambda: self.window.open_verification(self.data)))
        images = [ImageItem(key.replace("_", " ").capitalize(), self.asset(key))
                  for key in ("dashboard", "quality", "angles_timeline") if self.asset(key)]
        if images:
            layout.addWidget(button("Xem hình ảnh báo cáo", lambda: ImageViewer(images, parent=self).exec_()))
        cover = quality.get("feature_valid_pct", {})
        if cover:
            layout.addWidget(label("Tỷ lệ đặc trưng có dữ liệu hợp lệ (%)", "section"))
            plot = Plot()
            plot.show_data([("Độ phủ", list(cover.items()))], "bar", ceiling=100)
            layout.addWidget(plot)
        layout.addWidget(label("Số đo của tiêu chí đang chọn và khoảng tham chiếu", "section"))
        self.comparison = Plot(123)
        layout.addWidget(self.comparison)
        has_aggregates = any(f["aggregate"] for f in self.findings)
        severity = Counter(f["severity"] or "Chưa gán mức độ" for f in self.findings
                           if f["status"] == "technique_error" and f["aggregate"] == has_aggregates)
        if severity:
            layout.addWidget(label("Lỗi kỹ thuật theo mức độ", "section"))
            graph = Plot()
            graph.show_data([("Lỗi", list(severity.items()))], "bar")
            layout.addWidget(graph)
        angle_path = self.asset("angles_csv")
        if angle_path:
            with angle_path.open(encoding="utf-8-sig", newline="") as stream:
                self.angles = list(csv.DictReader(stream))
            labels = {f["code"]: f["name"] for f in self.findings}
            if self.angles:
                columns = [c for c in self.angles[0] if c not in ("frame", "frame_idx", "phase", "state", "t_s", "time_s",
                                                                  "timestamp_s", "is_valid", "ankle_is_approx")
                           and not c.endswith("_rel")]
                self.angle_picker = combo([(labels.get(c, c), c) for c in columns])
                self.angle_plot = Plot(194)
                self.angle_picker.currentIndexChanged.connect(self.angle_series)
                layout.addWidget(label("Số đo theo thời gian · Dải xanh biểu thị khoảng chuẩn khi có thể áp dụng", "section", True))
                layout.addWidget(self.angle_picker)
                layout.addWidget(self.angle_plot)
                self.angle_series()
        raw_view = QPlainTextEdit()
        raw_view.setReadOnly(True)
        raw_view.setPlainText(dumps(quality, indent=2))
        raw_view.setMinimumHeight(145)
        layout.addWidget(label("Chi tiết chỉ báo pose và video", "section"))
        layout.addWidget(raw_view)
        return widget

    def angle_series(self):
        key = self.angle_picker.currentData()
        sample = self.angles[::max(1, len(self.angles) // 600)]
        series = []
        for row in sample:
            try:
                val = float(row.get(key) or "nan")
            except ValueError:
                val = None
            t = row.get("t_s") or row.get("time_s") or row.get("timestamp_s") or row.get("frame") or row.get("frame_idx")
            series.append((t, val))
        intervals = {(f["reference"].get("min"), f["reference"].get("max"))
                     for f in self.findings if f["code"] == key and f["reference"] and f["reference"].get("min") is not None}
        limits = next(iter(intervals)) if len(intervals) == 1 else None
        self.angle_plot.show_data([(self.angle_picker.currentText(), series)], limits=limits)

    def save_result(self):
        if self.window.persist(self.data["session_uid"]):
            self.persisted = True
            self.save.setText(translate("Đã lưu"))
            self.save.setEnabled(False)

    def export(self):
        self.window.choose_export(self.data, self.directory, self.student)

    def export_sprint_video(self):
        self.window.choose_export(self.data, self.directory, self.student, "MP4",
                                  {"pause_frames": list(self.player.pauses)})

    def hideEvent(self, event):
        self.player.pause()
        super().hideEvent(event)

