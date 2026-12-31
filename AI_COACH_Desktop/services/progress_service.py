from collections import Counter, defaultdict
from statistics import mean
import json


def findings(row):
    return json.loads(row["normalized_json"])["findings"]


def fault_frequency(rows):
    counts = Counter()
    names = {}
    for row in rows:
        detected = set()
        for f in findings(row):
            if f["status"] == "technique_error" and not f["aggregate"]:
                key = (f["phase"], f["code"])
                detected.add(key)
                names[key] = f["name"]
        counts.update(detected)
    return [(key, names[key], n) for key, n in counts.most_common()]


def compatible_groups(rows):
    groups = defaultdict(list)
    for row in reversed(rows):
        if row["status"] == "SCORED" and row["score"] is not None and all(
            row[k] for k in ("model_version", "config_version", "reference_version")
        ):
            if json.loads(row["normalized_json"])["quality"].get("score_confidence") == "low":
                continue
            key = (row["student_id"], row["exercise_id"], row["model_version"], row["config_version"], row["reference_version"])
            groups[key].append(row)
    for series in groups.values():
        series.sort(key=lambda row: (row["recorded_at"] or row["scored_at"], row["scored_at"], row["uid"]))
    return dict(groups)


def progress_summary(rows):
    if not rows:
        return {}
    earliest, latest = rows[0]["score"], rows[-1]["score"]
    old_faults = {(f["phase"], f["code"]): f["name"] for row in rows[:-1] for f in findings(row)
                  if f["status"] == "technique_error" and not f["aggregate"]}
    current = defaultdict(list)
    for f in findings(rows[-1]):
        if not f["aggregate"]:
            current[(f["phase"], f["code"])].append(f["status"])
    absent_now = [title for key, title in old_faults.items() if current.get(key) and set(current[key]) == {"ok"}]
    return {"first": earliest, "latest": latest, "best": max(r["score"] for r in rows),
            "delta": latest - earliest if len(rows) > 1 else None,
            "faults": fault_frequency(rows), "observed_ok": sorted(set(absent_now))}


def phase_scores(rows):
    values = defaultdict(list)
    for row in rows:
        result = json.loads(row["normalized_json"])
        per_session = defaultdict(list)
        for phase in result["phases"]:
            if phase.get("score") is not None:
                per_session[phase["phase"]].append(phase["score"])
        for phase, scores in per_session.items():
            values[(row["exercise_id"], phase)].append(mean(scores))
    return {key: mean(scores) for key, scores in values.items()}

