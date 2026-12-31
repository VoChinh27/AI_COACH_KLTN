from math import ceil, isfinite

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QWidget


PALETTE = ("#2b6dec", "#178f8b", "#944fd3", "#c08427", "#c84463", "#5285b1")


class Plot(QWidget):
    def __init__(self, minimum=144):
        super().__init__()
        self.setMinimumHeight(minimum)
        self.setMouseTracking(True)
        self.series = []
        self.kind = "line"
        self.ceiling = None
        self.points = []

    def show_data(self, series, kind="line", ceiling=None, limits=None):
        self.series = series
        self.kind = kind
        self.ceiling = ceiling
        self.limits = limits
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        fg = self.palette().text().color()
        painter.setPen(fg)
        present = [v for _, entries in self.series for _, v in entries if v is not None and isfinite(v)]
        self.points = []
        if not present:
            painter.drawText(self.rect(), Qt.AlignCenter, "Chưa có dữ liệu")
            return
        width, height = max(1, self.width() - 56), max(1, self.height() - 48)
        peak = max(present + ([self.limits[1]] if self.limits else []))
        count_axis = self.kind == "bar" and self.ceiling is None and all(float(v).is_integer() for v in present)
        tick_count = min(4, max(1, int(peak))) if count_axis else 4
        max_val = (ceil(max(1, peak) / tick_count) * tick_count if count_axis else self.ceiling or peak * 1.08 or 1)
        min_val = min(0, min(present), self.limits[0] if self.limits else 0)
        if max_val <= min_val:
            max_val = min_val + 1
        def y_at(value):
            return 9 + height * (max_val - value) / (max_val - min_val)
        if self.limits:
            top, bottom = y_at(self.limits[1]), y_at(self.limits[0])
            painter.fillRect(40, int(top), width, max(1, int(bottom - top)), QColor(58, 162, 131, 55))
        for i in range(tick_count + 1):
            yy = int(9 + height * i / tick_count)
            painter.setPen(QColor(133, 151, 178, 85))
            painter.drawLine(39, yy, 40 + width, yy)
            painter.setPen(fg)
            painter.drawText(0, yy + 4, f"{max_val - (max_val - min_val) * i / tick_count:.3g}")
        for group, (name, entries) in enumerate(self.series):
            color = QColor(PALETTE[group % len(PALETTE)])
            old = None
            n = len(entries)
            for index, (key, value) in enumerate(entries):
                if value is None or not isfinite(value):
                    old = None
                    continue
                xx = 40 + width * (index + .5) / max(1, n)
                yy = y_at(value)
                point = QPointF(xx, yy)
                if self.kind == "bar":
                    baseline = y_at(0)
                    painter.fillRect(int(xx - width / n * .24), int(min(yy, baseline)), max(2, int(width / n * .48)),
                                     max(1, int(abs(baseline - yy))), color)
                else:
                    painter.setPen(QPen(color, 2))
                    if old is not None:
                        painter.drawLine(old, point)
                    if n < 100:
                        painter.setBrush(color)
                        painter.drawEllipse(point, 3, 3)
                    old = point
                self.points.append((xx, yy, f"{name} · {key}  {value:.3g}"))
                if group == 0 and (n <= 6 or index in (0, n - 1)):
                    painter.setPen(fg)
                    metrics = painter.fontMetrics()
                    key = metrics.elidedText(str(key), Qt.ElideRight, max(16, int(width / min(6, n)) - 8))
                    label_start = int(xx - metrics.horizontalAdvance(key) / 2)
                    painter.drawText(label_start, 25 + height, key)
            if len(self.series) > 1:
                painter.setPen(color)
                painter.drawText(43 + (width // len(self.series)) * group, self.height() - 4, name[:23])

    def mouseMoveEvent(self, event):
        if self.points:
            px, py = event.x(), event.y()
            closest = min(self.points, key=lambda p: (px - p[0]) ** 2 + (py - p[1]) ** 2)
            self.setToolTip(closest[2])

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and self.points:
            from .image_viewer import ImageItem, ImageViewer

            ImageViewer([ImageItem(self.accessibleName() or "Biểu đồ", image=self.grab().toImage())], parent=self).exec_()

