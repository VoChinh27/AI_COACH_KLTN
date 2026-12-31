from dataclasses import dataclass
from pathlib import Path
import shutil

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QImageReader, QKeySequence
from PyQt5.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QMessageBox, QShortcut, QVBoxLayout, QWidget

from .common import button, label
from .media import MediaSurface, ZoomTools


def open_image_files(parent):
    paths, _ = QFileDialog.getOpenFileNames(parent, "Mở ảnh", "", "Hình ảnh (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)")
    if paths:
        ImageViewer([ImageItem(Path(p).name, Path(p)) for p in paths], parent=parent).exec_()


@dataclass
class ImageItem:
    title: str
    path: Path | None = None
    image: QImage | None = None

    def load(self):
        if self.path is not None:
            reader = QImageReader(str(self.path))
            reader.setAutoTransform(True)
            return reader.read()
        return self.image if self.image is not None else QImage()

    def save(self, path, image):
        if self.path is not None:
            if path.resolve() != self.path.resolve():
                shutil.copyfile(self.path, path)
        elif not image.save(str(path), "PNG"):
            raise OSError("Không ghi được ảnh PNG.")


class ImageViewer(QDialog):
    def __init__(self, images, index=0, parent=None):
        super().__init__(parent)
        self.images = list(images)
        self.index = 0
        self.setWindowTitle("Trình xem hình ảnh")
        self.resize(910, 690)
        self.surface = MediaSurface("Chưa có ảnh")
        self.caption = label("", "section", True)
        self.size_text = label("", "muted")
        self.tools = ZoomTools(self.surface, self.fullscreen)
        self.previous = button("Ảnh trước", lambda: self.select(self.index - 1))
        self.next = button("Ảnh sau", lambda: self.select(self.index + 1))
        self.save = button("Lưu ảnh…", self.save_image)
        self.save.setEnabled(False)
        controls = QHBoxLayout()
        for child in (self.previous, self.next, self.save, self.size_text):
            controls.addWidget(child)
        controls.addStretch()
        body = QVBoxLayout(self)
        body.addWidget(self.caption)
        body.addWidget(self.surface, 1)
        body.addWidget(self.tools)
        body.addLayout(controls)
        self.shortcuts = []
        for key, action in (("Esc", self.escape), ("F", self.fullscreen), ("Left", lambda: self.select(self.index - 1)),
                            ("Right", lambda: self.select(self.index + 1)), ("Ctrl++", lambda: self.surface.step(1)),
                            ("Ctrl+=", lambda: self.surface.step(1)), ("Ctrl+-", lambda: self.surface.step(-1)),
                            ("Ctrl+0", self.surface.reset)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
            self.shortcuts.append(shortcut)
        self.was_maximized = False
        self.select(index)

    def select(self, index):
        if not 0 <= index < len(self.images):
            return
        self.index = index
        item = self.images[index]
        image = item.load()
        self.caption.setText(item.title)
        self.surface.reset()
        self.surface.put(image)
        if image.isNull():
            self.surface.empty("Không đọc được ảnh")
        self.size_text.setText(f"{image.width()} × {image.height()} px  ·  {index + 1}/{len(self.images)}"
                               if not image.isNull() else "Không có ảnh")
        self.save.setEnabled(not image.isNull())
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(index + 1 < len(self.images))

    def fullscreen(self):
        if self.isFullScreen():
            self.showMaximized() if self.was_maximized else self.showNormal()
        else:
            self.was_maximized = self.isMaximized()
            self.showFullScreen()

    def escape(self):
        if self.isFullScreen():
            self.fullscreen()
        else:
            self.reject()

    def save_image(self):
        item = self.images[self.index]
        source = item.path
        suffix = source.suffix if source else ".png"
        selected, _ = QFileDialog.getSaveFileName(self, "Lưu ảnh gốc", source.name if source else "bieu-do.png", f"Ảnh (*{suffix})")
        if not selected:
            return
        path = Path(selected)
        if path.suffix.casefold() != suffix.casefold():
            path = path.with_name(path.name + suffix)
        try:
            item.save(path, self.surface.image)
        except OSError as error:
            QMessageBox.warning(self, "Không lưu được ảnh", str(error))

