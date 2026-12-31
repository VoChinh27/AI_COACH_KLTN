import json
import os
from pathlib import Path
import sys
from uuid import uuid4

import yaml


APP_ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", APP_ROOT))


def read_yaml(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8-sig")) or {}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def atomic_text(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        temp.write_text(value, encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


class ConfigManager:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("AI_COACH_SETTINGS", APP_ROOT / "desktop.local.yaml"))
        defaults = read_yaml(RESOURCE_ROOT / "config/app_config.yaml")
        if getattr(sys, "frozen", False):
            for key in ("sprint_root", "badminton_root"):
                name = Path(defaults[key]).name
                for parent in list(APP_ROOT.parents)[:3]:
                    if (parent / name).is_dir():
                        defaults[key] = os.path.relpath(parent / name, APP_ROOT)
                        break
        self.values = {**defaults, **(read_yaml(self.path) if self.path.is_file() else {})}
        self.validate(self.values)

    def path_for(self, key):
        return self.resolve(self.values[key])

    @staticmethod
    def resolve(path, base=APP_ROOT):
        return (Path(base) / Path(path).expanduser()).resolve()

    @classmethod
    def validate(cls, values):
        directory = cls.resolve(values["data_dir"])
        for key in ("sprint_root", "badminton_root"):
            root = cls.resolve(values[key])
            if directory == root or root in directory.parents:
                raise ValueError("Thư mục dữ liệu phải nằm ngoài thư mục engine.")

    def save(self, changes):
        proposed = {**self.values, **changes}
        self.validate(proposed)
        atomic_text(self.path, yaml.safe_dump(proposed, allow_unicode=True, sort_keys=False))
        self.values = proposed

