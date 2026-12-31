# Phiên chấm, ảnh chụp lỗi và CSDL lịch sử (v1.4)

## 1. Mã phiên `session_uid` (không ghi đè)

`session_uid = <tên_video_gốc>_<YYYYMMDD_HHMMSS>`, ví dụ `trainee_serve_01_20261204_231000`. Mọi kết quả của lần chấm đó nằm trong `Output/<session_uid>/`.
Hai lần chạy trong cùng một giây được thêm hậu tố `_2`, `_3`. `report.json["video"]` vẫn là tên video gốc (các phần dựng chuẩn / kiểm chứng chéo dựa vào tên này).

| Lệnh | Mặc định | Với `--no-timestamp` |
|---|---|---|
| `analyze`, `record` | `Output/<video>_<thời điểm>/` | `Output/<video>/` (ghi đè như bản cũ) |
| `run` | mỗi video một thư mục phiên; `_tong_hop/index.html` liên kết đúng thư mục phiên | `Output/<video>/` |
| `evaluate`, `coverage`, `build-reference`, `check` | không tạo thư mục kết quả; dùng lại `pose.csv` của bất kỳ phiên nào | chỉ dùng `Output/<video>/pose.csv` (hành vi cũ) |

`pose.csv`: lần chấm sau của cùng video tự chép bản pose đã trích từ phiên gần nhất (không chạy lại MediaPipe); `--force-pose` để trích lại. Giao diện web luôn hiển thị phiên MỚI NHẤT của video đang chọn.

## 2. `processing_time_s`

Giây (làm tròn 2 chữ số) từ lúc bắt đầu đọc video/pose đến khi ghi xong `report.html`, ngay trước khi ghi `report.json`. Với `record`, thời gian quay không tính.

## 3. Ảnh chụp lỗi `snapshots/`

Mỗi phần tử của `score.errors` (và mỗi lỗi riêng trong `score.units[*].faults`) có thêm `pause_frame` và `snapshot_path` (đường dẫn tương đối so với thư mục phiên, vd `snapshots/err_1_wrist_height.png`).

`pause_frame`:
- lỗi góc/khoảng: trong các đoạn mà lỗi đó bị đánh dấu HIGH/LOW, frame có **độ lệch lớn nhất** so với giá trị chuẩn theo đúng chiều lệch; không có số đo theo frame thì lấy frame **đỉnh của pha** (pha chạm cầu: frame chạm cầu; pha khác: giữa pha);
- vung xả đà / nhấc gót: frame cổ tay cao nhất so với vai / gót nhấc cao nhất của lần phát tệ nhất.

Ảnh được dựng cùng lúc với `overlay.mp4` (hoặc chỉ đọc đến frame cuối cần chụp khi dùng `--no-video`). `stt` là thứ tự của lỗi trong `score.errors`; các lỗi trùng (frame, góc) dùng chung một ảnh.

## 4. CSDL `app_data/badminton3d.db`

```
students(id PK, student_code UNIQUE, full_name, created_at)
sessions(id PK, session_uid UNIQUE, student_id FK, exercise, racket_hand, scored_at, input_file_name, input_video_path, output_dir,
         overlay_video_path, report_html_path, report_json_path, overall_score, grade, processing_time_s)
session_phases(id PK, session_id FK, phase_name, start_frame, end_frame, score, is_scored, summary)
session_findings(id PK, session_id FK, phase_name, feature_key, display_name, status, student_value, reference_center, tolerance,
                 score, lost_points, message, pause_frame, snapshot_path)
```

- `PRAGMA foreign_keys = ON` ở mỗi kết nối; khoá ngoại `ON DELETE CASCADE`; INDEX cho `sessions.student_id`, `(student_id, exercise)`, `scored_at`, `session_phases.session_id`, `session_findings.session_id`, `session_findings.feature_key`.
- Mọi đường dẫn là **tương đối so với thư mục gốc dự án** (dấu `/`). Dùng `BadmintonDB.resolve(path)` để ra đường dẫn thật. Riêng `snapshot_path` trong `report.json` tính từ thư mục phiên, còn trong CSDL tính từ thư mục gốc.
- `session_phases`: serve = mỗi pha (chuan_bi, rut_vot, danh_cau, ket_thuc) của mỗi lần phát + một dòng cho mỗi lỗi riêng; ready = mỗi đoạn sẵn sàng một dòng (`san_sang_R1`...). `is_scored = 0` khi pha thiếu dữ liệu.
- `session_findings`: một dòng cho mỗi phần tử `score.errors`; `status` = HIGH (cao hơn chuẩn) / LOW (thấp hơn chuẩn); `lost_points` là điểm bị mất.

```python
from badminton3d.database import BadmintonDB
db = BadmintonDB()                                   # app_data/badminton3d.db
db.get_or_create_student("HV001", "Nguyễn Văn A")    # -> id
db.save_session_from_report("Output/trainee_serve_01_20261204_231000/report.json", "HV001", "Nguyễn Văn A")   # gọi lại = cập nhật, không nhân đôi
db.get_student_history("HV001", exercise="serve")    # mới nhất trước; có n_findings, n_phases_scored
db.get_top_errors("HV001", limit=5)                  # theo tổng điểm mất: n_sessions, n_occurrences, total_lost_points, avg_student_value...
db.get_session("trainee_serve_01_20261204_231000")   # kèm phases và findings
```

Ghi tự động ở cuối `analyze`, `record` và nút «Bắt đầu Phân tích & Chấm điểm» của giao diện web. Học viên lấy theo thứ tự: `--student-code`/`--student-name` → `"student_code"`/`"student_name"` trong `Input/<video>.json` → học viên mặc định `HV_MAC_DINH`. Lỗi CSDL chỉ in cảnh báo, không làm hỏng việc chấm; `--no-db` để bỏ qua. `run` không ghi CSDL (dùng cho đánh giá hàng loạt).
