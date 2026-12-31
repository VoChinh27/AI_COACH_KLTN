from pathlib import Path
import json
import shutil

from ..core.config_manager import ConfigManager, read_json, read_yaml
from ..core.result_schema import file_hash, fingerprint
from ..database.repositories import active_reference
from .video_service import probe_video


def reference_info(db, settings, exercise):
    if exercise == "sprint_start":
        root = ConfigManager.resolve(settings["sprint_root"])
        cfg = read_yaml(root / "config/system_config.yaml")
        path = root / cfg["sport_config_dir"] / "sprint_start.yaml"
        sport = read_yaml(path)
        persisted = {p.stem.removeprefix("sprint_start_"): read_json(p) for p in
                     (root / cfg.get("reference_model_dir", "data/reference_models")).glob("sprint_start_*.json")}
        rows = []
        for phase, specs in sport.get("fixed_reference_ranges", {}).items():
            for fields in specs:
                key = fields["feature_key"]
                tol_map = sport.get("tolerance", {})
                tol = fields.get("tolerance") or (tol_map.get(phase, {}) or {}).get(key)
                rows.append((phase, key, fields.get("min"), fields.get("max"), tol, fields.get("unit"),
                             sport.get("feature_weights", {}).get(phase, {}).get(key),
                             sport.get("phase_weights", {}).get(phase)))
        if persisted:
            rows = [r for r in rows if r[0] not in persisted]
            for phase, ref in persisted.items():
                for key, fields in {**ref.get("static_ranges", {}), **ref.get("phase_ranges", {}),
                                    **ref.get("trend_ranges", {})}.items():
                    rows.append((phase, key, fields["center"] - fields["spread"], fields["center"] + fields["spread"],
                                 sport.get("tolerance", {}).get(phase, {}).get(key),
                                 fields.get("unit"), sport.get("feature_weights", {}).get(phase, {}).get(key),
                                 sport.get("phase_weights", {}).get(phase)))
        return {"rows": rows, "version": fingerprint([sport, persisted]), "path": str(path),
                "note": "Sprint Start V3.2 hiệu chuẩn từ 8 HLV trong giao thức không bàn đạp. Cần kiểm định với dữ liệu độc lập.",
                "sources": ["HLV01", "HLV02", "HLV03", "HLV04", "HLV05", "HLV07", "HLV08", "HLV023"],
                "built_on": None, "local": False}
    root = ConfigManager.resolve(settings["badminton_root"])
    local = active_reference(db, exercise)
    path = local or root / "Reference" / f"{exercise}.json"
    ref = read_json(path)
    local_config = db.storage / "config/badminton3d.yaml"
    cfg = read_yaml(local_config if local_config.is_file() else root / "config/badminton3d.yaml")
    groups = [(None, ref["features"])] if "features" in ref else ref.get("phases", {}).items()
    rows = []
    for phase, features in groups:
        for f in features.values():
            center, tol = f["center"], f["tol"]
            rows.append((phase, f["label"], center - tol, center + tol, tol, f["unit"],
                         cfg["scoring"]["level_weights"].get(f["level"]),
                         cfg["features"].get(exercise, {}).get("phase_weights", {}).get(phase)))
    criteria_metadata = {(phase, value["label"]): value["level"]
                         for phase, values in groups for value in values.values()}
    return {"rows": rows, "criteria_metadata": criteria_metadata, "version": fingerprint(ref), "path": str(path), "sources": ref["built_from"],
            "content_hashes": ref.get("meta", {}).get("video_sha256", {}),
            "built_on": ref.get("built_on"), "local": local is not None,
            "note": f"{ref['n_videos']} video HLV. Số mẫu nhỏ và góc quay có thể ảnh hưởng khả năng so sánh."}


def add_reference_video(db, coach, exercise, source, racket_hand=None):
    meta = probe_video(source)
    sha = file_hash(source)
    source = Path(source)
    directory = db.storage / "references" / "videos" / sha
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / source.name
    if not path.is_file():
        shutil.copyfile(source, path)
    for suffix in (".json", ".events.json"):
        sidecar = source.with_suffix(suffix)
        if sidecar.is_file() and not path.with_suffix(suffix).exists():
            shutil.copyfile(sidecar, path.with_suffix(suffix))
    if racket_hand in ("left", "right"):
        annotation_path = path.with_suffix(".json")
        try:
            annotation = json.loads(annotation_path.read_text(encoding="utf-8")) if annotation_path.is_file() else {}
        except (OSError, ValueError) as exc:
            raise ValueError(f"Chú thích video {source.name} không phải JSON hợp lệ.") from exc
        if not isinstance(annotation, dict):
            raise ValueError(f"Chú thích video {source.name} cần là một đối tượng JSON.")
        annotation["racket_hand"] = racket_hand
        annotation_path.write_text(json.dumps(annotation, ensure_ascii=False, indent=2), encoding="utf-8")
    with db.connect() as conn:
        conn.execute("""INSERT OR IGNORE INTO reference_videos(coach_id,exercise_id,path,content_hash,source_name)
                         VALUES (?,?,?,?,?)""", (coach, exercise, path.relative_to(db.storage).as_posix(), sha, source.stem))
    return meta


def reference_videos(db, exercise=None, coach=None):
    return db.rows("""SELECT r.*, c.name, c.code FROM reference_videos r JOIN coaches c ON r.coach_id=c.id
                      WHERE (? IS NULL OR exercise_id=?) AND (? IS NULL OR coach_id=?)
                      ORDER BY exercise_id, c.code, source_name""", (exercise, exercise, coach, coach))

