import sqlite3

from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QGroupBox, QHBoxLayout,
                             QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton, QShortcut,
                             QStackedWidget, QTableWidget, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from ..core.config_manager import read_json
from ..core.sport_registry import exercise_name, sport_name
from ..database.repositories import get_session, list_sessions
from ..services.progress_service import compatible_groups, fault_frequency
from ..services.sprint_report import sprint_html
from .athletics.history import SprintHistory
from .athletics.result import SprintResult
from .athletics.theme import apply_sprint_theme
from .athletics.workspace import SprintWorkspace
from .badminton.aggregate import BadmintonAggregate
from .badminton.guide import BadmintonGuide
from .badminton.lookup import LookupWorkspace
from .badminton.reference import BadmintonReference
from .badminton.video import BadmintonVideo
from .i18n import ENGLISH
from .main_window import APP_NAME, MainWindow
from .pages.result import ResultPage
from .widgets.common import button, caption, card, fill_table, label, table, translate
from .widgets.plot import Plot
from .widgets.video import VideoPlayer
from .widgets.workspace import workspace_panel


class SportsWindow(MainWindow):
    def build(self):
        app = QApplication.instance()
        self.setMinimumSize(1100, 680)
        app.setProperty("ui_language", self.locale)
        self.setWindowTitle(APP_NAME)
        self.sport = None
        self.history_view = None
        self.view = None
        self.return_to = None
        self.current_badminton = None
        self.export_job.result.connect(self.export_finished)
        self.wrapper = QWidget()
        self.wrapper.setObjectName("content")
        outer = self.outer = QVBoxLayout(self.wrapper)
        outer.setContentsMargins(18, 10, 18, 12)
        outer.setSpacing(9)
        bar = QHBoxLayout()
        self.crumb = label(APP_NAME, "section")
        bar.addWidget(self.crumb, 1)
        self.smaller = button("A−", lambda: self.adjust_font(-1))
        self.larger = button("A+", lambda: self.adjust_font(1))
        self.font_reset = button("10 pt", lambda: self.adjust_font())
        self.font_controls = (self.smaller, self.font_reset, self.larger)
        for item in self.font_controls:
            bar.addWidget(item)
        self.vi = button("VI", lambda: self.language("vi"))
        self.en = button("EN", lambda: self.language("en"))
        for item in (self.vi, self.en):
            item.setCheckable(True)
            bar.addWidget(item)
        self.theme_button = button("Giao diện sáng", self.toggle_theme)
        self.toggle = self.theme_button
        self.home_button = button("Trang chủ", self.go_home)
        self.history_button = button("Lịch sử", self.show_history)
        for item in (self.theme_button, self.home_button, self.history_button):
            bar.addWidget(item)
        outer.addLayout(bar)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        self.setCentralWidget(self.wrapper)
        self.home, self.home_labels = self.build_home()
        self.sprint = None
        self.badminton = None
        self.history = SprintHistory(self)
        self.stack.addWidget(self.home)
        self.stack.addWidget(self.history)
        self.stack.currentChanged.connect(lambda _: self.sync_bar())
        self.health_badge = label("", "muted")
        self.statusBar().addPermanentWidget(self.health_badge)
        self.sprint_status = label("", "muted")
        self.statusBar().addWidget(self.sprint_status)
        self.statusBar().messageChanged.connect(self.status_message_changed)
        self.font_keys = []
        for key, step in (("Ctrl++", 1), ("Ctrl+=", 1), ("Ctrl+-", -1), ("Ctrl+0", None)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setEnabled(False)
            shortcut.activated.connect(lambda delta=step: self.adjust_font(delta))
            app.focusChanged.connect(lambda _old, focus, sc=shortcut: self.update_font_shortcut(sc, focus))
            self.font_keys.append(shortcut)
        self.sync_bar()

    def build_home(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(60, 35, 60, 35)
        layout.setSpacing(18)
        layout.addStretch(1)
        heading = label("Chọn môn thể thao", "heading")
        layout.addWidget(heading)
        row = QHBoxLayout()
        row.setSpacing(16)
        cards = []
        self.sport_cards = {}
        for sport, exercises, open_workspace in (
            ("athletics", ("sprint_start",), self.open_sprint),
            ("badminton", ("ready", "serve"), self.open_badminton),
        ):
            panel, content = card()
            panel.setObjectName(sport + "Card")
            panel.setCursor(Qt.PointingHandCursor)
            panel.installEventFilter(self)
            self.sport_cards[panel] = open_workspace
            panel.setMinimumHeight(205)
            name = label("", "heading")
            content.addWidget(name)
            desc = label("", "muted", True)
            content.addWidget(desc)
            content.addStretch()
            content.addWidget(button("Bắt đầu phân tích", open_workspace, True), alignment=Qt.AlignLeft)
            row.addWidget(panel, 1)
            cards.append((sport, exercises, name, desc))
        layout.addLayout(row)
        layout.addStretch(2)
        return widget, cards

    def open_sprint(self):
        changed = self.sport != "athletics"
        self.sport = "athletics"
        if changed:
            self.apply_theme()
        if self.sprint is None:
            self.sprint = SprintWorkspace(self)
            self.stack.addWidget(self.sprint)
        self.stack.setCurrentWidget(self.sprint)
        self.sync_bar()

    def open_badminton(self):
        changed = self.sport != "badminton"
        self.sport = "badminton"
        if changed:
            self.apply_theme()
        if self.badminton is None:
            self.badminton = QTabWidget()
            self.video = BadmintonVideo(self)
            self.live = BadmintonVideo(self, True)
            self.references = BadmintonReference(self)
            self.aggregate = BadmintonAggregate(self)
            self.lookup = LookupWorkspace(self)
            self.guide = BadmintonGuide(self)
            for widget, title in self.badminton_tabs():
                self.badminton.addTab(widget, caption(title))
            self.badminton.currentChanged.connect(self.refresh_data)
            self.stack.addWidget(self.badminton)
        self.stack.setCurrentWidget(self.badminton)
        self.refresh_data()
        self.sync_bar()

    def badminton_tabs(self):
        return ((self.video, "Chấm điểm Video"), (self.live, "Quay & Chấm trực tiếp"),
                (self.references, "Chuẩn HLV & Cấu hình"), (self.aggregate, "Thống kê & Báo cáo tổng hợp"),
                (self.lookup, "Tra cứu học viên / HLV"), (self.guide, "Hướng dẫn"))

    def eventFilter(self, widget, event):
        if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton and widget in self.sport_cards:
            self.sport_cards[widget]()
            return True
        return super().eventFilter(widget, event)

    def restart_sprint(self, code, name):
        old = self.sprint
        old.close_players()
        self.stack.removeWidget(old)
        old.deleteLater()
        self.sprint = None
        self.open_sprint()
        self.sprint.code.setText(code)
        self.sprint.name.setText(name)

    def go_home(self):
        if self.sport == "athletics" and self.sprint and self.stack.currentWidget() is self.sprint:
            if self.sprint.job.busy or not self.sprint.confirm_leave():
                return
            self.sprint.preview.pause()
            self.sprint.phase_video.pause()
            if self.sprint.result:
                self.sprint.result.player.pause()
        self.sport = None
        self.apply_theme()
        self.stack.setCurrentWidget(self.home)
        self.sync_bar()

    def show_history(self):
        if self.sprint and self.sprint.job.busy:
            return
        self.history.refresh()
        self.stack.setCurrentWidget(self.history)

    def sync_bar(self):
        active = self.stack.currentWidget()
        is_home = active is self.home
        athletics = getattr(self, "sprint", None) is active or active is self.history or self.sport == "athletics"
        for item in self.font_controls:
            item.setVisible(athletics and not is_home)
        font = self.config.values.get("sprint_font_size", 9) if athletics else self.config.values["font_size"]
        self.font_reset.setText(f"{font} pt")
        self.smaller.setEnabled(font > 9)
        self.larger.setEnabled(font < 16)
        self.vi.setChecked(self.locale == "vi")
        self.en.setChecked(self.locale == "en")
        if athletics:
            self.theme_button.setText(translate("Chế độ sáng" if self.current_theme == "dark" else "Chế độ tối"))
        else:
            self.theme_button.setText(translate("Giao diện sáng" if self.current_theme == "dark" else "Giao diện tối"))
        self.home_button.setVisible(not is_home)
        self.history_button.setVisible(athletics and not is_home)
        self.health_badge.setVisible(not is_home and not athletics)
        self.sprint_status.setVisible(athletics and not is_home and not self.statusBar().currentMessage())
        self.update_sprint_status()
        context = translate("Trang chủ") if is_home else (translate("Lịch sử Điền kinh") if active is self.history else sport_name(self.sport, self.locale))
        self.crumb.setText(f"{translate('Trang chủ')} › {translate('Lịch sử' if active is self.history else 'Chạy bộ')}"
                           if athletics else f"{APP_NAME}   /   {context}")
        for shortcut in self.font_keys:
            self.update_font_shortcut(shortcut, QApplication.focusWidget())
        for sport, exercises, name, desc in self.home_labels:
            name.setText(sport_name(sport, self.locale))
            desc.setText("\n".join(exercise_name(e, self.locale) for e in exercises))

    def update_font_shortcut(self, shortcut, focus):
        player = focus
        while player is not None and not isinstance(player, VideoPlayer):
            player = player.parentWidget()
        shortcut.setEnabled(self.sport == "athletics" and player is None)

    def adjust_font(self, step=None):
        font = 9 if step is None else max(9, min(16, self.config.values.get("sprint_font_size", 9) + step))
        self.config.save({"sprint_font_size": font})
        self.apply_theme()
        self.sync_bar()

    def toggle_theme(self):
        key = "sprint_theme" if self.sport == "athletics" else "theme"
        self.config.save({key: "light" if self.current_theme == "dark" else "dark"})
        self.apply_theme()
        self.sync_bar()
        if self.sport == "athletics" and self.sprint:
            self.sprint.language_changed()
            if isinstance(self.history_view, SprintResult):
                self.history_view.refresh_language()

    @property
    def current_theme(self):
        return self.config.values.get("sprint_theme", "light") if self.sport == "athletics" else self.config.values["theme"]

    def apply_theme(self):
        self.statusBar().clearMessage()
        if self.sport == "athletics":
            self.crumb.setProperty("role", "")
            apply_sprint_theme(QApplication.instance(), self.current_theme, self.config.values.get("sprint_font_size", 9))
            self.outer.setContentsMargins(9, 8, 9, 9)
            self.outer.setSpacing(5)
            self.setWindowTitle("AI Personal Sports Coach")
        else:
            self.crumb.setProperty("role", "section")
            super().apply_theme()
            self.outer.setContentsMargins(18, 10, 18, 12)
            self.outer.setSpacing(9)
            self.setWindowTitle(APP_NAME)

    def status_message_changed(self, message):
        self.sprint_status.setVisible(self.sport == "athletics" and not message)

    def language(self, code):
        if self.locale == code:
            self.sync_bar()
            return
        inverse = {english: vietnamese for vietnamese, english in ENGLISH.items()}
        self.locale = code
        self.config.save({"language": code})
        QApplication.instance().setProperty("ui_language", code)

        def text(current):
            return ENGLISH.get(current, current) if code == "en" else inverse.get(current, current)

        for widget in self.findChildren(QWidget):
            if isinstance(widget, (QLabel, QCheckBox, QPushButton, QRadioButton)):
                current = widget.text()
                target = text(current.replace(" && ", " & "))
                if isinstance(widget, QPushButton):
                    target = target.replace(" & ", " && ")
                if current != target:
                    widget.setText(target)
            elif isinstance(widget, QGroupBox):
                widget.setTitle(text(widget.title()))
            elif isinstance(widget, QLineEdit):
                widget.setPlaceholderText(text(widget.placeholderText()))
            elif isinstance(widget, QComboBox):
                for index in range(widget.count()):
                    data = widget.itemData(index)
                    value = (exercise_name(data, code) if isinstance(data, str) and data in ("ready", "serve", "sprint_start")
                             else text(widget.itemText(index)))
                    widget.setItemText(index, value)
            elif isinstance(widget, QTableWidget):
                for index in range(widget.columnCount()):
                    header = widget.horizontalHeaderItem(index)
                    if header:
                        header.setText(text(header.text()))
            elif isinstance(widget, QTabWidget):
                for index in range(widget.count()):
                    widget.setTabText(index, text(widget.tabText(index).replace(" && ", " & ")).replace(" & ", " && "))
        if self.sprint:
            self.sprint.language_changed()
        if isinstance(self.history_view, SprintResult):
            self.history_view.refresh_language()
        self.sync_bar()

    def check_health(self):
        if not self.health_job.busy:
            self.health_badge.setText(translate("Đang kiểm tra engine…"))
            try:
                self.health_job.start("health", {}, self.config.values)
            except (OSError, RuntimeError) as error:
                self.health_failed(str(error))

    def health_checked(self, health):
        self.health = health
        count = sum(item["ready"] for item in health.values())
        self.health_badge.setText(f"{count}/{len(health)} {translate('bài tập sẵn sàng')}")
        notes = [line for item in health.values() for line in item["warnings"]]
        self.health_badge.setToolTip("\n".join(dict.fromkeys(notes)))
        self.update_sprint_status()

    def update_sprint_status(self):
        status = self.health.get("sprint_start") or {}
        version = status.get("version")
        device = status.get("device")
        detail = f"Pose: rtmpose · {device}    |    {translate('Mô hình phân pha')}: {version or '—'}" if device else ""
        self.sprint_status.setText(detail)
        self.sprint_status.setToolTip("\n".join(status.get("warnings") or ()))

    def health_idle(self):
        pass

    def message(self, title, text):
        box = QMessageBox(QMessageBox.Warning, translate(title), translate(str(text)), QMessageBox.Ok, self)
        box.setAttribute(Qt.WA_DeleteOnClose)
        box.open()

    def refresh_data(self, *_):
        if not self.badminton:
            return
        tab = self.badminton.currentWidget()
        if hasattr(tab, "refresh"):
            tab.refresh()

    def badminton_person_ids(self, table):
        if table == "students":
            sql = """SELECT student_id as id FROM sessions WHERE exercise_id IN ('ready','serve')
                     UNION SELECT student_id FROM student_videos WHERE exercise_id IN ('ready','serve')"""
        else:
            sql = "SELECT coach_id AS id FROM reference_videos WHERE exercise_id IN ('ready','serve')"
        ids = {r["id"] for r in self.db.rows(sql)}
        key = f"badminton.{table}."
        ids.update(int(r["key"].removeprefix(key)) for r in self.db.rows("SELECT key FROM app_settings WHERE key LIKE ?", (key + "%",))
                   if r["key"].removeprefix(key).isdigit())
        return ids

    def badminton_student_ids(self):
        return self.badminton_person_ids("students")

    def edit_person(self, table, person=None):
        person_id = super().edit_person(table, person)
        if person_id is not None and self.sport == "badminton":
            with self.db.connect() as conn:
                conn.execute("INSERT OR IGNORE INTO app_settings VALUES (?,?)", (f"badminton.{table}.{person_id}", "1"))
            self.refresh_data()
        return person_id

    def show_badminton_progress(self, person):
        sessions = list_sessions(self.db, sport="badminton", student=person["id"])
        dialog = QDialog(self)
        dialog.setWindowTitle(translate("Tiến bộ") + " · " + person["name"])
        dialog.resize(760, 520)
        layout = QVBoxLayout(dialog)
        plot = Plot()
        series = [(exercise_name(key[1], self.locale), [(r["recorded_at"] or r["scored_at"], r["score"]) for r in rows])
                  for key, rows in compatible_groups(sessions).items()]
        plot.show_data(series, ceiling=100)
        layout.addWidget(plot, 1)
        grid = table(["Lỗi thường gặp", "Số phiên có lỗi"], 125)
        fill_table(grid, [(name, count) for _, name, count in fault_frequency(sessions)])
        layout.addWidget(grid)
        dialog.exec_()

    def open_unsaved(self, uid, badminton_page=None):
        directory = self.db.storage / "sessions" / uid
        try:
            data = read_json(directory / "report.json")
            student = self.db.rows("SELECT * FROM students WHERE id=?", (data["student_id"],))[0]
            persisted = self.persist(uid)
            if data["sport"] == "athletics":
                self.open_sprint()
                view = SprintResult(self, data, directory, student, persisted,
                                    on_report=lambda: self.sprint.unlock(4), on_edit=lambda: self.sprint.unlock(2))
                self.sprint.set_result(view)
            else:
                if not self.badminton:
                    self.open_badminton()
                page = badminton_page or self.video
                self.current_badminton = page
                page.show_result(ResultPage(self, data, directory, student, persisted, workspace="badminton"))
                if self.sport == "badminton":
                    self.badminton.setCurrentWidget(page)
        except (OSError, ValueError, IndexError, sqlite3.Error) as error:
            self.message("Không mở được kết quả", str(error))

    def open_saved(self, uid):
        try:
            result, directory, student = get_session(self.db, uid)
            if result["sport"] != self.sport:
                return
            if self.history_view:
                self.history_view.player.release()
                self.stack.removeWidget(self.history_view)
                self.history_view.deleteLater()
            self.return_to = self.stack.currentWidget()
            if self.sport == "athletics":
                self.history_view = SprintResult(self, result, directory, student, True,
                                                 on_report=lambda: self.open_history_report(result, directory, student))
            else:
                self.history_view = ResultPage(self, result, directory, student, True, workspace=self.sport)
            self.stack.addWidget(self.history_view)
            self.stack.setCurrentWidget(self.history_view)
        except (OSError, ValueError, sqlite3.Error) as error:
            self.message("Không mở được phiên", str(error))

    def open_history_report(self, result, directory, student):
        dialog = QDialog(self)
        dialog.setWindowTitle(translate("Báo cáo & Lưu"))
        dialog.resize(850, 660)
        layout = QVBoxLayout(dialog)
        report = QTextBrowser()
        report.setHtml(sprint_html(result, student, dark=self.current_theme == "dark", locale=self.locale))
        layout.addWidget(report, 1)
        for kind in ("PDF", "TXT"):
            layout.addWidget(button(f"Xuất {kind}", lambda _=False, k=kind: self.choose_export(result, directory, student, k)))
        dialog.exec_()

    def back(self):
        if self.stack.currentWidget() is self.history_view:
            self.stack.setCurrentWidget(self.return_to)
        elif self.sport == "badminton" and self.badminton and self.badminton.currentWidget() in (self.video, self.live):
            self.badminton.currentWidget().back()
        elif self.sprint:
            self.sprint.setCurrentIndex(2)

    def export_finished(self, path):
        self.status(translate("Đã xuất báo cáo") + " · " + str(path))
        if self.sprint and self.sprint.result:
            job_uid = getattr(self, "export_uid", None)
            if job_uid == self.sprint.result.data["session_uid"]:
                self.sprint.exported = True

    def choose_export(self, result, directory, student, requested=None, options=None):
        if not self.export_job.busy:
            self.export_uid = result["session_uid"]
            super().choose_export(result, directory, student, requested, options)

    def closeEvent(self, event):
        jobs = [self.export_job, self.health_job]
        if self.sprint:
            jobs.extend((self.sprint.job, self.sprint.yaml_job))
        if self.badminton:
            jobs.extend((self.video.job, self.live.job, self.references.job, self.references.cfg_job, self.aggregate.job))
        if any(job.busy for job in jobs[2:]) and QMessageBox.question(
                self, translate("Tác vụ đang chạy"), translate("Dừng tác vụ đang chạy và đóng ứng dụng?"),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            event.ignore()
            return
        for job in jobs:
            job.shutdown()
        if self.sprint:
            self.sprint.close_players()
        if self.badminton:
            self.video.close_players()
            self.live.close_players()
            self.lookup.close_players()
        if self.history_view:
            self.history_view.player.release()
        event.accept()

