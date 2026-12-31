from abc import ABC, abstractmethod
from importlib.util import find_spec
import os
from pathlib import Path
import sys

from ..core.config_manager import ConfigManager
from ..services.video_service import probe_video


class BaseEngine(ABC):
    exercises = ()
    capabilities = {}
    root_key = ""

    def __init__(self, settings, storage):
        self.settings = settings
        self.storage = Path(storage)
        self.root = ConfigManager.resolve(settings[self.root_key])

    def get_supported_exercises(self):
        return self.exercises

    def path_option(self, option, fallback):
        return (ConfigManager.resolve(self.settings[option]) if self.settings.get(option)
                else ConfigManager.resolve(fallback, self.root))

    def enter(self):
        if not self.root.is_dir():
            raise FileNotFoundError(f"Không tìm thấy thư mục engine {self.root}")
        # Each worker process loads a single upstream engine.
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(self.root))
        os.chdir(self.storage)

    @staticmethod
    def validate_video(path):
        return probe_video(path)

    @staticmethod
    def environment(model, version, device, dependencies, files):
        modules = {name: find_spec(name) is not None for name in dependencies}
        resources = {label: {"path": str(path), "present": Path(path).is_file()} for label, path in files.items()}
        missing = [f"Thiếu gói {name}" for name, present in modules.items() if not present]
        missing.extend(f"Thiếu {label} ({item['path']})" for label, item in resources.items() if not item["present"])
        return {"model": model, "version": version, "device": device, "dependencies": modules,
                "resources": resources, "ready": not missing, "warnings": missing}

    def require_environment(self, exercise):
        report = self.check_environment(exercise)
        if not report["ready"]:
            raise RuntimeError(" · ".join(report["warnings"]))

    @abstractmethod
    def check_environment(self, exercise):
        raise NotImplementedError

    @abstractmethod
    def load_model(self, directory):
        raise NotImplementedError

    @abstractmethod
    def analyze(self, request, directory, progress):
        raise NotImplementedError

    @abstractmethod
    def normalize_result(self, request, raw, directory, snapshot):
        raise NotImplementedError

