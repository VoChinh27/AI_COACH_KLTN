from .config_manager import RESOURCE_ROOT, read_yaml


SPORTS = read_yaml(RESOURCE_ROOT / "config/sports.yaml")
EXERCISES = {key: (sport, props) for sport, item in SPORTS.items() for key, props in item["exercises"].items()}
PHASES = {"vao_cho": "Vào chỗ", "static": "Sẵn sàng", "sprint_start": "Bộc phát", "drive_phase": "Chạy lao",
          "chuan_bi": "Chuẩn bị", "rut_vot": "Rút vợt", "danh_cau": "Chạm cầu ước lượng", "ket_thuc": "Kết thúc"}
SPRINT_PHASES = ("vao_cho", "static", "sprint_start", "drive_phase")
STATUS = {"SCORED": "Đã chấm", "INSUFFICIENT_DATA": "Không đủ dữ liệu", "NO_REFERENCE": "Thiếu chuẩn",
          "NO_UNITS": "Không tìm thấy đoạn để chấm", "NO_PERSON": "Không phát hiện người", "ok": "Đạt",
          "technique_error": "Lỗi kỹ thuật", "warning": "Cảnh báo", "measurement_error": "Lỗi đo lường",
          "not_assessed": "Không đủ dữ liệu", "reference": "Tham khảo", "absent": "Pha vắng mặt",
          "unscored": "Không được chấm", "review": "Cần xem lại", "scored": "Đã chấm"}


def sport_name(key, locale="vi"):
    return SPORTS.get(key, {}).get("en" if locale == "en" else "name", key)


def exercise_name(key, locale="vi"):
    return EXERCISES.get(key, ("", {}))[1].get("en" if locale == "en" else "name", key)

