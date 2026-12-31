from PyQt5 import sip
from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QPainter
from PyQt5.QtWidgets import QApplication, QDialog, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from .common import button, label


ZOOM_LEVELS = (.5, .75, 1., 1.25, 1.5, 2., 3., 4.)


class MediaSurface(QWidget):
    zoom_changed = pyqtSignal(float)
    activated = pyqtSignal()

    def __init__(self, text="Chưa chọn video"):
        super().__init__()
        self.setMinimumSize(200, 150)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.ClickFocus)
        self.image = QImage()
        self.message = text
        self.background = QColor("#0c1626")
        self.zoom = None
        self.center = QPointF(.5, .5)
        self.drag = None

    def sizeHint(self):
        return QSize(440, 245)

    def put(self, image):
        self.image = image
        self.redraw()

    def empty(self, message):
        self.image = QImage()
        self.message = message
        self.redraw()

    @property
    def scale_factor(self):
        if self.zoom is not None:
            return self.zoom
        if self.image.isNull():
            return 1.
        return min(self.width() / self.image.width(), self.height() / self.image.height())

    def image_rect(self):
        if self.image.isNull():
            return QRectF()
        w, h = self.image.width() * self.scale_factor, self.image.height() * self.scale_factor
        x = self._offset(self.width(), w, self.center.x())
        y = self._offset(self.height(), h, self.center.y())
        return QRectF(x, y, w, h)

    @staticmethod
    def _offset(view, image, anchor):
        if image <= view:
            return (view - image) / 2
        return min(0, max(view - image, view / 2 - anchor * image))

    def redraw(self):
        self.zoom_changed.emit(self.scale_factor)
        self.update()

    def fit(self):
        self.zoom = None
        self.redraw()

    def reset(self):
        self.center = QPointF(.5, .5)
        self.fit()

    def set_zoom(self, factor, anchor=None):
        rect = self.image_rect()
        if rect.isEmpty():
            return
        if anchor is not None:
            px = min(1., max(0., (anchor.x() - rect.x()) / rect.width()))
            py = min(1., max(0., (anchor.y() - rect.y()) / rect.height()))
            self.center = QPointF(px + (self.width() / 2 - anchor.x()) / (self.image.width() * factor),
                                  py + (self.height() / 2 - anchor.y()) / (self.image.height() * factor))
        self.zoom = factor
        self._clamp_center()
        self.redraw()

    def step(self, direction, anchor=None):
        zoom = self.scale_factor
        if direction > 0:
            next_zoom = next((v for v in ZOOM_LEVELS if v > zoom + .0001), None)
        else:
            next_zoom = next((v for v in reversed(ZOOM_LEVELS) if v < zoom - .0001), None)
        if next_zoom is not None:
            self.set_zoom(next_zoom, anchor)

    def _clamp_center(self):
        rect = self.image_rect()
        if rect.isEmpty():
            return
        self.center = QPointF((self.width() / 2 - rect.x()) / rect.width(),
                              (self.height() / 2 - rect.y()) / rect.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.background)
        if self.image.isNull():
            painter.setPen(QColor("#b7c9e4"))
            painter.drawText(self.rect().adjusted(10, 10, -10, -10), Qt.AlignCenter | Qt.TextWordWrap, self.message)
        else:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(self.image_rect(), self.image, QRectF(self.image.rect()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.redraw()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier and not self.image.isNull() and event.angleDelta().y():
            self.step(1 if event.angleDelta().y() > 0 else -1, event.posF())
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            if event.key() == Qt.Key_0:
                self.reset()
                return
            if event.key() in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
                self.step(-1 if event.key() == Qt.Key_Minus else 1)
                return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        rect = self.image_rect()
        if event.button() == Qt.LeftButton and (rect.width() > self.width() or rect.height() > self.height()):
            self.drag = event.localPos()
            self._clamp_center()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            position = event.localPos()
            diff = position - self.drag
            rect = self.image_rect()
            if not rect.isEmpty():
                self.center -= QPointF(diff.x() / rect.width(), diff.y() / rect.height())
                self._clamp_center()
                self.update()
            self.drag = position

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag = None
            self.unsetCursor()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and not self.image.isNull():
            self.activated.emit()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class ZoomTools(QWidget):
    def __init__(self, surface, fullscreen):
        super().__init__()
        from PyQt5.QtWidgets import QMenu

        bar = QHBoxLayout(self)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(5)
        self.out = button("−", lambda: surface.step(-1))
        self.out.setToolTip("Thu nhỏ (Ctrl + −)")
        self.inside = button("+", lambda: surface.step(1))
        self.inside.setToolTip("Phóng to (Ctrl + +)")
        self.factor = button("Vừa khung")
        menu = QMenu(self.factor)
        for value in ZOOM_LEVELS:
            menu.addAction(f"{value:.0%}", lambda checked=False, scale=value: surface.set_zoom(scale))
        self.factor.setMenu(menu)
        self.fit = button("Vừa khung", surface.fit)
        self.actual = button("100%", lambda: surface.set_zoom(1))
        self.actual.setToolTip("Kích thước gốc")
        self.reset = button("Đặt lại", surface.reset)
        self.full = button("Toàn màn hình", fullscreen)
        for item in (self.out, self.factor, self.inside, self.fit, self.actual, self.reset, self.full):
            bar.addWidget(item)
        bar.addStretch()
        surface.zoom_changed.connect(self.set_ratio)

    def set_ratio(self, ratio):
        self.factor.setText(f"{ratio:.0%}")
        self.factor.setToolTip("Chọn mức zoom cố định từ 50% đến 400%")


class FullscreenHost:
    """Move the existing viewer with its decoder and controls into a temporary dialog."""
    def __init__(self, widget, surface=None):
        self.widget = widget
        self.surface = surface
        self.dialog = None

    def toggle(self):
        if self.dialog is not None:
            self.dialog.reject()
            return
        parent = self.widget.parentWidget()
        layout = parent.layout() if parent is not None else None
        if layout is None or layout.indexOf(self.widget) < 0:
            return
        focus = QApplication.focusWidget()
        if focus is not self.widget and (focus is None or not self.widget.isAncestorOf(focus)):
            focus = None
        slot = QWidget(parent)
        slot.setMinimumSize(self.widget.minimumSizeHint())
        layout.replaceWidget(self.widget, slot)
        dialog = QDialog(parent.window())
        dialog.setWindowTitle("Toàn màn hình")
        dialog.setWindowModality(Qt.WindowModal)
        content = QVBoxLayout(dialog)
        content.setContentsMargins(10, 8, 10, 8)
        content.addWidget(self.widget)
        maximum_height = self.surface.maximumHeight() if self.surface is not None else None
        if self.surface is not None:
            self.surface.setMaximumHeight(16777215)
        self.dialog = dialog
        self.widget.show()

        def restore():
            self.dialog = None
            self.widget.setParent(parent)
            layout.replaceWidget(slot, self.widget)
            if self.surface is not None:
                self.surface.setMaximumHeight(maximum_height)
            slot.deleteLater()
            self.widget.show()
            dialog.deleteLater()
            QTimer.singleShot(0, restore_focus)

        def restore_focus():
            if not sip.isdeleted(parent) and parent.isVisible():
                parent.window().activateWindow()
                if focus is not None and not sip.isdeleted(focus):
                    focus.setFocus(Qt.OtherFocusReason)

        dialog.finished.connect(restore)
        dialog.showFullScreen()
        if focus is not None:
            focus.setFocus(Qt.OtherFocusReason)

    def close(self):
        if self.dialog is not None:
            self.dialog.reject()

