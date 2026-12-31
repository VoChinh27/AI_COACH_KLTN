import ast
from pathlib import Path

from PyQt5.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QMessageBox, QVBoxLayout, QWidget

from ...core.config_manager import RESOURCE_ROOT, ConfigManager
from ..widgets.common import button, label, scroll, translate
from ..widgets.image_viewer import ImageItem, ImageViewer
from ..widgets.workspace import VIDEO_FILTER, play_clip, workspace_panel


FIGURES = {(0, 0): "camera_position", (0, 1): "framing", (1, 0): "clip_trim", (2, 2): "start_phases"}
SAMPLE = "data/raw_videos/COACH/coach_HLV02_running_v001.mp4"


def guide_sections(root):
    path = root / "gui_app/resources/running_guide.py"
    parsed = ast.parse(path.read_text(encoding="utf-8-sig"))
    node = next(node for node in parsed.body if isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "SECTIONS" for t in node.targets))
    return ast.literal_eval(node.value)


class RunningGuide(QWidget):
    proceed = pyqtSignal()

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.accepted = False
        self.copy = []
        self.figures = []
        body, layout = workspace_panel()
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(7)
        row = QHBoxLayout()
        heading = label("Hướng dẫn xuất phát thấp")
        heading.setObjectName("sprintTitle")
        row.addWidget(heading, 1)
        self.sample_button = button("▸  Xem video mẫu HLV02", self.show_sample)
        self.sample_button.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sample_button.customContextMenuRequested.connect(self.sample_menu)
        row.addWidget(self.sample_button)
        layout.addLayout(row)
        content, sections = workspace_panel()
        sections.setContentsMargins(8, 8, 12, 12)
        sections.setSpacing(9)
        root = window.config.path_for("sprint_root")
        try:
            text = guide_sections(root)
        except (OSError, ValueError, SyntaxError, StopIteration) as error:
            text = ()
            sections.addWidget(label(str(error), "warning", True))
        for i, (heading, *paragraphs) in enumerate(text):
            if i:
                rule = QFrame()
                rule.setFrameShape(QFrame.HLine)
                sections.addWidget(rule)
            title = label(heading[0], wrap=True)
            title.setObjectName("sprintSection")
            self.copy.append((title, heading))
            sections.addWidget(title)
            for j, pair in enumerate(paragraphs):
                paragraph = label(pair[0], wrap=True)
                self.copy.append((paragraph, pair))
                sections.addWidget(paragraph)
                if (key := FIGURES.get((i, j))) is not None:
                    original = root / "gui_app/resources/guide" / (key + ".png")
                    local = RESOURCE_ROOT / "ui/resources/sprint" / (key + ".png")
                    self.figure(sections, original if original.is_file() else local)
        self.scroller = scroll(content)
        self.scroller.viewport().installEventFilter(self)
        scrollbar = self.scroller.verticalScrollBar()
        scrollbar.valueChanged.connect(self.check_end)
        scrollbar.rangeChanged.connect(self.check_end)
        layout.addWidget(self.scroller, 1)
        self.hint = label("", "muted", True)
        layout.addWidget(self.hint)
        footer = QHBoxLayout()
        self.consent = QCheckBox(translate("Tôi đã đọc hết hướng dẫn và đồng ý với điều khoản sử dụng."))
        self.consent.setEnabled(False)
        self.next = button("Tiếp tục đến ① Video & Cấu hình", self.confirm)
        self.next.setEnabled(False)
        self.consent.toggled.connect(self.next.setEnabled)
        footer.addWidget(self.consent, 1)
        footer.addWidget(self.next)
        layout.addLayout(footer)
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().addWidget(body)
        self.language_changed()

    def figure(self, layout, path):
        if not path.is_file():
            return
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return
        media = FigureLabel(path, self)
        media.setAccessibleName(path.stem)
        self.figures.append((media, pixmap))
        layout.addWidget(media, alignment=Qt.AlignHCenter)

    def eventFilter(self, watched, event):
        if watched is self.scroller.viewport() and event.type() == QEvent.Resize:
            max_width = min(880, max(230, round(event.size().width() * .43)))
            for media, pixmap in self.figures:
                scaled = pixmap.scaledToWidth(min(max_width, pixmap.width()), Qt.SmoothTransformation)
                media.setPixmap(scaled)
                media.setFixedSize(scaled.size())
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.check_end)

    def language_changed(self):
        for item, pair in self.copy:
            item.setText(pair[self.window.locale == "en"])
        self.check_end()

    def check_end(self, *_):
        bar = self.scroller.verticalScrollBar()
        if not self.accepted and self.isVisible() and bar.value() == bar.maximum():
            self.consent.setEnabled(True)
        key = ("Bạn đã xác nhận hướng dẫn cho lượt chấm này." if self.accepted else
               "Hãy xác nhận bên dưới để chuyển sang bước chọn video." if self.consent.isEnabled() else
               "Cuộn đến cuối hướng dẫn để mở ô xác nhận.")
        self.hint.setText(translate(key))

    def confirm(self):
        if self.consent.isChecked() and self.consent.isEnabled():
            self.accepted = True
            self.consent.setEnabled(False)
            self.check_end()
            self.proceed.emit()

    def pick_sample(self):
        path, _ = QFileDialog.getOpenFileName(self, translate("Chọn video mẫu HLV02"), "", VIDEO_FILTER)
        if path:
            self.window.config.save({"sprint_guide_video": path})
            self.show_sample()

    def sample_menu(self, position):
        menu = QMenu(self.sample_button)
        menu.addAction(translate("Chọn đường dẫn HLV02…"), self.pick_sample)
        menu.exec_(self.sample_button.mapToGlobal(position))

    def show_sample(self):
        stored = self.window.config.values.get("sprint_guide_video")
        path = ConfigManager.resolve(stored) if stored else self.window.config.path_for("sprint_root") / SAMPLE
        if path.is_file():
            play_clip(self, path, self.window.config.values["play_speed"])
        elif QMessageBox.question(self, translate("Video mẫu HLV02"),
                                  translate("Thiếu video mẫu HLV02. Chọn đường dẫn khi bạn có video gốc."),
                                  QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Ok:
            self.pick_sample()


class FigureLabel(QLabel):
    def __init__(self, path, parent):
        super().__init__(parent)
        self.path = path
        self.setCursor(Qt.PointingHandCursor)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            ImageViewer([ImageItem(self.path.stem, self.path)], parent=self.window()).exec_()
        else:
            super().mouseDoubleClickEvent(event)

