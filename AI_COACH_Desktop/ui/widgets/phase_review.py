from time import monotonic

from PyQt5.QtCore import QSignalBlocker, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QCheckBox, QGroupBox, QHBoxLayout, QPlainTextEdit, QRadioButton, QSpinBox, QVBoxLayout, QWidget)

from ...core.sport_registry import PHASES, SPRINT_PHASES
from ...services.report_service import display
from .common import button, card, combo, fill_table, label, table, translate
from .timeline import Timeline


BOUNDARY_LABELS = ("Đầu clip → Vào chỗ", "Vào chỗ → Sẵn sàng", "Sẵn sàng → Bộc phát",
                   "Bộc phát → Chạy lao", "Chạy lao → Hết pha")


class PhaseReview(QWidget):
    accepted = pyqtSignal(dict)
    seek = pyqtSignal(int)

    def __init__(self, proposal, frame_count, player=None, descriptions=None):
        super().__init__()
        self.proposal = proposal
        self.player = player
        self.descriptions = descriptions or {}
        self.started = monotonic()
        self.edits = []
        self.total = frame_count
        self.initial = (list(proposal["boundaries"]), set(proposal.get("absent", [])))
        self.boundaries, self.absent = list(self.initial[0]), set(self.initial[1])
        self.undo_stack, self.redo_stack = [], []
        self.valid = set(proposal["valid_frames"])
        self.timeline = Timeline(editable=True)
        self.timeline.total = frame_count
        self.timeline.seek.connect(self.seek)
        self.timeline.boundary_selected.connect(self.select_boundary)
        self.timeline.boundary_moved.connect(self.move)
        self.boundary = combo([(f"Mốc {index + 1}", index) for index in range(5)])
        self.boundary.currentIndexChanged.connect(self.refresh)
        if not player:
            self.frame_field = QSpinBox()
            self.frame_field.setRange(0, frame_count)
            self.frame_field.editingFinished.connect(lambda: self.move(self.boundary.currentData(), self.frame_field.value()))
        self.undo_button = button("Hoàn tác", self.undo)
        self.redo_button = button("Làm lại", self.redo)
        self.foot = combo([("Chọn chân trước", None), ("Chân trái", "left"), ("Chân phải", "right")])
        if player and not proposal.get("pending") and proposal.get("front_leg") in ("left", "right"):
            self.foot.setCurrentIndex(self.foot.findData(proposal["front_leg"]))
        self.foot_confirmation = QCheckBox(translate("Tôi đã kiểm tra video và xác nhận chân trước")) if player else None
        if self.foot_confirmation:
            self.foot_confirmation.toggled.connect(self.refresh)
            self.foot.currentIndexChanged.connect(lambda: self.foot_confirmation.setChecked(False))
        self.foot.currentIndexChanged.connect(self.refresh)
        self.approve = button("Xác nhận mốc và chấm", self.confirm, True)
        self.step_size = QSpinBox()
        self.step_size.setRange(1, 120)
        self.message = label("", "warning", True)
        if player:
            self.build_sprint()
            self.refresh()
            return
        controls = QHBoxLayout()
        for item in (self.boundary, self.frame_field, button("−", lambda: self.nudge(-self.step_size.value())),
                     self.step_size, button("+", lambda: self.nudge(self.step_size.value()))):
            controls.addWidget(item)
        edit = QHBoxLayout()
        for item in (self.undo_button, self.redo_button, button("Khôi phục", self.reset)):
            edit.addWidget(item)
        controls.addStretch()
        checks = QHBoxLayout()
        self.checks = {}
        for phase in SPRINT_PHASES:
            box = QCheckBox(translate(f"Vắng {PHASES[phase]}"))
            box.toggled.connect(lambda checked, phase=phase: self.toggle_absent(phase, checked))
            checks.addWidget(box)
            self.checks[phase] = box
        panel, content = card("Duyệt pha xuất phát thấp")
        content.addWidget(label("Kéo các mốc ở mép trên timeline. Mốc cuối pha nằm ngay trước mốc đầu pha kế tiếp.", "muted", True))
        confidence = proposal.get("meta", {}).get("boundary_conf") or [None] * 5
        content.addWidget(label("Độ tin cậy theo mốc  " + " · ".join(f"{i + 1}  {display(v)}" for i, v in enumerate(confidence)),
                                "muted", True))
        flags = proposal.get("meta", {}).get("flags", [])
        if flags:
            content.addWidget(label("Cảnh báo đề xuất  " + ", ".join(flags), "warning", True))
        content.addWidget(self.timeline)
        content.addLayout(controls)
        content.addLayout(edit)
        content.addLayout(checks)
        side = {"left": "trái", "right": "phải"}.get(proposal.get("front_leg"))
        content.addWidget(label(f"Gợi ý chân trước  {side or 'không đủ dữ liệu'}  ·  Đồng thuận {display(proposal.get('front_leg_vote'))}", "muted"))
        bottom = QHBoxLayout()
        bottom.addWidget(self.foot)
        bottom.addWidget(self.approve)
        content.addWidget(self.message)
        content.addLayout(bottom)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(panel)
        self.refresh()

    def build_sprint(self):
        pending = self.proposal.get("pending", False)
        meta = self.proposal.get("meta") or {}
        self.timeline.sprint = True
        self.timeline.confidence = meta.get("boundary_conf") or []
        for index, name in enumerate(BOUNDARY_LABELS):
            self.boundary.setItemText(index, translate(name))
        self.boundary.setMinimumContentsLength(17)
        self.approve.setText(translate("Xác nhận – Chạy chấm điểm"))
        self.editor = QWidget()
        edit = QVBoxLayout(self.editor)
        edit.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        for item in (label("Biên"), self.boundary, button("−", lambda: self.nudge(-self.step_size.value())),
                     button("+", lambda: self.nudge(self.step_size.value())), self.step_size, label("khung")):
            row.addWidget(item)
        row.addStretch()
        row.addWidget(button("Đặt biên tại khung hiện tại", self.place_here))
        edit.addLayout(row)
        row = QHBoxLayout()
        for item in (self.undo_button, self.redo_button, button("Khôi phục đề xuất", self.reset), label("Pha vắng mặt")):
            row.addWidget(item)
        self.checks = {}
        for phase in SPRINT_PHASES:
            box = QCheckBox(translate(PHASES[phase]))
            box.toggled.connect(lambda checked, key=phase: self.toggle_absent(key, checked))
            self.checks[phase] = box
            row.addWidget(box)
        row.addStretch()
        edit.addLayout(row)

        panel = QVBoxLayout(self)
        panel.setContentsMargins(0, 0, 0, 0)
        status = "" if pending else ("Đánh dấu pha thủ công" if meta.get("manual") else
                                      f"{translate('Đề xuất của mô hình')} {meta.get('model_version') or 'v5'}")
        self.proposal_label = label(status, "warning", True)
        panel.addWidget(self.proposal_label)
        self.phase_table = table(["#", "Pha", "Bắt đầu", "Kết thúc", "Tin cậy (đầu→cuối)", "Trạng thái"], 130)
        self.phase_table.verticalHeader().show()
        self.phase_table.verticalHeader().setDefaultSectionSize(25)
        self.phase_table.setAlternatingRowColors(False)
        for column, width in enumerate((25, 69, 73, 75, 111)):
            self.phase_table.setColumnWidth(column, width)
        self.phase_table.cellClicked.connect(lambda row, _: self.select_boundary(row))
        panel.addWidget(self.phase_table, 1)
        foot_box = QGroupBox(translate("Chân trước trong tư thế xuất phát"))
        foot_layout = QVBoxLayout(foot_box)
        suggestion = self.proposal.get("front_leg")
        vote = self.proposal.get("front_leg_vote")
        hint = ("AI gợi ý sẽ hiện sau khi trích xuất. Hãy xem video và xác nhận chân trước." if pending else
                "Hãy xem video, chọn chân trước rồi tích xác nhận.")
        if suggestion in ("left", "right") and isinstance(vote, (int, float)):
            side = translate("Chân trái" if suggestion == "left" else "Chân phải").lower()
            hint = (f"{translate('AI gợi ý')} {side} ({vote:.0%} {translate('số khung hình bỏ phiếu hợp lệ')}). "
                    + translate("Hãy xem video, đổi chân nếu cần rồi tích xác nhận."))
        foot_layout.addWidget(label(hint, wrap=True))
        self.radios = {}
        for key, name in (("right", "Chân phải"), ("left", "Chân trái")):
            radio = QRadioButton(translate(name))
            radio.toggled.connect(lambda checked, leg=key: self.foot.setCurrentIndex(self.foot.findData(leg)) if checked else None)
            foot_layout.addWidget(radio)
            self.radios[key] = radio
        self.foot.hide()
        self.foot.setParent(self)
        foot_layout.addWidget(self.foot_confirmation)
        foot_box.setEnabled(not pending)
        panel.addWidget(foot_box)
        panel.addWidget(label("Mô tả pha đang chọn"))
        self.description = QPlainTextEdit(readOnly=True)
        self.description.setMinimumHeight(55)
        panel.addWidget(self.description, 1)
        flags = meta.get("flags") or []
        if flags:
            flag = label(f"⚠ {translate('Cờ')} · " + ", ".join(str(x).split(" (", 1)[0] for x in flags), "warning", True)
            flag.setToolTip("\n".join(map(str, flags)))
            panel.addWidget(flag)
        panel.addWidget(self.message)
        self.editor.setEnabled(not pending)

    def state(self):
        return list(self.boundaries), set(self.absent)

    def apply(self, state):
        self.boundaries, self.absent = list(state[0]), set(state[1])
        self.refresh()

    def remember(self):
        self.undo_stack.append(self.state())
        self.redo_stack.clear()

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.state())
            self.apply(self.undo_stack.pop())

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.state())
            self.apply(self.redo_stack.pop())

    def reset(self):
        self.remember()
        self.edits.append({"reset": True})
        self.apply(self.initial)

    def select_boundary(self, index):
        self.boundary.setCurrentIndex(index)
        self.seek.emit(min(self.boundaries[index], self.total - 1))

    def nudge(self, delta):
        index = self.boundary.currentData()
        self.move(index, self.boundaries[index] + delta)

    def place_here(self):
        self.move(self.boundary.currentData(), self.player.frame)

    def move(self, index, value):
        lower = self.boundaries[index - 1] if index else 0
        upper = self.boundaries[index + 1] if index < 4 else self.total
        value = min(upper, max(lower, value))
        if value != self.boundaries[index]:
            self.remember()
            self.edits.append({"boundary": index, "from": self.boundaries[index], "to": value})
            self.boundaries[index] = value
        self.refresh()
        self.seek.emit(min(value, self.total - 1))

    def toggle_absent(self, phase, checked):
        self.remember()
        self.edits.append({"phase": phase, "absent": checked})
        if checked:
            self.absent.add(phase)
        else:
            self.absent.discard(phase)
        self.refresh()

    def refresh(self):
        index = self.boundary.currentData() or 0
        if not self.player:
            self.frame_field.setValue(self.boundaries[index])
        self.undo_button.setEnabled(bool(self.undo_stack))
        self.redo_button.setEnabled(bool(self.redo_stack))
        self.timeline.selected = index
        pending = self.proposal.get("pending", False)
        self.timeline.boundaries = [] if pending else self.boundaries
        self.timeline.spans = [(self.boundaries[i], self.boundaries[i + 1] - 1, PHASES[phase], phase != "drive_phase")
                               for i, phase in enumerate(SPRINT_PHASES)
                               if not pending and phase not in self.absent and self.boundaries[i] < self.boundaries[i + 1]]
        self.timeline.update()
        bad = []
        for i, phase in enumerate(SPRINT_PHASES):
            check = self.checks[phase]
            check.blockSignals(True)
            check.setChecked(phase in self.absent)
            check.blockSignals(False)
            start, end = self.boundaries[i], self.boundaries[i + 1] - 1
            if phase not in self.absent and (start > end or start not in self.valid or end not in self.valid):
                bad.append(PHASES[phase])
        self.message.setText(("Đầu/cuối pha cần có pose hợp lệ  " + ", ".join(bad)) if bad and not pending else
                             "" if self.player else "Chạy lao · Tham khảo — Không tính vào điểm tổng")
        self.message.setVisible(bool(self.message.text()))
        if self.player:
            confidence = self.timeline.confidence
            rows = []
            for i, phase in enumerate(SPRINT_PHASES):
                a, b = self.boundaries[i:i + 2]
                a, b = (None, None) if phase in self.absent else (a, b - 1)
                bounds = [f"{value} ({value / self.player.fps:.2f}s)" if value is not None else "—" for value in (a, b)]
                conf = confidence[i:i + 2]
                value = " → ".join(f"{v:.2f}" if isinstance(v, (int, float)) else "—" for v in conf) if conf else "—"
                rows.append((i + 1, translate(PHASES[phase]), *bounds, value,
                             translate("Vắng" if a is None else "Có mặt")) if not pending else ("",) * 6)
            fill_table(self.phase_table, rows)
            for i in range(len(rows)):
                values = [v for v in confidence[i:i + 2] if isinstance(v, (int, float))]
                if values:
                    score = min(values)
                    color = "#218250" if score >= .85 else "#bd801c" if score >= .6 else "#c13430"
                    self.phase_table.item(i, 4).setForeground(QColor(color))
            phase = SPRINT_PHASES[min(index, 3)]
            self.description.setPlainText(self.descriptions.get(phase, "") if not pending else "")
            selected = self.foot.currentData()
            if selected in self.radios:
                with QSignalBlocker(self.radios[selected]):
                    self.radios[selected].setChecked(True)
        foot_ready = bool(self.foot.currentData()) and (not self.foot_confirmation or self.foot_confirmation.isChecked())
        self.approve.setEnabled(not pending and not bad and len(self.absent) < 4 and foot_ready)

    def confirm(self):
        if self.approve.isEnabled():
            review = {"confirmed": True, "front_leg": self.foot.currentData(),
                      "boundaries": list(self.boundaries), "absent": sorted(self.absent)}
            if self.player:
                review.update(edits=list(self.edits), seconds_spent=round(monotonic() - self.started, 2),
                              accepted_all=self.state() == self.initial)
            self.accepted.emit(review)

