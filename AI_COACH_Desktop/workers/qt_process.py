from pathlib import Path
import sys

from PyQt5.QtCore import QObject, QProcess, QProcessEnvironment, pyqtSignal

from ..core.config_manager import APP_ROOT, ConfigManager, read_json
from ..core.result_schema import session_uid, write_json


class ProcessJob(QObject):
    progress = pyqtSignal(str)
    result = pyqtSignal(object)
    failed = pyqtSignal(str)
    idle = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = None

    @property
    def busy(self):
        return self.process is not None

    def start(self, mode, data, settings):
        if self.busy:
            raise RuntimeError("Tác vụ đang chạy.")
        storage = ConfigManager.resolve(settings["data_dir"])
        if mode == "prepare" and data.get("exercise") == "sprint_start":
            (storage / "ultralytics").mkdir(parents=True, exist_ok=True)
        self.request = storage / "jobs" / f"{mode}-{session_uid()}.json"
        write_json(self.request, {"mode": mode, "data": data, "settings": settings})
        self.log = self.request.with_suffix(".log")
        self.error = None
        self.buffer = b""
        self.cancelled = False
        self.silent = False
        process = QProcess(self)
        self.process = process
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONDONTWRITEBYTECODE", "1")
        env.insert("MPLCONFIGDIR", str(storage / "matplotlib"))
        env.insert("YOLO_CONFIG_DIR", str(storage / "ultralytics"))
        env.insert("YOLO_AUTOINSTALL", "false")
        process.setProcessEnvironment(env)
        process.setWorkingDirectory(str(APP_ROOT))
        process.setStandardErrorFile(str(self.log))
        process.readyReadStandardOutput.connect(self.read_output)
        process.errorOccurred.connect(self.process_error)
        process.finished.connect(self.finish)
        command = [] if getattr(sys, "frozen", False) else ["-B", str(APP_ROOT / "main.py")]
        process.start(sys.executable, [*command, "--worker", str(self.request)])

    def read_output(self):
        if not self.process:
            return
        import json
        self.buffer += bytes(self.process.readAllStandardOutput())
        *lines, self.buffer = self.buffer.split(b"\n")
        for line in lines:
            if line.startswith(b"DESKTOP "):
                message = json.loads(line[8:].decode("utf-8"))
                if message["kind"] == "progress":
                    self.progress.emit(message["value"])
                if message["kind"] == "error":
                    self.error = message["value"]

    def process_error(self, reason):
        if reason == QProcess.FailedToStart and self.process:
            self.error = self.process.errorString()
            self.finish(1, QProcess.CrashExit)

    def finish(self, code, status):
        self.read_output()
        process, self.process = self.process, None
        process.deleteLater()
        request = self.request
        output = request.with_suffix(".result.json")
        if self.silent:
            pass
        elif self.cancelled:
            self.failed.emit("Đã hủy tác vụ.")
        elif code != 0 or status != QProcess.NormalExit or not output.is_file():
            error = self.error or "Tiến trình dừng trước khi trả kết quả."
            self.failed.emit(f"{error}\nNhật ký {self.log}")
        else:
            try:
                value = read_json(output)
            except (OSError, ValueError) as exc:
                self.failed.emit(f"Không đọc được kết quả tiến trình. {exc}")
            else:
                self.result.emit(value)
        request.unlink(missing_ok=True)
        output.unlink(missing_ok=True)
        if not self.busy:
            self.idle.emit()

    def cancel(self):
        if self.process and self.process.state() != QProcess.NotRunning:
            self.cancelled = True
            self.process.kill()

    def shutdown(self):
        if self.process:
            process = self.process
            self.silent = True
            self.cancel()
            process.waitForFinished(2500)

