from html import escape
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QCheckBox, QFrame, QHeaderView, QHBoxLayout, QLabel, QSpinBox, QTreeWidget,
                             QTreeWidgetItem, QVBoxLayout, QWidget)

from ...core.result_schema import artifact_path
from ...core.sport_registry import PHASES, STATUS
from ...services.sprint_report import (finding_symbol, finding_values, phase_coverage, report_label, score_text,
                                       sprint_sections, summary_data)
from ..widgets.common import button, combo, label, translate
from ..widgets.image_viewer import ImageItem, ImageViewer
from ..widgets.layout import adjustable_splitter
from ..widgets.timeline import Timeline
from ..widgets.video import VideoPlayer
from .theme import sprint_palette


def score_tone(score):
    return "missing" if score is None else "good" if score >= 85 else "warn" if score >= 60 else "error"


class SprintResult(QWidget):
    def __init__(self, window, result, directory, student, persisted, on_report, on_edit=None):
        super().__init__()
        self.window, self.data, self.directory, self.student = window, result, Path(directory), student
        self.persisted = persisted
        self.sections = sprint_sections(result)
        self.entries = {key: rows for key, _, rows in self.sections}
        self.active = None
        self.paused_rows = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(9, 8, 9, 9)
        root.setSpacing(5)
        self.summary = QLabel(wordWrap=True)
        self.summary.setTextFormat(Qt.RichText)
        self.summary.setMaximumHeight(60)
        root.addWidget(self.summary)
        self.quality = label("", wrap=True)
        root.addWidget(self.quality)
        self.cards = QHBoxLayout()
        root.addLayout(self.cards)

        left = QWidget()
        playback = QVBoxLayout(left)
        playback.setContentsMargins(0, 0, 0, 0)
        playback.setSpacing(5)
        self.player = VideoPlayer(window.config.values["play_speed"], compact=True)
        self.player.surface.setMinimumHeight(124)
        self.player.error.connect(window.status)
        tools = self.player.view_tools.menu()
        tools.addSeparator()
        for key, caption in (("input", "Video gốc"), ("overlay", "Video overlay")):
            path = self.asset(key)
            action = tools.addAction(translate(caption), lambda _checked=False, video=path: self.player.load(video, keep_frame=True))
            action.setEnabled(bool(path))
        tools.addAction(translate("Xuất kết quả"), lambda: window.choose_export(result, self.directory, student))
        playback.addWidget(self.player, 1)
        self.timeline = Timeline()
        self.timeline.setMinimumHeight(0)
        self.timeline.setFixedHeight(14)
        self.timeline.sprint = True
        self.timeline.total = result["video_metadata"].get("frames") or 1
        self.timeline.spans = [(*row["frames"], PHASES[key], row.get("score") is not None)
                               for key, row, _ in self.sections if row.get("frames")]
        self.timeline.seek.connect(self.player.seek)
        self.player.frame_changed.connect(self.timeline.show_frame)
        self.player.frame_changed.connect(self.update_finding_at_frame)
        playback.addWidget(self.timeline)
        playback.addWidget(self.finding_card())
        playback.addLayout(self.playback_settings())

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self.filters = combo([("Tất cả", "all"), ("Cần xem lại", "review"), ("Lỗi kỹ thuật", "technique_error"),
                              ("Lỗi đo lường", "measurement_error"), ("Cảnh báo", "warning"), ("Đạt", "ok")])
        self.filters.currentIndexChanged.connect(self.refresh_tree)
        right_layout.addWidget(self.filters)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["", translate("Chỉ số"), translate("Giá trị / chuẩn"), translate("Lời khuyên")])
        self.tree.setUniformRowHeights(True)
        self.tree.header().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tree.setIndentation(13)
        self.tree.setColumnWidth(0, 49)
        self.tree.setColumnWidth(1, 127)
        self.tree.setColumnWidth(2, 97)
        self.tree.itemClicked.connect(self.select_item)
        self.tree.itemActivated.connect(self.select_item)
        right_layout.addWidget(self.tree, 1)
        root.addWidget(adjustable_splitter(Qt.Horizontal, window.db.storage, "sprint-reference-result", (left, right), [645, 425]), 1)

        footer = QHBoxLayout()
        save_video = button("Lưu video…", self.export_sprint_video)
        save_video.setEnabled(bool(self.asset("overlay")))
        footer.addWidget(save_video)
        if not self.persisted:
            self.save = button("Lưu vào lịch sử", self.save_result)
            footer.addWidget(self.save)
        footer.addStretch()
        footer.addWidget(button("← Sửa pha", on_edit) if on_edit else button("← Quay lại", window.back))
        footer.addWidget(button("Sang báo cáo →", on_report))
        root.addLayout(footer)
        self.refresh_language()
        self.player.load(self.asset("overlay") or self.asset("input"))
        self.rebuild_pauses()
        targets = self.review_targets()
        if targets:
            self.show_finding(*targets[0], jump=True)
        else:
            self.show_finding(None, 0)

    def asset(self, key):
        return artifact_path(self.directory, self.data["artifacts"].get(key))

    def finding_card(self):
        card = QFrame()
        card.setObjectName("sprintFindingCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(9, 6, 9, 6)
        layout.setSpacing(3)
        self.finding_title = QLabel()
        self.finding_title.setTextFormat(Qt.RichText)
        self.measure = label("", "warning", True)
        self.advice = label("", wrap=True)
        self.advice.setToolTip("")
        layout.addWidget(self.finding_title)
        layout.addWidget(self.measure)
        layout.addWidget(self.advice)
        row = QHBoxLayout()
        self.prev = button("◂", lambda: self.step_finding(-1))
        self.next = button("▸", lambda: self.step_finding(1))
        self.position = label("")
        self.open_image = button("Mở ảnh", self.open_snapshot)
        for item in (self.prev, self.position, self.next, self.open_image):
            row.addWidget(item)
        row.addStretch()
        row.addWidget(button("Tiếp tục", self.continue_video))
        row.addWidget(button("Pha cần xem tiếp ▸", self.next_phase))
        layout.addLayout(row)
        return card

    def playback_settings(self):
        bar = QHBoxLayout()
        self.auto = QCheckBox(translate("Tự động dừng tại lỗi"))
        self.auto.setChecked(self.window.config.values["auto_pause"])
        self.auto.toggled.connect(lambda enabled: setattr(self.player, "auto_pause", enabled))
        self.player.auto_pause = self.auto.isChecked()
        self.include_warn = QCheckBox(translate("Dừng cả cảnh báo"))
        self.include_warn.toggled.connect(self.rebuild_pauses)
        self.delay = QSpinBox()
        self.delay.setRange(0, 30)
        self.delay.setSpecialValueText(translate("chờ bấm"))
        self.delay.setSuffix(" s")
        self.delay.valueChanged.connect(lambda n: setattr(self.player, "resume_delay", n or None))
        for item in (self.auto, self.include_warn, label("Tự tiếp tục sau"), self.delay, label("Tốc độ"), self.player.speed):
            bar.addWidget(item)
        self.player.speed.show()
        bar.addStretch()
        return bar

    def refresh_language(self):
        lang = self.window.locale
        tr = lambda text: report_label(text, lang)
        description, reference, flags = summary_data(self.data, lang)
        details, _, source = description.rpartition(": ")
        mode, separator, source_path = source.partition(":")
        short_source = f"{mode} · {Path(source_path).name}" if separator else source
        concise = f"{details}: {short_source}" if details else description
        self.summary.setText(f"<b>{tr('Điểm tổng')} {score_text(self.data.get('overall_score'))}/100</b> · {escape(concise)}"
                             + (f"<br>{tr('Tham khảo (không tính vào điểm tổng)')}: {escape(reference)}" if reference else ""))
        self.summary.setToolTip(description)
        warnings = flags or self.data.get("warnings") or []
        self.quality.setText(f"⚠ {tr('Cảnh báo chất lượng dữ liệu')}: " + ", ".join(warnings) if warnings else "")
        self.quality.setToolTip("\n".join(self.data.get("warnings") or warnings))
        self.quality.setVisible(bool(warnings))
        while self.cards.count():
            self.cards.takeAt(0).widget().deleteLater()
        for key, phase, findings in self.sections:
            panel = QFrame()
            panel.setObjectName("sprintScoreCard")
            reference_only = phase.get("weight") == 0
            panel.setProperty("reference", "true" if reference_only else "false")
            layout = QVBoxLayout(panel)
            layout.setContentsMargins(9, 5, 9, 5)
            layout.setSpacing(1)
            layout.addWidget(QLabel(f"<b>{tr(PHASES[key])}</b>"))
            score = label(score_text(phase.get("score")))
            score.setObjectName("sprintScore")
            score.setProperty("tone", score_tone(phase.get("score")))
            layout.addWidget(score)
            weight = phase.get("weight")
            note = tr("Tham khảo (không tính vào điểm tổng)") if reference_only else (
                f"{translate('trọng số')} {weight:.2f}" if weight is not None else translate("Không đủ dữ liệu"))
            layout.addWidget(label(note, wrap=True))
            if reference_only and (coverage := phase_coverage(findings)):
                layout.addWidget(label(f"{translate('Điểm dựa trên')} {coverage} {translate('chỉ số đo được')}", wrap=True))
            layout.addStretch()
            self.cards.addWidget(panel, 1)
        self.refresh_tree()
        if self.active:
            self.show_finding(*self.active)

    def refresh_tree(self):
        if not hasattr(self, "tree"):
            return
        self.tree.clear()
        self.tree.setHeaderLabels(["", translate("Chỉ số"), translate("Giá trị / chuẩn"), translate("Lời khuyên")])
        mode = self.filters.currentData()
        colors = sprint_palette(self.window.current_theme)
        for key, phase, findings in self.sections:
            rows = [(index, row) for index, row in enumerate(findings) if self.matches(row, mode)]
            if mode != "all" and not rows:
                continue
            title = f"{report_label(PHASES[key], self.window.locale)} {score_text(phase.get('score'))}"
            if phase.get("weight") == 0:
                title += " (" + translate("Tham khảo") + ")"
            group = QTreeWidgetItem(self.tree, ["", title, "", ""])
            group.setData(0, Qt.UserRole, (key, rows[0][0] if rows else 0))
            tones = {"good": "ok", "warn": "warn", "error": "err", "missing": "muted"}
            group.setForeground(1, QColor(colors[tones[score_tone(phase.get("score"))]]))
            for index, row in rows:
                measured, ref = finding_values(row)
                advice = row.get("advice") or translate(STATUS.get(row["status"], row["status"]))
                item = QTreeWidgetItem(group, [finding_symbol(row), row["name"], f"{measured} / {ref}", advice])
                item.setTextAlignment(0, Qt.AlignHCenter | Qt.AlignVCenter)
                item.setData(0, Qt.UserRole, (key, index))
                for column in range(1, 4):
                    item.setToolTip(column, item.text(column))
            group.setExpanded(True)

    @staticmethod
    def matches(row, mode):
        if mode == "all":
            return True
        if mode == "review":
            return row["status"] not in ("ok", "reference")
        if mode == "warning":
            return row["status"] == "warning" or row.get("severity") == "Cảnh báo"
        return row["status"] == mode

    def select_item(self, item, _column):
        if target := item.data(0, Qt.UserRole):
            self.show_finding(*target, jump=True)

    def review_targets(self):
        return [(key, i) for key, _, rows in self.sections for i, row in enumerate(rows)
                if row["status"] not in ("ok", "reference")]

    def rebuild_pauses(self):
        if not hasattr(self, "include_warn"):
            return
        self.paused_rows = {}
        for key, i in self.review_targets():
            row = self.entries[key][i]
            if row.get("frame") is None or row["status"] not in ("technique_error", "warning"):
                continue
            if not self.include_warn.isChecked() and finding_symbol(row) == "⚠":
                continue
            self.paused_rows.setdefault(row["frame"], (key, i))
        self.player.pauses = sorted(self.paused_rows)
        self.timeline.markers = self.player.pauses

    def update_finding_at_frame(self, frame):
        if self.player.timer.isActive() and self.player.auto_pause and frame in self.paused_rows:
            self.show_finding(*self.paused_rows[frame])

    def show_finding(self, key, index, jump=False):
        rows = self.entries.get(key, [])
        row = rows[index] if index < len(rows) else None
        self.active = (key, index) if row else None
        if row:
            phase = next(section for code, section, _ in self.sections if code == key)
            if jump:
                frames = phase.get("frames")
                frame = row.get("frame")
                if frame is None and frames:
                    frame = (frames[0] + frames[1]) // 2
                if frame is not None:
                    self.player.seek(frame)
            category = translate(STATUS.get(row["status"], row["status"]))
            self.finding_title.setText(f"<b>{escape(report_label(PHASES[key], self.window.locale))}</b> — {escape(category)}")
            measured, ref = finding_values(row)
            self.measure.setText(f"{row['name']} · {measured} / {ref}")
            self.advice.setText(row.get("advice") or category)
            self.advice.setToolTip(self.advice.text())
        else:
            self.finding_title.setText(escape(translate("Chọn một chỉ số để xem lại tại pha tương ứng.")))
            self.measure.clear()
            self.advice.clear()
        self.position.setText(f"{index + 1}/{len(rows)}" if row else "—")
        self.prev.setEnabled(len(rows) > 1)
        self.next.setEnabled(len(rows) > 1)
        self.open_image.setVisible(bool(row and artifact_path(self.directory, row.get("snapshot"))))

    def step_finding(self, step):
        if self.active:
            key, index = self.active
            self.show_finding(key, (index + step) % len(self.entries[key]), jump=True)

    def next_phase(self):
        first = {}
        for key, index in self.review_targets():
            first.setdefault(key, index)
        if first:
            phases = list(first)
            current = self.active[0] if self.active else None
            key = phases[(phases.index(current) + 1) % len(phases)] if current in phases else phases[0]
            self.show_finding(key, first[key], jump=True)

    def continue_video(self):
        if not self.player.timer.isActive():
            self.player.toggle()

    def open_snapshot(self):
        if self.active:
            key, index = self.active
            row = self.entries[key][index]
            path = artifact_path(self.directory, row.get("snapshot"))
            if path:
                files = [(finding, image) for _, _, items in self.sections for finding in items
                         if (image := artifact_path(self.directory, finding.get("snapshot")))]
                selection = next(i for i, (finding, _) in enumerate(files) if finding is row)
                ImageViewer([ImageItem(finding["name"], image) for finding, image in files], selection, self).exec_()

    def save_result(self):
        if self.window.persist(self.data["session_uid"]):
            self.persisted = True
            self.save.setEnabled(False)
            self.save.setText(translate("Đã lưu"))

    def export_sprint_video(self):
        self.window.choose_export(self.data, self.directory, self.student, "MP4",
                                  {"pause_frames": list(self.player.pauses)})

    def hideEvent(self, event):
        self.player.pause()
        super().hideEvent(event)

