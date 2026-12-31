from pathlib import Path
import base64
import csv

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QDialog, QTabWidget, QTextBrowser, QVBoxLayout, QWidget

from .common import button, card, combo, label, scroll, translate
from .image_viewer import ImageItem, ImageViewer
from .video import VideoPlayer


VIDEO_FILTER = "Video (*.mp4 *.mov *.avi *.mkv *.m4v)"


def workspace_panel(title=None):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(16, 15, 16, 15)
    layout.setSpacing(10)
    if title:
        layout.addWidget(label(title, "heading", True))
    return widget, layout


class ReportBrowser(QTextBrowser):
    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = Path(root).resolve()
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.anchorClicked.connect(self.follow)

    def loadResource(self, kind, url):
        if url.scheme() == "data" and kind == self.document().ImageResource:
            header, _, content = url.toString().partition(",")
            if header in ("data:image/png;base64", "data:image/jpeg;base64"):
                try:
                    return QImage.fromData(base64.b64decode(content, validate=True))
                except ValueError:
                    return None
        candidate = url
        if candidate.isRelative():
            candidate = self.document().baseUrl().resolved(url)
        if candidate.isLocalFile() and self.accepted(Path(candidate.toLocalFile())):
            return super().loadResource(kind, candidate)
        return None

    def accepted(self, path):
        resolved = path.resolve()
        return resolved.is_file() and self.root in resolved.parents

    def load(self, path):
        path = Path(path)
        if not self.accepted(path):
            self.setPlainText(translate("Chưa có báo cáo."))
            return
        self.setSource(QUrl.fromLocalFile(str(path.resolve())))

    def follow(self, url):
        url = self.source().resolved(url)
        if not url.isLocalFile():
            return
        path = Path(url.toLocalFile())
        if not self.accepted(path):
            return
        if path.suffix.lower() in (".png", ".jpg", ".jpeg"):
            ImageViewer([ImageItem(path.name, path)], parent=self).exec_()
        elif path.suffix.lower() in (".mp4", ".mov", ".avi"):
            play_clip(self, path)
        elif path.suffix.lower() in (".html", ".htm"):
            self.load(path)


def play_clip(parent, path, speed=1.0):
    dialog = QDialog(parent)
    dialog.setWindowTitle(Path(path).name)
    dialog.resize(910, 625)
    layout = QVBoxLayout(dialog)
    player = VideoPlayer(speed)
    layout.addWidget(player)
    player.load(path)
    try:
        dialog.exec_()
    finally:
        player.release()


def csv_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        headers = next(reader, [])
        return headers, list(reader)


def image_panel(path, title):
    panel, layout = card()
    if path and Path(path).is_file():
        from .media import MediaSurface
        surface = MediaSurface()
        surface.setMinimumHeight(260)
        surface.put(QImage(str(path)))
        show = lambda: ImageViewer([ImageItem(title, Path(path))], parent=panel).exec_()
        surface.activated.connect(show)
        layout.addWidget(surface, 1)
        layout.addWidget(button("Mở ảnh lớn", show), alignment=Qt.AlignLeft)
    else:
        layout.addWidget(label("Chưa có ảnh báo cáo."))
    return panel


def show_archived_report(parent, directory, original=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle(directory.name)
    dialog.resize(1040, 700)
    layout = QVBoxLayout(dialog)
    tabs = QTabWidget()
    layout.addWidget(tabs)
    media, views = workspace_panel()
    variants = [(title, path) for title, path in (("Video gốc", original), ("Video overlay", directory / "overlay.mp4"))
                if path and path.is_file()]
    player = VideoPlayer()
    if variants:
        sources = combo(variants)
        sources.currentIndexChanged.connect(lambda: player.load(sources.currentData(), keep_frame=True))
        views.addWidget(sources)
        views.addWidget(player, 1)
        player.load(variants[0][1])
        tabs.addTab(media, translate("Video"))
    for name, file in (("Dashboard phân tích video", "dashboard.png"), ("Góc theo thời gian", "angles_timeline.png"),
                       ("Chất lượng dữ liệu", "quality.png")):
        if (directory / file).is_file():
            tabs.addTab(scroll(image_panel(directory / file, name)), translate(name))
    browser = ReportBrowser(directory)
    browser.load(directory / "report.html")
    tabs.addTab(browser, translate("Báo cáo đầy đủ"))
    try:
        dialog.exec_()
    finally:
        player.release()

