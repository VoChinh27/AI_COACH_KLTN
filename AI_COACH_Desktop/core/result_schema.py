from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timezone, timedelta
from enum import Enum
import hashlib
import json
from math import isfinite
from pathlib import Path
from uuid import uuid4

from .config_manager import atomic_text


def session_uid():
    return uuid4().hex


def local_timestamp():
    return datetime.now(timezone(timedelta(hours=7))).strftime("%Y-%m-%d %H:%M:%S")


def json_data(value):
    if isinstance(value, Enum):
        return json_data(value.value)
    if is_dataclass(value):
        return json_data(asdict(value))
    if isinstance(value, dict):
        return {str(key): json_data(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_data(item) for item in value]
    if type(value).__module__.split(".")[0] == "pandas" and hasattr(value, "to_json"):
        return json.loads(value.to_json())
    if hasattr(value, "tolist"):
        return json_data(value.tolist())
    if isinstance(value, float) and not isfinite(value):
        return None
    if isinstance(value, (Path, datetime)):
        return str(value)
    return value


def dumps(value, **kwargs):
    return json.dumps(json_data(value), ensure_ascii=False, allow_nan=False, **kwargs)


def write_json(path, value):
    atomic_text(path, dumps(value, indent=2))


def fingerprint(value):
    return hashlib.sha256(dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@dataclass
class Finding:
    code: str
    name: str
    phase: str | None = None
    repetition: int | str | None = None
    value: float | None = None
    reference: dict | None = None
    unit: str | None = None
    deviation: float | None = None
    direction: str | None = None
    severity: str | None = None
    score: float | None = None
    points_affected: float | None = None
    advice: str | None = None
    frame: int | None = None
    snapshot: str | None = None
    confidence: float | str | None = None
    status: str = "not_assessed"
    representative: bool = False
    aggregate: bool = False


@dataclass
class AnalysisResult:
    session_uid: str
    sport: str
    exercise: str
    student_id: int
    model_name: str = ""
    model_version: str | None = None
    reference_version: str | None = None
    config_version: str | None = None
    status: str = "INSUFFICIENT_DATA"
    overall_score: float | None = None
    grade: str | None = None
    processing_time_s: float | None = None
    recorded_at: str | None = None
    scored_at: str = field(default_factory=local_timestamp)
    notes: str = ""
    video_metadata: dict = field(default_factory=dict)
    phases: list = field(default_factory=list)
    repetitions: list = field(default_factory=list)
    features: list = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    quality: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    artifacts: dict = field(default_factory=dict)
    reference: dict = field(default_factory=dict)

    def to_dict(self):
        return json_data(self)


def error_count(result):
    return sum(f["status"] == "technique_error" for f in result["findings"] if not f.get("aggregate"))


def artifact_path(directory, relative):
    if not relative:
        return None
    directory = Path(directory).resolve()
    candidate = (directory / relative).resolve()
    if directory in candidate.parents and candidate.is_file():
        return candidate
    return None

