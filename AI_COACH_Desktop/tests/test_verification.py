from hashlib import sha256
from pathlib import Path

import pytest

from AI_COACH_Desktop.core.config_manager import APP_ROOT, ConfigManager
from AI_COACH_Desktop.services.verification import PUBLIC_BODY7, matches, read_verification, version_comparison
from AI_COACH_Desktop.services.verification_export import export_verification
from AI_COACH_Desktop.services.verification_metrics import agreement, feedback_metrics


def test_agreement_preserves_units_denominator_and_missing():
    same = agreement([(10, 10), (20, 20), (30, 30)])
    assert same["mae"] == same["bias"] == same["rmse"] == 0
    assert same["icc"] == same["pearson"] == same["spearman"] == 1
    assert same["loa"] == (0, 0)
    shifted = agreement([(20, 22), (40, 38), (60, 58)])
    assert shifted["mae"] == shifted["rmse"] == 2
    assert shifted["bias"] == pytest.approx(-2 / 3)
    assert shifted["within"] == 100
    assert agreement([])["mae"] is None
    assert agreement([(50, 50), (50, 50)])["icc"] is None
    assert agreement([(10, 20), (10, 20), (30, 30)])["spearman"] == 1
    assert feedback_metrics([])["precision"] is None


def test_actual_sources_counts_and_phase_datasets(tmp_path):
    settings = ConfigManager().values
    original = APP_ROOT.parent / "AI_COACH_Main/config/sport_configs/sprint_start.yaml"
    before = sha256(original.read_bytes()).hexdigest()
    data = read_verification(settings, tmp_path)
    score = next(b for b in data["blocks"] if "phases" in b)
    overall = next(p for p in score["phases"] if p["id"] == "overall")
    assert overall["n"] == 10 and overall["total"] == 11
    assert overall["values"][0]["value"] == pytest.approx(1.74, abs=.005)
    feedback = next(b for b in data["blocks"] if b["title"] == "Đối chiếu phản hồi kỹ thuật")
    metrics = {m["name"]: m["value"] for m in feedback["metrics"]}
    assert (metrics["TP"], metrics["FP"], metrics["FN"]) == (6, 0, 15)
    assert metrics["F1"] == pytest.approx(100 * 12 / 27)
    original_oof = next(b for b in data["blocks"] if b["dataset"] == "OOF phân pha V5")
    review = next(b for b in data["blocks"] if b["dataset"] == "v5_review")
    assert original_oof["metrics"][1]["value"] == pytest.approx(40.869565)
    assert review["metrics"][1]["value"] == pytest.approx(45.217391)
    assert original_oof["rows"][0][4] is None and review["rows"][0][4] > 0
    ready = next(b for b in data["blocks"] if b["exercise"] == "ready" and "/evaluation.csv" in b["dataset"])
    assert len(ready["rows"]) == 4
    assert Path(ready["method_source"]).name == "METHOD.md"
    assert next(m for m in ready["metrics"] if m["name"] == "Precision lỗi")["value"] is None
    assert next(m for m in ready["metrics"] if m["name"] == "MAE điểm")["value"] is None
    assert str(Path(score["source"]).name) == "diem.csv"
    assert before == sha256(original.read_bytes()).hexdigest()


def test_filters_and_model_identity_distinguish_unknown(tmp_path):
    config = ConfigManager().values
    records = read_verification(config, tmp_path)
    assert len([b for b in records["blocks"] if matches(b, {"sport": "badminton", "exercise": "ready", "config": ""})]) == 2
    assert len([b for b in records["blocks"] if matches(b, {"sport": "athletics", "model": "v5"})]) == 2
    assert not matches({"model": None}, {"model": "v5"})
    assert version_comparison("aaa", "bbb", "ccc")["level"] == "different"
    assert version_comparison("aaa", "aaa", PUBLIC_BODY7)["level"] == "different"
    assert version_comparison("aaa", "aaa", "ccc")["level"] == "unknown"
    assert version_comparison("aaa", "aaa", "ccc", "ccc")["level"] == "matched"


def test_empty_evidence_and_html_export(tmp_path):
    settings = ConfigManager().values
    empty = read_verification({**settings, "sprint_root": str(tmp_path / "none1"),
                               "badminton_root": str(tmp_path / "none2"), "sprint_onnx": "", "sprint_yolo": ""}, tmp_path / "storage")
    assert empty["sessions"] == [] and empty["warnings"] and empty["comparison"]["level"] == "unknown"
    assert all(metric["value"] is None for block in empty["blocks"] for metric in block["metrics"])
    actual = read_verification(settings, tmp_path / "actual")
    data = {**actual, "filters": "Sprint · V3.2", "phase": "overall",
            "blocks": [row for row in actual["blocks"] if row.get("config") == "V3.2"]}
    output = export_verification(tmp_path / "Kiểm định.html", data)
    html = output.read_text(encoding="utf-8")
    assert "diem.csv" in html and "phan_hoi.csv" in html and "Báo cáo kiểm định AI" in html
    assert "data:image/png;base64," in html
    assert "1.74" in html

