from pathlib import Path

import cv2
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QKeySequence
from PyQt5.QtWidgets import QHBoxLayout, QMenu, QShortcut, QSlider, QVBoxLayout, QWidget

from .common import button, combo, label, translate
from .media import FullscreenHost, MediaSurface, ZOOM_LEVELS, ZoomTools


def to_qimage(frame):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    height, width, _ = rgb.shape
    return QImage(rgb.data, width, height, rgb.strides[0], QImage.Format_RGB888).copy()


VideoSurface = MediaSurface


class VideoPlayer(QWidget):
    frame_changed = pyqtSignal(int)
    error = pyqtSignal(str)

    def __init__(self, speed=1.0, *, compact=False):
        super().__init__()
        self.compact = compact
        self.cap = None
        self.path = None
        self.count, self.fps, self.frame = 0, 30, 0
        self.pauses, self.triggered = [], set()
        self.auto_pause = False
        self.resume_delay = None
        self.frame_overlay = None
        self.resume_timer = QTimer(self)
        self.resume_timer.setSingleShot(True)
        self.resume_timer.timeout.connect(self.toggle)
        self.surface = VideoSurface()
        self.fullscreen = FullscreenHost(self, self.surface)
        self.zoom_tools = None if compact else ZoomTools(self.surface, self.toggle_fullscreen)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.valueChanged.connect(self.seek)
        self.play_button = button("Phát", self.toggle)
        self.previous = button("‹ Frame", lambda: self.seek(self.frame - 1))
        self.after = button("Frame ›", lambda: self.seek(self.frame + 1))
        self.speed = combo([(f"{value:g}×", value) for value in (.25, .5, 1.0, 2.0)])
        self.speed.setMinimumContentsLength(4)
        self.speed.setCurrentIndex(max(0, self.speed.findData(speed)))
        self.speed.currentIndexChanged.connect(self.update_timer)
        self.clock = label("0.0s / 0.0s" if compact else "—", "" if compact else "muted")
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.surface, 1)
        if compact:
            column.addLayout(self.compact_controls())
        else:
            column.addWidget(self.zoom_tools)
            column.addWidget(self.slider)
            bar = QHBoxLayout()
            for widget in (self.play_button, self.previous, self.after, self.speed, self.clock):
                bar.addWidget(widget)
            bar.addStretch()
            column.addLayout(bar)
        self.controls(False)
        self.shortcuts = []
        self.shortcut("Space", self.toggle, playback=True)
        self.shortcut("Left", lambda: self.step_frame(-1), playback=True)
        self.shortcut("Right", lambda: self.step_frame(1), playback=True)
        if compact:
            self.shortcut("Shift+Left", lambda: self.step_frame(-10), playback=True)
            self.shortcut("Shift+Right", lambda: self.step_frame(10), playback=True)
        self.shortcut("F", self.toggle_fullscreen)
        self.shortcut("Ctrl++", lambda: self.surface.step(1))
        self.shortcut("Ctrl+=", lambda: self.surface.step(1))
        self.shortcut("Ctrl+-", lambda: self.surface.step(-1))
        self.shortcut("Ctrl+0", self.surface.reset)

    def compact_controls(self):
        self.surface.background = QColor("#000000")
        self.speed.setParent(self)
        self.speed.hide()
        controls = QHBoxLayout()
        for item, glyph, name in ((self.previous, "⏮", "Khung trước"), (self.play_button, "⏯", "Phát"),
                                  (self.after, "⏭", "Khung tiếp theo")):
            item.setText(glyph)
            item.setToolTip(translate(name))
            item.setAccessibleName(translate(name))
            item.setProperty("transport", "true")
            item.setFixedWidth(43)
            controls.addWidget(item)
        controls.addWidget(self.slider, 1)
        self.clock.setMinimumWidth(87)
        controls.addWidget(self.clock)
        self.view_tools = button("⋯")
        self.view_tools.setProperty("transport", "true")
        self.view_tools.setToolTip(translate("Công cụ video"))
        self.view_tools.setAccessibleName(translate("Công cụ video"))
        menu = QMenu(self.view_tools)
        menu.addAction(translate("Vừa khung"), self.surface.fit)
        for factor in ZOOM_LEVELS:
            menu.addAction(f"{factor:.0%}", lambda _checked=False, value=factor: self.surface.set_zoom(value))
        menu.addAction(translate("Đặt lại"), self.surface.reset)
        menu.addAction(translate("Toàn màn hình"), self.toggle_fullscreen)
        speed = menu.addMenu(translate("Tốc độ video"))
        for index in range(self.speed.count()):
            speed.addAction(self.speed.itemText(index), lambda _checked=False, value=index: self.speed.setCurrentIndex(value))
        self.view_tools.setMenu(menu)
        controls.addWidget(self.view_tools)
        return controls

    def shortcut(self, key, action, playback=False):
        shortcut = QShortcut(QKeySequence(key), self.surface if playback else self)
        shortcut.setContext(Qt.WidgetShortcut if playback else Qt.WidgetWithChildrenShortcut)

        def activate():
            if self.cap is not None:
                action()

        shortcut.activated.connect(activate)
        self.shortcuts.append(shortcut)

    def toggle_fullscreen(self):
        self.surface.setFocus(Qt.OtherFocusReason)
        self.fullscreen.toggle()

    def step_frame(self, delta):
        if not self.timer.isActive():
            self.seek(self.frame + delta)

    def controls(self, enabled):
        for item in (self.slider, self.play_button, self.previous, self.after, self.speed):
            item.setEnabled(enabled)
        if self.zoom_tools:
            self.zoom_tools.setEnabled(enabled)
        else:
            self.view_tools.setEnabled(enabled)

    def load(self, path, keep_frame=False):
        prior = self.frame if keep_frame else 0
        playing = keep_frame and self.timer.isActive()
        if not keep_frame:
            self.surface.reset()
            self.triggered.clear()
        self.release_capture()
        if not path or not Path(path).is_file():
            self.surface.empty("Không tìm thấy video")
            return False
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            self.release()
            self.surface.empty("Không đọc được video")
            return False
        self.path = Path(path)
        self.count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
        self.slider.setRange(0, max(0, self.count - 1))
        self.controls(True)
        self.seek(prior)
        if playing and self.frame < self.count - 1:
            self.toggle()
        return True

    def update_timer(self):
        self.timer.setInterval(max(5, round(1000 / (self.fps * (self.speed.currentData() or 1)))))

    def toggle(self):
        if not self.cap:
            return
        self.resume_timer.stop()
        if self.timer.isActive():
            self.pause()
            return
        if self.frame >= self.count - 1:
            self.triggered.clear()
            self.seek(0)
        self.update_timer()
        self.timer.start()
        self.play_button.setText("⏸" if self.compact else translate("Tạm dừng"))
        self.play_button.setAccessibleName(translate("Tạm dừng"))

    def pause(self):
        self.timer.stop()
        self.resume_timer.stop()
        self.play_button.setText("⏯" if self.compact else translate("Phát"))
        self.play_button.setAccessibleName(translate("Phát"))

    def advance(self):
        if self.frame + 1 >= self.count:
            self.pause()
            return
        if not self.read_frame(self.frame + 1, sequential=True):
            return
        if self.auto_pause and self.frame in self.pauses and self.frame not in self.triggered:
            self.triggered.add(self.frame)
            self.pause()
            if self.resume_delay:
                self.resume_timer.start(round(self.resume_delay * 1000))

    def seek(self, index):
        if self.cap:
            self.pause()
            target = max(0, min(self.count - 1, index))
            self.triggered = {i for i in self.triggered if i <= target}
            self.read_frame(target)

    def read_frame(self, index, sequential=False):
        if not sequential:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, frame = self.cap.read()
        if not ok:
            self.pause()
            self.error.emit(f"Không đọc được frame {index}.")
            return False
        self.frame = index
        self.surface.put(to_qimage(self.frame_overlay(frame, index) if self.frame_overlay else frame))
        if self.compact:
            self.clock.setText(f"{index / self.fps:.1f}s / {self.count / self.fps:.1f}s")
            self.clock.setToolTip(f"{index + 1}/{self.count}")
        else:
            self.clock.setText(f"{index / self.fps:.2f} s  ·  {index + 1}/{self.count}")
        self.slider.blockSignals(True)
        self.slider.setValue(index)
        self.slider.blockSignals(False)
        self.frame_changed.emit(index)
        return True

    def release(self):
        self.fullscreen.close()
        self.release_capture()

    def release_capture(self):
        self.pause()
        if self.cap is not None:
            self.cap.release()
        self.cap = self.path = None
        self.controls(False)
        self.clock.setText("0.0s / 0.0s" if self.compact else "—")

