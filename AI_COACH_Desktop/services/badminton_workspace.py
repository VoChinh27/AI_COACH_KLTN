import base64
from html import escape, unescape
import mimetypes
import os
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from types import ModuleType

import yaml

from ..core.config_manager import atomic_text
from ..core.result_schema import session_uid
from ..engines.badminton_engine import BadmintonEngine


VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".m4v"}


def inline_report(path):
    path = Path(path).resolve()
    scope = path.parent.parent if path.parent.name == "_tong_hop" else path.parent

    def local_path(url):
        url = unescape(url)
        if re.match(r"^[a-z][a-z0-9+.-]*:|^[#/\\]", url, re.I):
            return None
        try:
            return (path.parent / url).resolve()
        except (OSError, ValueError):
            return None

    def embed(match):
        image = local_path(match[2])
        if image is None or path.parent not in image.parents or not image.is_file():
            return match[0]
        mime = mimetypes.guess_type(image.name)[0]
        if not mime or not mime.startswith("image/"):
            return match[0]
        data = base64.b64encode(image.read_bytes()).decode("ascii")
        return f"{match[1]}data:{mime};base64,{data}{match[3]}"

    def local_link(match):
        target = local_path(match[2])
        if target is not None and scope in target.parents and target.is_file():
            return f"{match[1]}{escape(target.as_uri(), quote=True)}{match[3]}"
        return match[0]

    text = re.sub(r"""(<img\b[^>]*?\ssrc=["'])([^"']+)(["'])""", embed, path.read_text(encoding="utf-8"), flags=re.I)
    return re.sub(r"""(<(?:a|video|source)\b[^>]*?\s(?:href|src)=["'])([^"']+)(["'])""", local_link, text, flags=re.I)


def workspace_inputs(engine, exercise=None, role=None):
    videos = {}
    for folder in (engine.root / "Input", engine.storage / "badminton/Input"):
        for path in sorted(folder.glob("*")):
            if not path.is_file() or path.suffix.lower() not in VIDEO_SUFFIXES:
                continue
            parts = path.stem.lower().split("_")
            if len(parts) < 3 or (role and parts[0] != role) or (exercise and parts[1] != exercise):
                continue
            videos[path.name.casefold()] = path
    return list(videos.values())


def store_video(engine, path, role, exercise):
    path = Path(path)
    engine.validate_video(path)
    folder = engine.storage / "badminton/Input"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{role}_{exercise}_{session_uid()[:8]}{path.suffix.lower()}"
    shutil.copyfile(path, target)
    for suffix in (".json", ".events.json"):
        if path.with_suffix(suffix).is_file():
            shutil.copyfile(path.with_suffix(suffix), target.with_suffix(suffix))
    return target


def badminton_settings(settings, storage, data):
    engine = BadmintonEngine(settings, storage)
    path = engine.config_path()
    engine.enter()
    from badminton3d.engine_badminton import BadmintonEngine as SourceEngine
    from badminton3d.ui_backend import save_config, yaml_leaves

    local = storage / "config/badminton3d.yaml"
    if "text" in data or data.get("changes"):
        original = path.read_text(encoding="utf-8")
        content = data.get("text")
        if content is None:
            with TemporaryDirectory(dir=storage) as temp:
                staging = Path(temp) / local.name
                staging.write_text(original, encoding="utf-8")
                save_config({tuple(v["keys"]): v["value"] for v in data["changes"]}, staging)
                content = staging.read_text(encoding="utf-8")
        value = yaml.safe_load(content)
        from ..core.config_manager import read_yaml
        baseline = read_yaml(path)
        if not isinstance(value, dict) or not baseline.keys() <= value.keys():
            raise ValueError("YAML cần giữ các nhóm cấu hình của engine.")
        for key, prior in baseline.items():
            if isinstance(prior, dict) and not isinstance(value[key], dict):
                raise ValueError(f"Nhóm {key} cần là một đối tượng YAML.")
        local.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=local.parent) as temp:
            backup = Path(temp) / "badminton3d.yaml.bak"
            shutil.copyfile(path, backup)
            backup.replace(local.with_suffix(".yaml.bak"))
        atomic_text(local, content)
        path = local
    return {"path": str(path), "text": path.read_text(encoding="utf-8"),
            "groups": SourceEngine.quick_settings, "leaves": yaml_leaves(path)}


def load_source_batch(root):
    """Load the upstream batch module with Python 3.11-compatible f-string quoting."""
    name = "badminton3d.batch"
    path = root / "badminton3d/batch.py"
    text = path.read_text(encoding="utf-8-sig")
    try:
        code = compile(text, str(path), "exec")
    except SyntaxError:
        replacements = {
            """f'{sc['overall']:.0f}'""": """format(sc['overall'], '.0f')""",
            """f'{q['legacy_valid_pct']:.0f}% → {np.mean(list(q['feature_valid_pct'].values())):.0f}%'""":
                """'{:.0f}% → {:.0f}%'.format(q['legacy_valid_pct'], np.mean(list(q['feature_valid_pct'].values())))""",
        }
        if any(text.count(old) != 1 for old in replacements):
            raise
        for old, new in replacements.items():
            text = text.replace(old, new)
        code = compile(text, str(path), "exec")
    module = ModuleType(name)
    module.__file__, module.__package__ = str(path), "badminton3d"
    sys.modules[name] = module
    try:
        exec(code, module.__dict__)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def run_evaluation(settings, storage, progress):
    engine = BadmintonEngine(settings, storage)
    cfg = engine.load_model(storage)
    batch = load_source_batch(engine.root)
    directory = storage / "badminton/evaluations" / session_uid()
    inputs, outputs, references = (directory / key for key in ("Input", "Output", "Reference"))
    for folder in (inputs, outputs, references):
        folder.mkdir(parents=True)
    for exercise in engine.exercises:
        shutil.copyfile(engine.reference_path(exercise), references / f"{exercise}.json")
    for video in workspace_inputs(engine):
        progress(f"Đọc video {video.name}")
        target = inputs / video.name
        # A hard link keeps the unchanged media available without copying when on the same volume.
        try:
            os.link(video, target)
        except OSError:
            shutil.copyfile(video, target)
        if video.with_suffix(".json").is_file():
            shutil.copyfile(video.with_suffix(".json"), target.with_suffix(".json"))
    progress("Chạy phân tích, đo độ phủ và đánh giá Leave-One-Video-Out")
    results = batch.run_batch(str(inputs), cfg, str(outputs), str(references), timestamp=True)
    return {"output": str(outputs), "n": len(results), "scored": sum(r.get("status") == "SCORED" for r in results)}
