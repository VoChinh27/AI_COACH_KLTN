from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QDialog, QHBoxLayout, QLineEdit, QShortcut, QSpinBox, QVBoxLayout, QWidget

from ...core.result_schema import session_uid
from ...workers.camera_worker import CameraWorker
from ..widgets.common import button, label, translate
from ..widgets.video import VideoSurface
from ..widgets.media import FullscreenHost, ZoomTools


class CameraDialog(QDialog):
    def __init__(self, storage, parent=None, allow_stream=False, feedback=None):
        super().__init__(parent)
        self.setWindowTitle(translate("Quay video tập luyện"))
        self.resize(670, 490)
        target = storage / "videos"
        target.mkdir(parents=True, exist_ok=True)
        self.path = target / f"camera-{session_uid()}.mp4"
        self.worker = None
        self.feedback = feedback
        self.recorded = False
        self.surface = VideoSurface("Chọn số camera và mở xem trước")
        preview = QWidget()
        viewer = QVBoxLayout(preview)
        viewer.setContentsMargins(0, 0, 0, 0)
        self.fullscreen = FullscreenHost(preview)
        viewer.addWidget(self.surface, 1)
        viewer.addWidget(ZoomTools(self.surface, self.fullscreen.toggle))
        self.number = QSpinBox()
        self.number.setRange(0, 15)
        self.stream = QLineEdit() if allow_stream else None
        self.duration = QSpinBox()
        self.duration.setRange(10, 300)
        self.duration.setValue(120)
        self.duration.setSuffix(" s")
        if self.stream:
            self.stream.setPlaceholderText("HTTP/RTSP · ví dụ http://192.168.1.5:8080/video")
        notice = ("Đang tải phản hồi khung xương. Đưa toàn thân vào khung hình." if feedback else
                  "Phân tích sau khi ghi hình.")
        self.notice = label(notice, "muted", True)
        self.opener = button("Mở camera", self.open_camera)
        self.record = button("Bắt đầu quay", self.start_record, True)
        self.stop = button("Dừng và lưu", self.stop_record)
        self.record.setEnabled(False)
        self.stop.setEnabled(False)
        controls = QHBoxLayout()
        for item in (label("Camera"), self.number, self.opener, self.record, self.stop):
            controls.addWidget(item)
        layout = QVBoxLayout(self)
        layout.addWidget(preview, 1)
        layout.addWidget(self.notice)
        if self.stream:
            source = QHBoxLayout()
            source.addWidget(self.stream, 1)
            source.addWidget(label("Thời gian quay tối đa"))
            source.addWidget(self.duration)
            layout.addLayout(source)
            QShortcut(QKeySequence("Space"), self, activated=self.toggle_recording)
            QShortcut(QKeySequence("Q"), self, activated=self.reject)
        layout.addLayout(controls)

    def open_camera(self):
        source = self.stream.text().strip() if self.stream else ""
        if source and not source.lower().startswith(("http://", "https://", "rtsp://")):
            self.notice.setText("Nhập URL camera HTTP, HTTPS hoặc RTSP.")
            return
        self.worker = CameraWorker(source or self.number.value(), self.path, self,
                                   max_seconds=self.duration.value() if self.stream else None,
                                   feedback=self.feedback)
        self.worker.preview.connect(self.new_frame)
        self.worker.ready.connect(self.camera_ready)
        self.worker.elapsed.connect(lambda value: self.notice.setText(f"Đang quay  {value:.1f} giây"))
        self.worker.failed.connect(self.notice.setText)
        self.worker.feedback_status.connect(self.notice.setText)
        self.worker.finished.connect(self.camera_closed)
        self.opener.setEnabled(False)
        self.number.setEnabled(False)
        if self.stream:
            self.stream.setEnabled(False)
            self.duration.setEnabled(False)
        self.worker.start()

    def new_frame(self, image):
        self.surface.put(image)
        if self.worker and not self.worker.record.is_set():
            self.record.setEnabled(True)

    def camera_ready(self):
        if self.feedback:
            self.notice.setText("Đã mở camera · đang chờ khung xương và phản hồi tư thế…")

    def start_record(self):
        self.record.setEnabled(False)
        self.stop.setEnabled(True)
        self.worker.record.set()

    def stop_record(self):
        self.recorded = True
        self.stop.setEnabled(False)
        self.worker.stop.set()

    def toggle_recording(self):
        if self.record.isEnabled():
            self.start_record()
        elif self.stop.isEnabled():
            self.stop_record()

    def camera_closed(self):
        saved = self.worker.saved
        self.record.setEnabled(False)
        self.stop.setEnabled(False)
        self.opener.setEnabled(True)
        self.number.setEnabled(True)
        if self.stream:
            self.stream.setEnabled(True)
            self.duration.setEnabled(True)
        if saved and (self.recorded or self.worker.limit_reached):
            self.recorded = True
            self.accept()

    def reject(self):
        if self.worker and self.worker.isRunning():
            self.worker.discard.set()
            self.worker.stop.set()
            if not self.worker.wait(1500):
                self.notice.setText("Đang đợi camera trả về. Thử đóng lại sau.")
                return
        super().reject()

