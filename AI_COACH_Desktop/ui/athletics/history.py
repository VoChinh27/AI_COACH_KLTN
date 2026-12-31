import csv
import json
from pathlib import Path

from PyQt5.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from ...core.result_schema import artifact_path
from ...database.repositories import delete_session, get_session, list_sessions
from ...services.report_service import display
from ..widgets.common import button, fill_table, label, selected, table, translate
from ..widgets.workspace import play_clip, workspace_panel


class SprintHistory(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        body, layout = workspace_panel("Lịch sử Điền kinh")
        self.query = QLineEdit()
        self.query.setPlaceholderText(translate("Tìm theo mã hoặc họ tên…"))
        self.query.textChanged.connect(self.refresh)
        layout.addWidget(self.query)
        self.view = table(["Mã", "Họ tên", "Ngày phân tích", "Điểm", "Độ tin cậy"], 190)
        self.view.cellDoubleClicked.connect(lambda *_: self.detail())
        layout.addWidget(self.view, 1)
        row = QHBoxLayout()
        for name, action in (("Xem chi tiết", self.detail), ("Mở video", self.video), ("Mở báo cáo", self.report),
                             ("Xuất CSV", self.export), ("Xóa bản ghi", self.delete)):
            row.addWidget(button(name, action))
        row.addStretch()
        layout.addLayout(row)
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().addWidget(body)

    def refresh(self):
        self.rows = list_sessions(self.window.db, sport="athletics", query=self.query.text())
        fill_table(self.view, [self.values(row) for row in self.rows], [r["uid"] for r in self.rows])

    @staticmethod
    def values(row):
        data = json.loads(row["normalized_json"])
        reliability = (data.get("quality") or {}).get("score_confidence")
        return row["code"], row["name"], row["scored_at"], display(row["score"]), display(reliability)

    def detail(self):
        if uid := selected(self.view):
            self.window.open_saved(uid)

    def video(self):
        if uid := selected(self.view):
            result, directory, _ = get_session(self.window.db, uid)
            path = artifact_path(directory, result["artifacts"].get("overlay")) or artifact_path(directory, result["artifacts"].get("input"))
            if path:
                play_clip(self, path, self.window.config.values["play_speed"])
            else:
                self.window.status(translate("Không tìm thấy video"))

    def report(self):
        if uid := selected(self.view):
            self.window.open_history_report(*get_session(self.window.db, uid))

    def delete(self):
        if (uid := selected(self.view)) and QMessageBox.question(
                self, translate("Xóa bản ghi"), translate("Xóa phiên khỏi lịch sử?"),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            delete_session(self.window.db, uid)
            self.refresh()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, translate("Xuất CSV"), "lich-su-dien-kinh.csv", "CSV (*.csv)")
        if path:
            try:
                with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow([self.view.horizontalHeaderItem(i).text() for i in range(self.view.columnCount())])
                    writer.writerows(self.values(row) for row in self.rows)
            except OSError as error:
                self.window.message("Xuất báo cáo thất bại", str(error))

