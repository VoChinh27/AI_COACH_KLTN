from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QWidget


COLORS = ("#2b6dec", "#178f8b", "#9a6ae0", "#b98226")
SPRINT_COLORS = {"Vào chỗ": "#b4b4b4", "Sẵn sàng": "#ffdc00", "Bộc phát": "#ff8c00", "Chạy lao": "#50dc50"}
TRACK = "#8999B1"


class Timeline(QWidget):
    seek = pyqtSignal(int)
    boundary_selected = pyqtSignal(int)
    boundary_moved = pyqtSignal(int, int)

    def __init__(self, editable=False):
        super().__init__()
        self.setMinimumHeight(66)
        self.setMouseTracking(True)
        self.editable = editable
        self.total = 1
        self.frame = 0
        self.spans = []
        self.markers = []
        self.boundaries = []
        self.dragged = None
        self.preview = None
        self.selected = 0
        self.sprint = False
        self.confidence = []

    def x_for(self, f):
        return 14 + int((self.width() - 28) * f / max(1, self.total))

    def f_for(self, x):
        return max(0, min(self.total, round(self.total * (x - 14) / max(1, self.width() - 28))))

    def show_frame(self, frame):
        self.frame = frame
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.sprint:
            self.paint_sprint(p)
            return
        p.fillRect(14, 24, max(1, self.width() - 28), 18, QColor(TRACK))
        for i, (start, end, _, scored) in enumerate(self.spans):
            x = self.x_for(start)
            p.fillRect(x, 24, max(1, self.x_for(end + 1) - x), 18, QColor(COLORS[i % 4] if scored else "#A2AAB7"))
        for frame in self.markers:
            p.setPen(QPen(QColor("#E0565B"), 2))
            p.drawLine(self.x_for(frame), 20, self.x_for(frame), 47)
        for i, value in enumerate(self.boundaries):
            x = self.x_for(self.preview if self.dragged == i and self.preview is not None else value)
            p.setPen(QPen(QColor("#2b6dec" if i == self.selected else TRACK), 3))
            p.drawLine(x, 14, x, 51)
            p.drawText(x - 5, 12, str(i + 1))
        p.setPen(QPen(self.palette().text().color(), 2))
        x = self.x_for(self.frame)
        p.drawLine(x, 22, x, 53)
        p.drawText(14, 64, "0")
        p.drawText(self.width() - 81, 64, f"{self.total} frame")

    def paint_sprint(self, painter):
        middle = self.height() // 2
        for start, end, name, _ in self.spans:
            x = self.x_for(start)
            painter.fillRect(x, middle - 12, max(1, self.x_for(end + 1) - x), 24,
                             QColor(SPRINT_COLORS.get(name, TRACK)))
        for i, value in enumerate(self.boundaries):
            confidence = self.confidence[i] if i < len(self.confidence) else None
            color = "#89919b" if confidence is None else "#218250" if confidence >= .85 else "#bd801c" if confidence >= .6 else "#c13430"
            x = self.x_for(self.preview if self.dragged == i and self.preview is not None else value)
            painter.setPen(QPen(QColor(color), 3))
            painter.drawLine(x, middle - 20, x, middle + 20)
        x = self.x_for(self.frame)
        painter.setPen(QPen(self.palette().text().color(), 1))
        painter.drawLine(x, 4, x, self.height() - 4)

    def mousePressEvent(self, event):
        if self.editable and self.boundaries and (self.sprint or event.y() <= 24):
            nearest = min(range(len(self.boundaries)), key=lambda i: (abs(self.x_for(self.boundaries[i]) - event.x()), i != self.selected))
            if abs(self.x_for(self.boundaries[nearest]) - event.x()) <= 15:
                self.dragged = nearest
                self.boundary_selected.emit(nearest)
                return
        self.seek.emit(min(self.total - 1, self.f_for(event.x())))

    def mouseMoveEvent(self, event):
        frame = self.f_for(event.x())
        if self.dragged is not None:
            self.preview = frame
            self.update()
            return
        matching = [name for a, b, name, _ in self.spans if a <= frame <= b]
        self.setToolTip(" · ".join(matching) if matching else f"Frame {frame}")

    def mouseReleaseEvent(self, event):
        if self.dragged is not None:
            index = self.dragged
            self.dragged, self.preview = None, None
            self.boundary_moved.emit(index, self.f_for(event.x()))

