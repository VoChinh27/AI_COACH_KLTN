import sys
import traceback

from ..core.config_manager import ConfigManager, read_json
from ..core.result_schema import dumps, write_json


def send(kind, value):
    print("DESKTOP " + dumps({"kind": kind, "value": value}), flush=True)


def dispatch(job):
    mode, data, settings = job["mode"], job["data"], job["settings"]
    storage = ConfigManager.resolve(settings["data_dir"])
    progress = lambda value: send("progress", value)
    if mode in ("prepare", "score"):
        from ..services.analysis_service import run_analysis
        return run_analysis(mode, data, settings, progress)
    if mode == "export":
        from ..services.report_service import export
        from pathlib import Path
        return str(export(data["format"], Path(data["target"]), data["result"], Path(data["directory"]), data["student"],
                          data.get("options")))
    if mode == "sprint_reports":
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ..services.report_service import export

        folder = Path(data["target"])
        formats = data["formats"]
        if not formats or not set(formats).issubset({"PDF", "TXT"}):
            raise ValueError("Chọn định dạng PDF hoặc TXT.")
        with TemporaryDirectory(dir=folder) as work:
            outputs = [export(kind, Path(work) / f"report.{kind.lower()}", data["result"], Path(data["directory"]),
                              data["student"], data.get("options")) for kind in dict.fromkeys(formats)]
            for output in outputs:
                output.replace(folder / output.name)
        return str(folder)
    if mode == "build_reference":
        from ..engines.badminton_engine import BadmintonEngine
        return BadmintonEngine(settings, storage).build_reference(data["exercise"], data["videos"], progress)
    if mode == "health":
        from ..engines.registry import ENGINES
        health = {}
        for sport, exercise in (("athletics", "sprint_start"), ("badminton", "ready"), ("badminton", "serve")):
            try:
                health[exercise] = ENGINES[sport](settings, storage).check_environment(exercise)
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                health[exercise] = {"model": "", "version": None, "device": "—", "ready": False,
                                    "warnings": [f"Kiểm tra môi trường gặp lỗi: {exc}"],
                                    "dependencies": {}, "resources": {}}
        return health
    if mode == "probe":
        from ..services.video_service import probe_video
        return probe_video(data["path"])
    if mode == "sprint_yaml":
        from ..engines.sprint_engine import SprintEngine
        storage.mkdir(parents=True, exist_ok=True)
        return SprintEngine(settings, storage).validate_yaml(data["path"])
    if mode in ("badminton_settings", "badminton_evaluation"):
        from ..services.badminton_workspace import badminton_settings, run_evaluation
        storage.mkdir(parents=True, exist_ok=True)
        if mode == "badminton_settings":
            return badminton_settings(settings, storage, data)
        return run_evaluation(settings, storage, progress)
    if mode == "verification":
        from ..services.verification import read_verification
        return read_verification(settings, storage)
    if mode == "verification_export":
        from ..services.verification_export import export_verification
        return str(export_verification(data["target"], data["payload"]))
    raise ValueError(mode)


def main(path):
    from pathlib import Path
    path = Path(path).resolve()
    job = {}
    try:
        job = read_json(path)
        result = dispatch(job)
        write_json(path.with_suffix(".result.json"), result)
        send("done", True)
        return 0
    except Exception as error:
        traceback.print_exc(file=sys.stderr)
        if job.get("mode") in ("prepare", "score"):
            try:
                from ..services.verification_sessions import record_analysis_failure
                storage = ConfigManager.resolve(job["settings"]["data_dir"])
                ConfigManager.validate(job["settings"])
                record_analysis_failure(storage, path, job, error)
            except Exception:
                traceback.print_exc(file=sys.stderr)
        send("error", str(error) or type(error).__name__)
        return 1

