from pathlib import Path
import sqlite3
import sys

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                             QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                             QPlainTextEdit, QStackedWidget, QStyle, QVBoxLayout, QWidget)

from ..core.config_manager import ConfigManager, read_json
from ..core.result_schema import artifact_path, dumps
from ..database.connection import Database
from ..database.repositories import get_session, save_person
from ..services.analysis_service import save_analysis
from ..workers.qt_process import ProcessJob
from .i18n import ENGLISH
from .pages.analysis import AnalysisPage
from .pages.catalog import Dashboard, ProgressPage, SessionList
from .pages.people import PeoplePage
from .pages.result import ResultPage
from .pages.settings_reference import ReferencePage, SettingsPage
from .pages.verification import VerificationPage
from .styles.theme import apply_theme
from .widgets.common import button, label, scroll


APP_NAME = "AI Personal Sports Coach Desktop"
MENU = ("Tổng quan", "Phân tích mới", "Học viên", "Huấn luyện viên", "Lịch sử",
        "Tiến bộ", "Chuẩn kỹ thuật", "Báo cáo", "Cài đặt", "Kiểm định AI")
ICONS = (QStyle.SP_ComputerIcon, QStyle.SP_MediaPlay, QStyle.SP_DirHomeIcon, QStyle.SP_DirIcon,
         QStyle.SP_FileDialogDetailedView, QStyle.SP_ArrowUp, QStyle.SP_DriveHDIcon,
         QStyle.SP_FileIcon, QStyle.SP_FileDialogContentsView, QStyle.SP_DialogApplyButton)


class MainWindow(QMainWindow):
    def __init__(self, config=None):
        super().__init__()
        self.config = config or ConfigManager()
        self.locale = self.config.values["language"]
        self.db = Database(self.config.path_for("data_dir"))
        self.health = {}
        self.health_pending = False
        self.closing = False
        self.last_tab = 0
        self.setWindowTitle(f"{APP_NAME} V1.1")
        self.setMinimumSize(990, 680)
        self.resize(1380, 900)
        self.health_job = ProcessJob(self)
        self.health_job.result.connect(self.health_checked)
        self.health_job.failed.connect(self.health_failed)
        self.health_job.idle.connect(self.health_idle)
        self.export_job = ProcessJob(self)
        self.export_job.result.connect(lambda path: self.status(f"Đã xuất {path}"))
        self.export_job.failed.connect(lambda error: self.message("Xuất báo cáo thất bại", error))
        self.build()
        self.apply_theme()
        QTimer.singleShot(0, self.check_health)

    def tr_text(self, vn):
        return ENGLISH.get(vn, vn) if self.locale == "en" else vn

    def build(self):
        QApplication.instance().setProperty("ui_language", self.locale)
        wrapper = QWidget()
        shell = QHBoxLayout(wrapper)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(218)
        left = QVBoxLayout(sidebar)
        left.setContentsMargins(13, 20, 13, 13)
        left.setSpacing(15)
        brand = QHBoxLayout()
        icon = label("AI")
        icon.setObjectName("brandMark")
        icon.setAlignment(Qt.AlignCenter)
        icon.setFixedSize(42, 42)
        name = label("Personal Sports\nCoach Desktop")
        name.setObjectName("brand")
        brand.addWidget(icon)
        brand.addWidget(name, 1)
        left.addLayout(brand)
        self.menu = QListWidget()
        self.menu.setObjectName("navigation")
        self.menu.setSpacing(0)
        self.menu.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for key, icon in zip(MENU, ICONS):
            item = QListWidgetItem(self.style().standardIcon(icon), self.tr_text(key))
            self.menu.addItem(item)
        left.addWidget(self.menu, 1)
        left.addWidget(self.make_toggle())
        shell.addWidget(sidebar)

        content = QWidget()
        content.setObjectName("content")
        frame = QVBoxLayout(content)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setSpacing(0)
        header = QFrame()
        header.setObjectName("header")
        top = QHBoxLayout(header)
        top.setContentsMargins(24, 13, 20, 12)
        self.heading = label("", "heading")
        top.addWidget(self.heading)
        top.addStretch()
        self.health_badge = label("", "muted")
        top.addWidget(self.health_badge)
        frame.addWidget(header)
        self.stack = QStackedWidget()
        frame.addWidget(self.stack, 1)
        shell.addWidget(content, 1)

        self.analysis = AnalysisPage(self)
        self.analysis.result_ready.connect(self.open_unsaved)
        self.dashboard = Dashboard(self)
        self.references = ReferencePage(self)
        self.settings = SettingsPage(self)
        self.verification = VerificationPage(self)
        self.pages = [self.dashboard, self.analysis, PeoplePage(self, "students"), PeoplePage(self, "coaches"),
                      SessionList(self), ProgressPage(self), self.references, SessionList(self, reports=True), self.settings,
                      self.verification]
        self.view = None
        for child in self.pages:
            self.stack.addWidget(scroll(child) if child is self.analysis else child)
        self.menu.currentRowChanged.connect(self.navigate)
        self.setCentralWidget(wrapper)
        self.navigate(self.last_tab)

    def make_toggle(self):
        self.toggle = button("", self.switch_theme)
        self.toggle.setObjectName("themeToggle")
        return self.toggle

    def apply_theme(self):
        dark = self.config.values["theme"] == "dark"
        apply_theme(QApplication.instance(), dark, self.config.values["font_size"])
        self.toggle.setText(self.tr_text("Giao diện sáng" if dark else "Giao diện tối"))

    def switch_theme(self):
        try:
            self.config.save({"theme": "light" if self.config.values["theme"] == "dark" else "dark"})
            self.apply_theme()
            self.settings.refresh()
        except (OSError, ValueError) as exc:
            self.message("Không lưu được chủ đề", str(exc))

    def apply_settings(self, changes):
        if self.analysis.job.busy or self.references.job.busy or self.export_job.busy:
            self.status("Đợi tác vụ hiện tại hoàn thành trước khi đổi thiết lập.")
            return
        old = self.config.values
        storage = ConfigManager.resolve(changes["data_dir"])
        try:
            if any(not changes[key] for key in ("data_dir", "sprint_root", "badminton_root")):
                raise ValueError("Cần nhập thư mục dữ liệu và hai đường dẫn engine.")
            ConfigManager.validate({**old, **changes})
            db = self.db if storage == self.db.storage else Database(storage)
            self.config.save(changes)
            with db.connect() as conn:
                conn.execute("INSERT OR REPLACE INTO app_settings VALUES (?,?)", ("preferences", dumps(self.config.values)))
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.message("Không lưu được thiết lập", str(exc))
            return
        self.analysis.player.release()
        self.verification.job.shutdown()
        self.db, self.locale = db, self.config.values["language"]
        self.build()
        self.apply_theme()
        self.check_health()
        self.status("Đã lưu thiết lập.")

    def navigate(self, row):
        if not 0 <= row < len(self.pages):
            return
        if row != 1:
            self.analysis.player.pause()
        if self.view:
            self.view.player.release()
            self.stack.removeWidget(self.view)
            self.view.deleteLater()
            self.view = None
        self.last_tab = row
        self.menu.blockSignals(True)
        self.menu.setCurrentRow(row)
        self.menu.blockSignals(False)
        self.stack.setCurrentIndex(row)
        self.heading.setText(self.tr_text(MENU[row]))
        self.refresh_data()

    def back(self):
        self.navigate(self.last_tab)

    def open_verification(self, result=None):
        self.navigate(self.pages.index(self.verification))
        if result is not None:
            self.verification.select_result(result)

    def export_verification(self, path, payload):
        if self.export_job.busy:
            self.status("Đang xuất một báo cáo khác.")
            return
        try:
            self.export_job.start("verification_export", {"target": path, "payload": payload}, self.config.values)
            self.status("Đang xuất báo cáo kiểm định…")
        except (ValueError, OSError, RuntimeError) as error:
            self.message("Không thể xuất báo cáo kiểm định", str(error))

    def refresh_data(self):
        current = self.pages[self.last_tab]
        if current is self.analysis:
            self.analysis.refresh_students()
            self.analysis.refresh_environment()
        elif hasattr(current, "refresh"):
            current.refresh()

    def status(self, text):
        self.statusBar().showMessage(str(text), 11000)

    def message(self, title, text):
        QMessageBox.warning(self, self.tr_text(title), self.tr_text(str(text)))

    def check_health(self):
        if self.health_job.busy:
            self.health_pending = True
            return
        self.health_pending = False
        self.health_badge.setText("Đang kiểm tra engine…")
        try:
            self.health_job.start("health", {}, self.config.values)
        except (OSError, RuntimeError) as exc:
            self.health_failed(str(exc))

    def health_checked(self, health):
        if self.health_pending:
            return
        self.health = health
        count = sum(item["ready"] for item in health.values())
        self.health_badge.setText(f"{count}/{len(health)} bài tập sẵn sàng")
        self.dashboard.refresh_health()
        self.analysis.refresh_environment()
        self.settings.refresh_health()
        if self.pages[self.last_tab] is self.verification and self.verification.tabs.currentIndex() == 0:
            self.verification.render_selected()

    def health_failed(self, error):
        self.health_badge.setText("Kiểm tra engine gặp lỗi")
        self.status(error)

    def health_idle(self):
        if self.health_pending and not self.closing:
            QTimer.singleShot(0, self.check_health)

    def edit_person(self, table, person=None):
        person = person or {}
        dialog = QDialog(self)
        dialog.setWindowTitle("Hồ sơ học viên" if table == "students" else "Hồ sơ huấn luyện viên")
        dialog.resize(440, 270)
        form = QFormLayout(dialog)
        code, name = QLineEdit(person.get("code", "")), QLineEdit(person.get("name", ""))
        notes = QPlainTextEdit(person.get("notes", ""))
        form.addRow("Mã", code)
        form.addRow("Họ tên", name)
        form.addRow("Ghi chú", notes)
        actions = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        actions.button(QDialogButtonBox.Save).setText("Lưu")
        actions.button(QDialogButtonBox.Cancel).setText("Hủy")
        actions.accepted.connect(dialog.accept)
        actions.rejected.connect(dialog.reject)
        form.addRow(actions)
        while dialog.exec_():
            try:
                uid = save_person(self.db, table, code.text(), name.text(), notes.toPlainText(), person.get("id"))
            except sqlite3.IntegrityError:
                self.message("Không lưu được hồ sơ", "Mã đã được sử dụng.")
            except (sqlite3.Error, ValueError) as exc:
                self.message("Không lưu được hồ sơ", str(exc))
            else:
                self.refresh_data()
                return uid
        return None

    def open_unsaved(self, uid):
        directory = self.db.storage / "sessions" / uid
        try:
            result = read_json(directory / "report.json")
            student = self.db.rows("SELECT * FROM students WHERE id=?", (result["student_id"],))[0]
            persisted = bool(self.db.rows("SELECT uid FROM sessions WHERE uid=?", (uid,)))
            self.show_result(result, directory, student, persisted)
        except (OSError, ValueError, IndexError) as exc:
            self.message("Không mở được kết quả", str(exc))

    def open_saved(self, uid):
        try:
            self.show_result(*get_session(self.db, uid), True)
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.message("Không mở được phiên", str(exc))

    def show_result(self, result, directory, student, persisted):
        if self.view is not None:
            self.view.player.release()
            self.stack.removeWidget(self.view)
            self.view.deleteLater()
        self.analysis.player.pause()
        self.view = ResultPage(self, result, directory, student, persisted)
        self.stack.addWidget(self.view)
        self.stack.setCurrentWidget(self.view)
        self.heading.setText(self.tr_text("Kết quả phân tích"))

    def persist(self, uid):
        try:
            save_analysis(self.config.values, uid)
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.message("Không lưu được phiên", str(exc))
            return False
        self.status("Đã lưu phiên vào lịch sử.")
        return True

    def choose_export(self, result, directory, student, requested=None, options=None):
        if self.export_job.busy:
            self.status("Đang xuất báo cáo khác.")
            return
        formats = ["PDF", "CSV", "JSON", "PNG"]
        if result["sport"] == "athletics":
            formats.append("TXT")
        elif artifact_path(directory, "report.html"):
            formats.append("HTML")
        if artifact_path(directory, result["artifacts"].get("overlay")):
            formats.append("MP4")
        kind = requested
        if not kind:
            default = self.config.values["export_format"]
            kind, ok = QInputDialog.getItem(self, "Xuất kết quả", "Định dạng", formats,
                                            formats.index(default) if default in formats else 0, editable=False)
            if not ok:
                return
        default_directory = self.db.storage / "reports"
        try:
            default_directory.mkdir(parents=True, exist_ok=True)
            ext = kind.lower()
            path, _ = QFileDialog.getSaveFileName(self, "Lưu báo cáo",
                                                   str(default_directory / f"{result['exercise']}-{result['session_uid'][:8]}.{ext}"),
                                                   f"{kind} (*.{ext})")
            if path:
                if not Path(path).suffix:
                    path += "." + ext
                self.export_job.start("export", {"format": kind, "target": path, "result": result, "directory": str(directory),
                                                 "student": {"code": student["code"], "name": student["name"]}, "options": options},
                                      self.config.values)
                self.status("Đang xuất báo cáo…")
        except (ValueError, OSError, RuntimeError) as exc:
            self.message("Không thể xuất", str(exc))

    def closeEvent(self, event):
        jobs = (self.analysis.job, self.references.job, self.export_job)
        if any(job.busy for job in jobs):
            if QMessageBox.question(self, "Tác vụ đang chạy", "Dừng tác vụ đang chạy và đóng ứng dụng?",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                event.ignore()
                return
        self.closing = True
        for job in (*jobs, self.health_job, self.verification.job):
            job.shutdown()
        if self.view:
            self.view.player.release()
        self.analysis.player.release()
        super().closeEvent(event)


def launch():
    from .sports_window import SportsWindow

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion("1.2")
    app.setStyle("Fusion")
    try:
        window = SportsWindow()
    except (ValueError, OSError, sqlite3.Error) as exc:
        QMessageBox.critical(None, APP_NAME, str(exc))
        return 1
    window.show()
    return app.exec_()

