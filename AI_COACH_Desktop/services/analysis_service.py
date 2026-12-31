from datetime import datetime
from pathlib import Path
import shutil

from ..core.result_schema import file_hash, session_uid, write_json
from ..core.config_manager import ConfigManager, read_json
from ..core.sport_registry import EXERCISES
from ..database.connection import Database
from ..database.repositories import save_session
from ..engines.registry import ENGINES
from .video_service import probe_video


def prepare_request(storage, data):
    storage = Path(storage)
    exercise = data["exercise"]
    sport = EXERCISES[exercise][0]
    source = Path(data["source"]).resolve()
    video_meta = probe_video(source)
    recorded_at = data.get("recorded_at")
    if recorded_at and datetime.strptime(recorded_at, "%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%d %H:%M:%S") != recorded_at:
        raise ValueError("Thời gian quay cần theo định dạng YYYY-MM-DD HH:MM:SS.")
    roi = data.get("roi")
    if roi and not (len(roi) == 4 and 0 <= roi[0] < roi[2] <= 1 and 0 <= roi[1] < roi[3] <= 1):
        raise ValueError("ROI phải có dạng x0,y0,x1,y1 trong [0,1], với hai góc đúng thứ tự.")
    uid = session_uid()
    directory = storage / "sessions" / uid
    path = directory / "input" / source.name
    path.parent.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source, path)
    request = {k: v for k, v in data.items() if k != "source"}
    request.update(uid=uid, sport=sport, input=path.relative_to(directory).as_posix(),
                   video_metadata=video_meta, video_sha256=file_hash(path))
    if sport == "badminton" and data.get("use_sidecar", True):
        for suffix in (".json", ".events.json"):
            sidecar = source.with_suffix(suffix)
            if sidecar.is_file():
                annotation = read_json(sidecar)
                request["annotation"] = {k: annotation[k] for k in ("racket_hand", "person_roi", "serve_windows_s") if k in annotation}
                break
    write_json(directory / "request.json", request)
    return directory, request


def run_analysis(mode, data, settings, progress):
    ConfigManager.validate(settings)
    storage = ConfigManager.resolve(settings["data_dir"])
    storage.mkdir(parents=True, exist_ok=True)
    if mode == "prepare":
        sport = EXERCISES[data["exercise"]][0]
        engine = ENGINES[sport](settings, storage)
        if not (sport == "athletics" and data.get("manual_fallback")):
            engine.require_environment(data["exercise"])
        progress("Kiểm tra và sao lưu video vào phiên")
        directory, request = prepare_request(storage, data)
        if engine.capabilities["manual_segmentation"]:
            proposal = engine.prepare(request, directory, progress)
            return {"stage": "review", "uid": request["uid"], "proposal": proposal,
                    "input": request["input"], "video_metadata": request["video_metadata"]}
    elif mode == "score":
        uid = data["uid"]
        if len(uid) != 32 or any(c not in "0123456789abcdef" for c in uid):
            raise ValueError("Mã phiên không hợp lệ.")
        directory = storage / "sessions" / uid
        if (directory / "report.json").is_file():
            if not data.get("rescore"):
                raise ValueError("Phiên này đã có kết quả. Tạo lượt phân tích mới để chấm lại.")
            original = directory
            request = read_json(original / "request.json")
            if request["sport"] != "athletics":
                raise ValueError("Chỉ mở lại mốc pha của Điền kinh.")
            uid = session_uid()
            directory = storage / "sessions" / uid
            directory.mkdir()
            for name in ("input", "reference_models"):
                shutil.copytree(original / name, directory / name)
            for name in ("sprint_start.yaml", "system_config.yaml", "pose.json", "proposal.json", "config_snapshot.yaml"):
                shutil.copyfile(original / name, directory / name)
            import yaml
            from ..core.config_manager import atomic_text, read_yaml
            config = read_yaml(directory / "system_config.yaml")
            for key, value in list(config.items()):
                if isinstance(value, str) and value.startswith(str(original)):
                    config[key] = str(directory) + value[len(str(original)):]
            segmenter = config.get("phase_segmenter") or {}
            for key in ("manual_phases_dir", "phases_auto_dir"):
                if key in segmenter:
                    segmenter[key] = segmenter[key].replace(str(original), str(directory), 1)
            atomic_text(directory / "system_config.yaml", yaml.safe_dump(config, allow_unicode=True))
            request["uid"] = uid
            write_json(directory / "request.json", request)
        request = read_json(directory / "request.json")
        request["review"] = data["review"]
        engine = ENGINES[request["sport"]](settings, storage)
    else:
        raise ValueError(mode)
    result, raw = engine.analyze(request, directory, progress)
    progress("Lưu kết quả của phiên")
    result.artifacts.update(input=request["input"], raw="raw_result.json", config="config_snapshot.yaml")
    normalized = result.to_dict()
    if not (directory / "raw_result.json").exists():
        write_json(directory / "raw_result.json", raw)
    write_json(directory / "report.json", normalized)
    return {"stage": "result", "uid": request["uid"]}


def save_analysis(settings, uid):
    storage = ConfigManager.resolve(settings["data_dir"])
    directory = storage / "sessions" / uid
    result = read_json(directory / "report.json")
    raw = read_json(directory / "raw_result.json")
    save_session(Database(storage), result, directory, raw)
    return result

