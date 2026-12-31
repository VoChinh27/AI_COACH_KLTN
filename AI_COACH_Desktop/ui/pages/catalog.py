from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
import sqlite3
from statistics import mean

from PyQt5.QtCore import QDate, Qt
from PyQt5.QtWidgets import (QCheckBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout,
                             QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit, QVBoxLayout, QWidget)

from ...core.sport_registry import EXERCISES, SPORTS, STATUS, exercise_name, sport_name
from ...database.repositories import archive_person, delete_session, get_session, list_sessions, people
from ...services.progress_service import compatible_groups, fault_frequency, phase_scores, progress_summary
from ...services.reference_service import add_reference_video, reference_info, reference_videos
from ...services.report_service import display, phase_name
from ..widgets.common import button, card, combo, fill_table, label, page, populate, scroll, selected, table
from ..widgets.plot import Plot
from ..widgets.video import VideoPlayer
from .analysis import VIDEO_FILTER


class SessionFilters(QWidget):
    def __init__(self, window, changed, search=False):
        super().__init__()
        self.window = window
        self.changed = changed
        self.sport = combo([("Tất cả môn", None)] + [(sport_name(key, window.locale), key) for key in SPORTS])
        self.exercise = combo()
        self.student = combo()
        self.dated = QCheckBox("Lọc ngày chấm")
        self.start = QDateEdit(QDate.currentDate().addMonths(-1))
        self.end = QDateEdit(QDate.currentDate())
        for item in (self.start, self.end):
            item.setCalendarPopup(True)
            item.setDisplayFormat("dd/MM/yyyy")
            item.setEnabled(False)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Mã phiên, học viên…")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        for widget in (self.sport, self.exercise, self.student):
            row.addWidget(widget, 1)
        layout.addLayout(row)
        dates = QHBoxLayout()
        for widget in (self.dated, self.start, label("đến"), self.end):
            dates.addWidget(widget)
        dates.addStretch()
        if search:
            dates.addWidget(self.query, 2)
        layout.addLayout(dates)
        self.update_choices()
        self.sport.currentIndexChanged.connect(self.switch_sport)
        self.exercise.currentIndexChanged.connect(changed)
        self.student.currentIndexChanged.connect(changed)
        self.start.dateChanged.connect(changed)
        self.end.dateChanged.connect(changed)
        self.query.textChanged.connect(changed)
        self.dated.toggled.connect(self.date_enabled)

    def date_enabled(self, checked):
        self.start.setEnabled(checked)
        self.end.setEnabled(checked)
        self.changed()

    def switch_sport(self):
        self.update_choices()
        self.changed()

    def update_choices(self):
        sport = self.sport.currentData()
        populate(self.exercise, [("Tất cả bài tập", None)] + [
            (exercise_name(key, self.window.locale), key) for key, (group, _) in EXERCISES.items()
            if sport is None or group == sport])
        populate(self.student, [("Tất cả học viên", None)] + [(f"{p['code']} · {p['name']}", p["id"])
                 for p in people(self.window.db, "students")])

    def rows(self):
        return list_sessions(self.window.db, self.sport.currentData(), self.exercise.currentData(),
                             self.student.currentData(), self.start.date().toString("yyyy-MM-dd") if self.dated.isChecked() else None,
                             self.end.date().toString("yyyy-MM-dd") if self.dated.isChecked() else None, self.query.text())


def summaries(rows, locale):
    return [(s["code"], s["name"], sport_name(s["sport_id"], locale), exercise_name(s["exercise_id"], locale),
             display(s["score"]), s["grade"] or STATUS.get(s["status"], s["status"]), s["recorded_at"], s["scored_at"])
            for s in rows]


class Dashboard(QWidget):
    HEADERS = ["Mã HV", "Họ tên", "Môn", "Bài tập", "Điểm", "Xếp loại", "Ngày quay", "Ngày chấm"]

    def __init__(self, window):
        super().__init__()
        self.window = window
        body, layout = page()
        filters, box = card()
        self.filters = SessionFilters(window, self.refresh)
        box.addWidget(self.filters)
        layout.addWidget(filters)
        metrics = QGridLayout()
        metrics.setSpacing(12)
        self.metrics = []
        for i, name in enumerate(("Học viên", "Huấn luyện viên", "Lượt phân tích", "Môn thể thao", "Lỗi kỹ thuật", "Xử lý trung bình")):
            panel, column = card()
            column.addWidget(label(window.tr_text(name), "muted", True))
            text = label("—", "kpi")
            column.addWidget(text)
            metrics.addWidget(panel, i // 3, i % 3)
            self.metrics.append(text)
        layout.addLayout(metrics)
        charts = QGridLayout()
        charts.setSpacing(12)
        self.plots = []
        for i, title in enumerate(("Xu hướng điểm theo bài", "Số phiên theo môn", "Lỗi kỹ thuật phổ biến",
                                    "Phân bố xếp loại", "Điểm trung bình theo pha và bài", "Lượt tập theo thời gian")):
            panel, column = card(window.tr_text(title))
            graph = Plot()
            column.addWidget(graph)
            if i == 5:
                self.frequency = combo([("Theo ngày", "day"), ("Theo tuần", "week")])
                self.frequency.currentIndexChanged.connect(self.refresh)
                column.addWidget(self.frequency)
            self.plots.append(graph)
            charts.addWidget(panel, i // 2, i % 2)
        layout.addLayout(charts)
        recent, recent_box = card(window.tr_text("Hoạt động gần đây"))
        self.empty_state = label("Chưa có phiên phân tích. Bắt đầu từ mục Phân tích mới.", "muted", True)
        self.recent = table(self.HEADERS, 180)
        self.recent.cellDoubleClicked.connect(lambda *_: self.open_selected())
        recent_box.addWidget(self.empty_state)
        recent_box.addWidget(self.recent)
        recent_box.addWidget(button(window.tr_text("Xem chi tiết"), self.open_selected), alignment=Qt.AlignLeft)
        layout.addWidget(recent)
        engine, engine_box = card(window.tr_text("Trạng thái hệ thống"))
        self.health_text = label("", "muted", True)
        engine_box.addWidget(self.health_text)
        layout.addWidget(engine)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll(body))

    def open_selected(self):
        uid = selected(self.recent)
        if uid:
            self.window.open_saved(uid)
        else:
            self.window.status("Chọn một phiên trong bảng.")

    def refresh(self):
        self.filters.update_choices()
        rows = self.filters.rows()
        db = self.window.db
        timings = [row["processing_time"] for row in rows if row["processing_time"] is not None]
        values = [db.rows("SELECT count(*) AS n FROM students WHERE active=1")[0]["n"],
                  db.rows("SELECT count(*) AS n FROM coaches WHERE active=1")[0]["n"],
                  len(rows), db.rows("SELECT count(*) AS n FROM sports")[0]["n"], sum(row["errors"] for row in rows),
                  f"{mean(timings):.1f} s" if timings else "—"]
        for field, value in zip(self.metrics, values):
            field.setText(str(value))
        by_exercise = defaultdict(lambda: defaultdict(list))
        by_sport = Counter()
        grade = Counter()
        days = Counter()
        weekly = self.frequency.currentData() == "week"
        for r in reversed(rows):
            day = (r["recorded_at"] or r["scored_at"])[:10]
            week = date.fromisoformat(day).isocalendar()
            days[f"{week.year}-W{week.week:02d}" if weekly else day] += 1
            by_sport[sport_name(r["sport_id"], self.window.locale)] += 1
            ex = exercise_name(r["exercise_id"], self.window.locale)
            if r["score"] is not None:
                by_exercise[ex][day].append(r["score"])
                if r["grade"]:
                    grade[r["grade"]] += 1
        axis = sorted({key for scores in by_exercise.values() for key in scores})
        self.plots[0].show_data([(ex, [(day[5:], mean(values[day]) if day in values else None) for day in axis])
                                 for ex, values in by_exercise.items()], ceiling=100)
        self.plots[1].show_data([("Phiên", list(by_sport.items()))], "bar")
        self.plots[2].show_data([("Phiên có lỗi", [(name, count) for _, name, count in fault_frequency(rows)[:6]])], "bar")
        self.plots[3].show_data([("Xếp loại", list(grade.items()))], "bar")
        self.plots[4].show_data([("Điểm pha", [(f"{exercise_name(ex, self.window.locale)} · {phase_name(ph)}", value)
                                             for (ex, ph), value in phase_scores(rows).items()])], "bar", ceiling=100)
        self.plots[5].show_data([("Số lượt", sorted(days.items()))], "bar")
        self.empty_state.setVisible(not rows)
        fill_table(self.recent, summaries(rows[:12], self.window.locale), [r["uid"] for r in rows[:12]])
        self.refresh_health()

    def refresh_health(self):
        details = []
        for exercise, item in self.window.health.items():
            engine = "SprintEngine" if exercise == "sprint_start" else "BadmintonEngine"
            state = "Sẵn sàng" if item["ready"] else "Thiếu tài nguyên"
            details.append(f"{engine} · {exercise_name(exercise, self.window.locale)} · {state} · "
                           f"{item['model']} {item['version'] or ''} · {item['device']}")
            if item["warnings"]:
                details.append("    " + " · ".join(item["warnings"]))
        self.health_text.setText("\n".join(details) or "Đang kiểm tra môi trường…")


class SessionList(QWidget):
    def __init__(self, window, reports=False):
        super().__init__()
        self.window = window
        self.reports = reports
        body, layout = page()
        _, self.filter_box = card()
        self.filters = SessionFilters(window, self.refresh, search=True)
        self.filter_box.addWidget(self.filters)
        layout.addWidget(self.filter_box.parentWidget())
        self.grid = table(Dashboard.HEADERS + ["Mã phiên", "Số lỗi", "Mô hình", "Cấu hình", "Xử lý (s)"], 290)
        self.grid.setColumnWidth(3, 155)
        self.grid.setColumnWidth(8, 226)
        self.grid.cellDoubleClicked.connect(lambda *_: self.open_selected())
        layout.addWidget(self.grid, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Xem phiên", self.open_selected, not reports))
        actions.addWidget(button("Xuất…", self.export_selected, reports))
        actions.addWidget(button("Xuất CSV", lambda: self.export_selected("CSV")))
        if not reports:
            actions.addWidget(button("Xóa bản ghi", self.delete_selected))
        actions.addStretch()
        self.empty = label("", "muted")
        actions.addWidget(self.empty)
        layout.addLayout(actions)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(body)

    def refresh(self):
        self.filters.update_choices()
        rows = self.filters.rows()
        self.empty.setText(f"{len(rows)} phiên" if rows else "Chưa có phiên khớp bộ lọc")
        fill_table(self.grid, [values + (row["uid"], row["errors"], row["model_version"], row["config_version"],
                                        display(row["processing_time"]))
                               for values, row in zip(summaries(rows, self.window.locale), rows)], [r["uid"] for r in rows])

    def open_selected(self):
        uid = selected(self.grid)
        if uid:
            self.window.open_saved(uid)
        else:
            self.window.status("Chọn một phiên trong bảng.")

    def export_selected(self, kind=None):
        uid = selected(self.grid)
        if uid:
            self.window.choose_export(*get_session(self.window.db, uid), requested=kind)
        else:
            self.window.status("Chọn một phiên để xuất.")

    def delete_selected(self):
        uid = selected(self.grid)
        if uid and QMessageBox.question(self, "Xóa bản ghi", "Xóa phiên khỏi lịch sử? Tệp video và báo cáo vẫn nằm trong thư mục phiên.",
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            delete_session(self.window.db, uid)
            self.window.refresh_data()


class ProgressPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        body, layout = page()
        filter_panel, form = card("Chọn các phiên tương thích")
        row = QHBoxLayout()
        self.student = combo()
        self.exercise = combo([(exercise_name(e, window.locale), e) for e in EXERCISES])
        self.group = combo()
        for text, item in (("Học viên", self.student), ("Bài tập", self.exercise), ("Cấu hình và chuẩn", self.group)):
            column = QVBoxLayout()
            column.addWidget(label(text, "muted"))
            column.addWidget(item)
            row.addLayout(column, 1)
        form.addLayout(row)
        layout.addWidget(filter_panel)
        self.metrics = label("", "metric", True)
        layout.addWidget(self.metrics)
        plot_card, plots = card("Xu hướng điểm")
        self.trend = Plot(160)
        self.phase_trend = Plot(155)
        plots.addWidget(self.trend)
        plots.addWidget(label("Điểm pha qua các phiên", "section"))
        plots.addWidget(self.phase_trend)
        layout.addWidget(plot_card)
        fault_card, faults = card("Tiêu chí cần tập trung")
        self.faults = table(["Pha", "Tiêu chí", "Số phiên có lỗi", "Tần suất"], 160)
        faults.addWidget(self.faults)
        self.observed = label("", "muted", True)
        faults.addWidget(self.observed)
        layout.addWidget(fault_card)
        layout.addStretch()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(scroll(body))
        self.student.currentIndexChanged.connect(self.refresh_groups)
        self.exercise.currentIndexChanged.connect(self.refresh_groups)
        self.group.currentIndexChanged.connect(self.refresh_analysis)

    def refresh(self):
        populate(self.student, [("Chọn học viên", None)] + [(f"{r['code']} · {r['name']}", r["id"])
                 for r in people(self.window.db, "students")])
        self.refresh_groups()

    def refresh_groups(self):
        uid = self.student.currentData()
        self.series = compatible_groups(list_sessions(self.window.db, student=uid, exercise=self.exercise.currentData())) if uid else {}
        options = [(f"{k[2]} · {k[3][:8]} / {k[4][:8]} · {len(v)} phiên", k) for k, v in self.series.items()]
        populate(self.group, options or [("Chưa có phiên đủ dữ liệu", None)])
        self.refresh_analysis()

    def refresh_analysis(self):
        import json
        key = self.group.currentData()
        rows = self.series.get(key, []) if key else []
        summary = progress_summary(rows)
        self.metrics.setText("Chưa có dữ liệu để so sánh" if not summary else
                             f"Lần đầu  {display(summary['first'])}    Gần nhất  {display(summary['latest'])}    "
                             f"Cao nhất  {display(summary['best'])}    Thay đổi  {display(summary['delta'])}")
        self.trend.show_data([("Điểm tổng", [((r["recorded_at"] or r["scored_at"])[5:10], r["score"]) for r in rows])], ceiling=100)
        values = [json.loads(r["normalized_json"])["phases"] for r in rows]
        phases = dict.fromkeys(ph["phase"] for group in values for ph in group)
        series = []
        for phase in phases:
            entries = []
            for row, group in zip(rows, values):
                scores = [p["score"] for p in group if p["phase"] == phase and p.get("score") is not None]
                entries.append(((row["recorded_at"] or row["scored_at"])[5:10], mean(scores) if scores else None))
            series.append((phase_name(phase), entries))
        self.phase_trend.show_data(series, ceiling=100)
        fill_table(self.faults, [(phase_name(k[0]), name, n, f"{n}/{len(rows)}")
                                for k, name, n in summary.get("faults", [])])
        confirmed = summary.get("observed_ok", [])
        self.observed.setText("Các tiêu chí từng báo lỗi và được đo đạt ở phiên gần nhất  " +
                              (", ".join(confirmed) if confirmed else "Chưa đủ bằng chứng"))

