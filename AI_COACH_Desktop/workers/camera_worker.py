from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event
from threading import Thread
from time import monotonic
import sys

import cv2
from PyQt5.QtCore import QThread, pyqtSignal

from ..ui.widgets.video import to_qimage


class CameraWorker(QThread):
    preview = pyqtSignal(object)
    ready = pyqtSignal()
    elapsed = pyqtSignal(float)
    failed = pyqtSignal(str)
    feedback_status = pyqtSignal(str)

    def __init__(self, index, path, parent=None, max_seconds=None, feedback=None):
        super().__init__(parent)
        self.index = index
        self.path = Path(path)
        self.record = Event()
        self.stop = Event()
        self.discard = Event()
        self.max_seconds = max_seconds
        self.feedback = feedback
        self.feedback_unavailable = Event()
        self.limit_reached = False
        self.saved = False

    def _feedback_loop(self, frames):
        processor = None
        try:
            root = str(self.feedback["root"])
            if root not in sys.path:
                sys.path.insert(0, root)
            from badminton3d.config import load_config
            from badminton3d.live_feedback import LiveFeedback

            cfg = load_config(self.feedback["config_path"])
            cfg["pose"]["model_path"] = self.feedback["model_path"]
            processor = LiveFeedback(self.feedback["exercise"], cfg, self.feedback["model_path"],
                                     self.feedback["reference_path"], self.feedback["hand"])
            self.feedback_status.emit("Phản hồi tư thế trực tiếp đã sẵn sàng. Điểm chính thức được tính sau khi dừng quay.")
            while not self.stop.is_set():
                try:
                    frame = frames.get(timeout=0.2)
                except Empty:
                    continue
                if frame is None:
                    break
                self.preview.emit(to_qimage(processor.draw(frame)))
        except Exception as exc:
            self.feedback_unavailable.set()
            self.feedback_status.emit(f"Không tải được phản hồi trực tiếp ({exc}). Camera sẽ hiện hình gốc và vẫn quay được.")
        finally:
            if processor is not None:
                try:
                    processor.close()
                except Exception:
                    pass

    @staticmethod
    def _offer_latest(frames, frame):
        try:
            frames.put_nowait(frame.copy())
        except Full:
            try:
                frames.get_nowait()
            except Empty:
                pass
            try:
                frames.put_nowait(frame.copy())
            except Full:
                pass

    def run(self):
        capture = cv2.VideoCapture(self.index)
        writer = None
        temporary = self.path.with_suffix(".partial.mp4")
        frames = 0
        started = None
        previewed_at = 0
        frame_ready = False
        feedback_frames = Queue(maxsize=1) if self.feedback else None
        feedback_thread = None
        try:
            if feedback_frames is not None:
                feedback_thread = Thread(target=self._feedback_loop, args=(feedback_frames,), daemon=True)
                feedback_thread.start()
            if not capture.isOpened():
                raise ValueError("Không mở được camera đã chọn.")
            fps = capture.get(cv2.CAP_PROP_FPS)
            if not 1 <= fps <= 120:
                fps = 30
            while not self.stop.is_set():
                ok, frame = capture.read()
                if not ok:
                    raise ValueError("Camera ngừng trả về khung hình.")
                if not frame_ready:
                    self.ready.emit()
                    frame_ready = True
                now = monotonic()
                if self.record.is_set() and writer is None:
                    height, width = frame.shape[:2]
                    writer = cv2.VideoWriter(str(temporary), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
                    if not writer.isOpened():
                        raise OSError("Không mở được bộ ghi MP4.")
                    started = now
                if writer is not None:
                    writer.write(frame)
                    frames += 1
                    if self.max_seconds and now - started >= self.max_seconds:
                        self.limit_reached = True
                        break
                if now - previewed_at >= .05:
                    if feedback_frames is None or self.feedback_unavailable.is_set():
                        self.preview.emit(to_qimage(frame))
                    else:
                        self._offer_latest(feedback_frames, frame)
                    previewed_at = now
                    if started is not None:
                        self.elapsed.emit(now - started)
        except (ValueError, OSError, cv2.error) as exc:
            self.failed.emit(str(exc))
        finally:
            self.stop.set()
            capture.release()
            if writer is not None:
                writer.release()
            if feedback_frames is not None:
                try:
                    feedback_frames.put_nowait(None)
                except Full:
                    try:
                        feedback_frames.get_nowait()
                    except Empty:
                        pass
                    try:
                        feedback_frames.put_nowait(None)
                    except Full:
                        pass
            if feedback_thread is not None:
                feedback_thread.join(timeout=5)
            if frames and not self.discard.is_set():
                try:
                    temporary.replace(self.path)
                    self.saved = True
                except OSError as exc:
                    self.failed.emit(str(exc))
            elif temporary.is_file():
                temporary.unlink(missing_ok=True)

