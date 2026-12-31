from pathlib import Path
import sqlite3

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QTabWidget, QVBoxLayout, QWidget

from ...core.result_schema import artifact_path
from ...database.repositories import get_session
from ..pages.people import PeoplePage
from ..widgets.common import button, combo, fill_table, label, selected, table, translate
from ..widgets.layout import adjustable_splitter
from ..widgets.video import VideoPlayer
from ..widgets.workspace import ReportBrowser, workspace_panel


class LookupWorkspace(QTabWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.students = PeoplePage(window, "students", sport="badminton")
        self.coaches = PeoplePage(window, "coaches", sport="badminton")
        for panel, name in ((self.students, "Học viên"), (self.coaches, "Huấn luyện viên")):
            self.addTab(panel, translate(name))
        root = window.config.path_for("badminton_root")
        path = root / "app_data/badminton3d.db"
        self.archive = None
        if path.is_file():
            self.archive = LegacyLookup(root, path, window.db.storage)
            self.addTab(self.archive, translate("Hồ sơ Cầu lông gốc"))
        self.currentChanged.connect(lambda _: self.refresh())

    def refresh(self):
        self.students.refresh()
        self.coaches.refresh()

    def close_players(self):
        self.students.inline.release()
        self.coaches.inline.release()
        if self.archive:
            self.archive.player.release()


class LegacyLookup(QWidget):
    def __init__(self, root, path, storage):
        super().__init__()
        self.root, self.path = root, path
        body, layout = workspace_panel()
        self.person_kind = combo([("Học viên", "students"), ("Huấn luyện viên", "coaches")])
        self.person_kind.currentIndexChanged.connect(self.refresh_people)
        layout.addWidget(self.person_kind)
        from PyQt5.QtWidgets import QLineEdit
        self.query = QLineEdit()
        self.query.setPlaceholderText(translate("Tìm theo mã hoặc họ tên…"))
        self.query.textChanged.connect(self.refresh_people)
        layout.addWidget(self.query)
        side, side_layout = workspace_panel()
        self.people = table(["Mã", "Họ tên"], 100)
        self.people.cellClicked.connect(lambda *_: self.refresh_links())
        self.items = table(["Bài tập", "Video / ngày chấm", "Điểm"], 100)
        self.items.cellClicked.connect(lambda *_: self.play_selected())
        side_layout.addWidget(self.people, 1)
        side_layout.addWidget(self.items, 1)
        self.review = QTabWidget()
        media, row = workspace_panel()
        self.inputs = combo()
        self.inputs.currentIndexChanged.connect(self.change_video)
        self.player = VideoPlayer()
        row.addWidget(self.inputs)
        row.addWidget(self.player, 1)
        self.report = ReportBrowser(root / "Output")
        self.review.addTab(media, translate("Video"))
        self.review.addTab(self.report, translate("Báo cáo đầy đủ"))
        layout.addWidget(adjustable_splitter(Qt.Horizontal, storage,
                                             "badminton-archive", (side, self.review), [470, 600]), 1)
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().addWidget(body)
        self.refresh_people()

    def read(self, sql, params=()):
        try:
            with sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True) as conn:
                conn.row_factory = sqlite3.Row
                return [dict(row) for row in conn.execute(sql, params)]
        except sqlite3.Error:
            return []

    def refresh_people(self):
        group = self.person_kind.currentData()
        key = "student_code" if group == "students" else "coach_code"
        term = self.query.text().strip().casefold()
        source = self.read(f"SELECT id,{key} AS code,full_name FROM {group} ORDER BY {key}")
        rows = [r for r in source if term in f"{r['code']} {r['full_name']}".casefold()]
        fill_table(self.people, [(r["code"], r["full_name"]) for r in rows], [r["id"] for r in rows])
        self.items.setRowCount(0)
        self.inputs.clear()
        self.player.release()

    def refresh_links(self):
        person = selected(self.people)
        if person is None:
            return
        is_student = self.person_kind.currentData() == "students"
        table_name, fk = ("student_input_videos", "student_id") if is_student else ("coach_reference_videos", "coach_id")
        links = self.read(f"SELECT exercise,input_video_path FROM {table_name} WHERE {fk}=?", (person,))
        sessions = self.read("SELECT * FROM sessions WHERE student_id=? ORDER BY scored_at DESC", (person,)) if is_student else []
        rows = [(r["exercise"], r["scored_at"], r["overall_score"]) for r in sessions]
        rows.extend((r["exercise"], Path(r["input_video_path"]).name, None) for r in links)
        fill_table(self.items, rows, [*sessions, *links])
        self.inputs.clear()
        self.player.release()

    def play_selected(self):
        row = selected(self.items)
        if not row:
            return
        from ..widgets.common import populate
        variants = [(title, str(self.root / row[key])) for key, title in (("input_video_path", "Video gốc"), ("overlay_video_path", "Video overlay"))
                    if row.get(key) and (self.root / row[key]).is_file()]
        populate(self.inputs, variants)
        self.change_video()
        if path := row.get("report_html_path"):
            self.report.load(self.root / path)
        else:
            self.report.clear()

    def change_video(self):
        if path := self.inputs.currentData():
            self.player.load(path, keep_frame=True)
        else:
            self.player.release()

    def hideEvent(self, event):
        self.player.pause()
        super().hideEvent(event)

