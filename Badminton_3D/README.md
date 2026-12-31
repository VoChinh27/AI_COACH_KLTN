# badminton3d — chấm điểm tư thế cầu lông bằng MediaPipe 3D

Chấm điểm **tư thế sẵn sàng** (`ready`) và **phát cầu trái tay** (`serve`) bằng cách so **từng góc 3D** của người tập với **chuẩn dựng từ 1–3 video HLV tập đúng**.
Đặt video vào `Input/`, chạy một lệnh, nhận kết quả trong `Output/`: **điểm bao nhiêu, đang mắc lỗi gì, cần sửa gì để tăng điểm**, kèm biểu đồ và video minh hoạ.

## Điểm khác so với bản trước

| Yêu cầu | Cách giải quyết |
|---|---|
| %Valid thấp do mất khớp | **Valid theo từng góc** + nội suy khoảng mất ngắn; ready đối xứng có thể dùng bên còn lại, còn serve dùng đúng tay trái/phải do người dùng chọn (đọc `docs/RESULTS.md` mục 1) |
| `ready`: HLV di chuyển đỡ cầu thì không chấm | Chỉ chấm khi tốc độ thân đã xuống thấp liên tục ≥ 0,3 giây (đã **trở về** tư thế sẵn sàng) |
| `serve`: nhặt cầu thì không chấm | Một lần chuẩn = **từ bước chuẩn bị đến phát xong**; phần nhặt cầu / đi lại trước đó bị loại |
| Không xác định đúng tay vợt | Người dùng chọn thủ công **tay trái/phải**; nếu tay đó bị che, góc tay không được chấm thay vì tự đổi sang tay kia |
| Chuẩn từ 1–3 video HLV | `build-reference`: giá trị chuẩn + dung sai từng góc (từng pha với serve) |
| Input / Output, điểm, lỗi, cách sửa | `Input/` → `Output/<video>_<YYYYMMDD_HHMMSS>/report.html` (mỗi lần chấm một thư mục riêng) |
| Số liệu, biểu đồ chứng minh | `Output/_tong_hop/` (độ phủ, điểm bỏ-một-video, chuẩn HLV, thời gian được chấm); **tự thêm người tập khi có video** |

## Cài đặt

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt                          # hoặc: pip install -e .
```
Python ≥ 3.9. Model MediaPipe (`models/pose_landmarker_full.task`) đã kèm theo.

## Chạy

```bash
python -m badminton3d run                                # chạy TẤT CẢ video trong Input/ -> Output/
python -m badminton3d analyze Input/trainee_serve_01.mp4 # chạy MỘT video
```
Mở `Output/_tong_hop/index.html` (tổng hợp) hoặc `Output/<video>_<thời điểm chấm>/report.html` (từng lần chấm). Gói đã kèm kết quả chạy mẫu trên 9 video được chọn (4 HLV + 5 người tập; xem `docs/SELECTION.md`).

**Với video mới:** đặt `trainee_ready_01.mp4` / `trainee_serve_01.mp4` vào `Input/` (đặt tên theo `<role>_<action>_<id>.mp4`, xem `Input/README.md`) rồi `run`. Video người tập sẽ tự xuất hiện trong các biểu đồ tổng hợp, tách nhóm với HLV.

**Dựng lại chuẩn khi có thêm video HLV đúng:**

```bash
python -m badminton3d build-reference ready Input/coach_ready_01.mp4 Input/coach_ready_04.mp4
python -m badminton3d build-reference serve Input/coach_serve_02.mp4 Input/coach_serve_07.mp4
```

| Lệnh | Việc làm |
|---|---|
| `run` | toàn bộ `Input/` → `Output/` (báo cáo từng video + tổng hợp) |
| `analyze <video>` | một video |
| `build-reference <ready\|serve> <video...>` | dựng chuẩn từ video HLV |
| `coverage` | đo độ phủ: %Valid cũ → Valid theo từng góc → sau xử lý mất khớp |
| `evaluate` | điểm không lạc quan (bỏ-một-video) + biểu đồ tổng hợp |
| `record <ready\|serve>` | **quay video trực tiếp** từ webcam / điện thoại, dừng quay là chấm điểm ngay (Output y như `analyze`) |
| `check <video>` | kiểm tra chất lượng video: FPS, rung máy, kích thước người, nhiễu pose |
| `config` | in cấu hình đang dùng (`config/badminton3d.yaml`) |

## Kết quả mỗi lần chấm (`Output/<session_uid>/`)

`session_uid = <tên_video>_<YYYYMMDD_HHMMSS>` (ví dụ `trainee_serve_01_20261204_231000`) nên **chạy lại cùng một video không ghi đè** kết quả cũ. Thêm `--no-timestamp` để giữ tên cũ `Output/<tên_video>/` (nên dùng khi chạy đánh giá hàng loạt `run` / `evaluate`).

`report.html` (báo cáo chính) · `report.json` · `dashboard.png` · `angles_timeline.png` · `quality.png` · `overlay.mp4` · `angles.csv` · `pose.csv` · `snapshots/err_<stt>_<góc>.png` (ảnh chụp khoảnh khắc mắc lỗi: khung xương, đoạn lệch màu đỏ, nhãn lỗi đỏ). Chi tiết: `Output/README.md`, `docs/SESSIONS_DB.md`.

`report.json` có thêm `session_uid`, `scored_at`, `processing_time_s` (giây, từ lúc đọc video đến khi xuất xong báo cáo), `input_video_path`/`output_dir` (tương đối so với thư mục gốc dự án) và từng lỗi có `pause_frame` + `snapshot_path`.

### Lịch sử học viên (SQLite)

`analyze` và `record` tự ghi buổi vừa chấm vào `app_data/badminton3d.db`:

```bash
python -m badminton3d analyze Input/trainee_serve_01.mp4 --student-code HV001 --student-name "Nguyễn Văn A"
python -m badminton3d analyze Input/trainee_serve_01.mp4 --no-db            # không ghi CSDL
```

```python
from badminton3d.database import BadmintonDB
db = BadmintonDB()
db.get_student_history("HV001", exercise="serve")   # các buổi tập, mới nhất trước
db.get_top_errors("HV001")                           # lỗi hay mắc nhất, xếp theo tổng điểm mất
```

## Giao diện đồ họa đa môn (Streamlit)

Giao diện là **đa môn thể thao**: ô **«Chọn Môn thể thao»** ở đầu thanh bên (mặc định Cầu lông) tự nạp bài tập, thư mục video (`Input/<môn>/`), chuẩn HLV (`Reference/<môn>/`) và cấu hình (`config/<môn>.yaml`) từ `config/sports.yaml`; không có tên bài tập nào được ghi cứng trong `app_ui.py`. Nút **«➕ Thêm Môn thể thao / Bài tập mới»** tạo nhanh thư mục và file YAML mẫu cho môn mới. Chấm điểm môn mới cần gắn engine của môn đó: xem `docs/MULTISPORT.md` và mẫu `docs/engine_template.py`.

```bash
pip install streamlit            # hoặc: pip install -r requirements.txt
streamlit run app_ui.py
```
Sáu tab, tiếng Việt: **Chấm điểm Video** (chọn/tạo hồ sơ học viên ngay tại chỗ, chọn tay trái/phải và xem điểm, overlay, lỗi, ảnh chụp, biểu đồ) · **Quay & Chấm trực tiếp** (webcam/camera điện thoại, phản hồi khung xương và cảnh báo theo từng khung hình; điểm chính thức sau khi dừng quay) · **Chuẩn HLV & Cấu hình** (dựng chuẩn từ 1–3 video và chọn tay thủ công) · **Thống kê & Báo cáo tổng hợp** · **Tra cứu học viên / HLV** (tạo hồ sơ kể cả khi chưa có video, xem lịch sử và gỡ liên kết) · **Hướng dẫn** (các bước riêng cho học viên và HLV). Tạo hồ sơ nhanh ở tab chấm giữ nguyên video đang chọn, không cần chuyển tab. Nút xóa hồ sơ/buổi tập cần xác nhận và chỉ xóa bản ghi/liên kết trong SQLite; video đầu vào, báo cáo và file chuẩn được giữ. Giao diện gọi lõi qua `badminton3d/ui_backend.py`; xử lý ở `runner`, `cli` và DB SQLite. Video overlay được chuyển sang H.264 bằng ffmpeg (có sẵn qua `imageio-ffmpeg` nếu cài) để trình duyệt phát được; không có ffmpeg thì hiện khung hình chính và nút tải. Tab quay trực tiếp cần chạy Streamlit **trên máy có camera**.

## Quay trực tiếp

```bash
python -m badminton3d record serve --racket-hand right      # webcam 0: bấm nút xanh (hoặc SPACE) để quay, bấm lại để dừng
python -m badminton3d record ready --source 1               # webcam thứ hai
python -m badminton3d record serve --source http://192.168.1.5:8080/video   # điện thoại làm webcam (IP Webcam, DroidCam...)
```
Dừng quay là hệ thống lưu `Input/trainee_serve_liveNN.mp4` rồi chấm, ghi lịch sử và mở `Output/<video>_<thời điểm>/report.html` (cùng định dạng với video có sẵn). Trong lúc quay, cảnh báo là phản hồi tức thời theo khung hình và pha serve gần nhất; điểm/lỗi cuối cùng vẫn do phân tích toàn video xác nhận. Chưa thử với webcam thật trong gói này — xem `docs/RESULTS.md` mục 12.

## Kiểm tra lỗi riêng của phát cầu và chất lượng video

Báo cáo serve có thêm **vung xả đà quá dài** (bắt được) và **nhấc gót** (số đo có, ngưỡng để bạn chỉnh trong `config/badminton3d.yaml` mục `faults`), mỗi lỗi có mức nhẹ/nặng và điểm trừ; mỗi báo cáo có mục "Chất lượng video (FPS, rung, nhiễu)". Nhiều người trong khung: khai báo `person_roi` (xem `Input/README.md`) hoặc bật YOLO (`models/README.md`).

## Quy định quay video

Camera cố định (chân đế), thấy toàn thân, **người chiếm ≥ 50% chiều cao khung**, một người mục tiêu; **cùng góc quay với video dựng chuẩn** (hệ thống cảnh báo khi lệch quá 30°); **bài serve quay từ phía tay vợt**. Lý do và số liệu: `docs/RESULTS.md` mục 2.

## Cấu trúc

```
Input/            video cần chấm (+ file đánh dấu tay <video>.json, tuỳ chọn)
Reference/        chuẩn HLV: ready.json, serve.json
Output/           kết quả (mẫu kèm theo)
config/           badminton3d.yaml — mọi ngưỡng
badminton3d/      mã nguồn: pose_io · cleaning · angles · signals · segment · features · reference · scoring · coverage
                  · charts · render · report · runner · batch · cli
tests/            119 kiểm thử (dữ liệu giả lập, không cần video)
docs/             MULTISPORT.md (kiến trúc đa môn) · engine_template.py · METHOD.md (phương pháp) · RESULTS.md (số liệu, hiệu chỉnh, hạn chế) · SELECTION.md + selection_table.csv (lọc video)
models/           pose_landmarker_full.task
```

## Kiểm thử

```bash
python -m unittest discover -s tests -t . -v
```

## Tình trạng và hạn chế (đọc trước khi dùng điểm số)

- **Người tập sai đã có (18 video, chọn 5)** nhưng **chưa có nhãn lỗi có chủ đích** từng video, nên chưa đo được tỉ lệ bắt lỗi theo nhãn. Ready: 7/7 người tập sai bị bắt (29–41 điểm, HLV 93–94). Serve: lỗi nặng bị bắt, lỗi nhẹ (thân đổ ra trước) vẫn được "Tốt" — xem `docs/RESULTS.md` mục 3.
- **Chuẩn dựng từ 2 video mỗi bài; **chưa có `coach_ready` cùng bối cảnh quay với người tập****; dung sai tối thiểu đã hiệu chỉnh bằng dữ liệu (`docs/RESULTS.md` mục 5) nhưng chỉ trên 2–3 video HLV.
- **Góc 3D thay đổi theo góc quay**; video lệch góc so với chuẩn có điểm kém tin cậy (đã cảnh báo).
- **Tay vợt bị che** khi quay từ phía đối diện: `coach_serve_05` (đã chuyển vào `_luu_tru`) không tự phát hiện được cú phát. Với video mới nên khai báo `racket_hand` trong `Input/<video>.json`.
- **Đứng yên chưa chắc là sẵn sàng** (`coach_ready_03`). Bộ **nhận diện tư thế đang tập** và **so khớp chuỗi thời gian DTW** là bước tiếp theo (`docs/RESULTS.md` mục 7–8).
