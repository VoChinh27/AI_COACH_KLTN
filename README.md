# AI Personal Sports Coach

AI Personal Sports Coach là đồ án đánh giá và phản hồi kỹ thuật thể thao bằng thị giác máy tính. Hệ thống phân tích video, trích xuất tư thế khung xương, nhận diện pha động tác, so sánh với chuẩn huấn luyện viên và đưa ra điểm, lỗi kỹ thuật và gợi ý cải thiện.

Repository tích hợp ba thành phần:

| Thành phần | Vai trò chính |
|---|---|
| [AI_COACH_Desktop](./AI_COACH_Desktop/) | Ứng dụng desktop PyQt5 dành cho người dùng Windows; quản lý hồ sơ, lịch sử, báo cáo và kết quả phân tích |
| [AI_COACH_Main](./AI_COACH_Main/) | Engine và công cụ đánh giá xuất phát thấp chạy nước rút, trích pose, nhận diện pha, chấm điểm và tạo báo cáo |
| [Badminton_3D](./Badminton_3D/) | Engine cầu lông dùng MediaPipe 3D để đánh giá tư thế sẵn sàng và phát cầu trái tay |

## Tính năng

- Phân tích video xuất phát thấp và đánh giá các pha: vào chỗ, sẵn sàng, bộc phát, chạy lao.
- Phân tích tư thế sẵn sàng và phát cầu trái tay trong cầu lông.
- Trích xuất khung xương 2D/3D và trực quan hóa overlay.
- So sánh từng chỉ số góc/chất lượng chuyển động với chuẩn huấn luyện viên.
- Tính điểm, phát hiện lỗi kỹ thuật và đề xuất nội dung cần cải thiện.
- Lưu hồ sơ học viên, buổi tập và lịch sử kết quả bằng SQLite.
- Xuất báo cáo PDF/HTML/TXT kèm dữ liệu và biểu đồ.
- Cung cấp giao diện desktop Windows và các công cụ dòng lệnh cho nghiên cứu/reproduction.

## Kiến trúc

```text
AI_COACH_KLTN/
├── AI_COACH_Desktop/       # Giao diện PyQt5 và tích hợp engine
├── AI_COACH_Main/          # Pipeline xuất phát thấp
├── Badminton_3D/           # Pipeline và Streamlit UI cầu lông
├── README.md
└── (tài liệu/asset riêng của đồ án)
```

Luồng xử lý chung:

```text
Video đầu vào
  -> Trích xuất pose / landmark
  -> Làm sạch và chuẩn hóa dữ liệu
  -> Nhận diện/gắn nhãn pha
  -> Tính đặc trưng và góc
  -> So sánh với chuẩn
  -> Tính điểm, phát hiện lỗi và tạo báo cáo
  -> Lưu SQLite / xuất PDF hoặc HTML
```

## Yêu cầu

- Windows 10/11 được khuyến nghị cho ứng dụng desktop.
- Python 3.9 trở lên; Python 3.11 là phiên bản phù hợp cho gói desktop Windows.
- GPU là tùy chọn; CPU được hỗ trợ.
- Cần có MediaPipe, OpenCV, PyQt5 và các thư viện chuyên biệt tương ứng với từng engine.
- Tài nguyên model/trọng số cần được đặt đúng vị trí hoặc khai báo trong file cấu hình.

## Cài đặt và chạy nhanh

### 1. Từ giao diện desktop

Tại thư mục gốc repository trên Windows:

```powershell
.\AI_COACH_Desktop\setup_env.bat
.\AI_COACH_Desktop\run_app.bat
```

Nếu cần engine xuất phát thấp kèm PyTorch và Ultralytics:

```powershell
.\AI_COACH_Desktop\setup_env.bat sprint
.\AI_COACH_Desktop\run_app.bat
```

Có thể khởi động trực tiếp bằng Python:

```powershell
.\.venv\Scripts\python.exe .\AI_COACH_Desktop\main.py
```

Chi tiết: [Hướng dẫn ứng dụng desktop](./AI_COACH_Desktop/README.md).

### 2. Engine xuất phát thấp

```bash
cd AI_COACH_Main
python -m venv .venv

# Linux/macOS
source .venv/bin/activate

# Windows
.venv\Scripts\activate

python -m pip install --upgrade pip
python run_gui.py
```

Tài liệu bổ sung:

- [Hướng dẫn GUI xuất phát thấp](./AI_COACH_Main/gui_app/README.md)
- [Quy trình đánh giá và tái lập](./AI_COACH_Main/assessment/README.md)
- [Tóm tắt tài liệu dự án](./AI_COACH_Main/TOM_TAT_4_TAI_LIEU_AI_COACH.md)

### 3. Engine cầu lông

```bash
cd Badminton_3D
python -m venv .venv

# Linux/macOS
source .venv/bin/activate

# Windows
.venv\Scripts\activate

pip install -r requirements.txt
python -m badminton3d run
```

Chạy giao diện Streamlit:

```bash
streamlit run app_ui.py
```

Chi tiết lệnh và dữ liệu đầu vào: [README cầu lông](./Badminton_3D/README.md).

## Cấu trúc dữ liệu

Mỗi engine sử dụng một phần dữ liệu đầu vào/đầu ra riêng:

- `AI_COACH_Main/data/`: dữ liệu video, pose cache, đặc trưng và kết quả đánh giá.
- `AI_COACH_Main/models/`: mô hình nhận diện pha và model học máy.
- `AI_COACH_Main/weights/`: trọng số pose và YOLO.
- `AI_COACH_Main/reports/`: báo cáo và kết quả phân tích.
- `Badminton_3D/Input/`: video cần chấm và metadata lựa chọn tay.
- `Badminton_3D/Reference/`: chuẩn tư thế dựng từ video huấn luyện viên.
- `Badminton_3D/Output/`: báo cáo HTML/JSON, overlay và dữ liệu từng buổi chấm.
- `AI_COACH_Desktop/storage/`: database SQLite, phiên chấm, model, cấu hình và báo cáo ứng dụng.

Các thư mục video, model nặng, cache và dữ liệu cục bộ có thể không được lưu đầy đủ hoặc không phù hợp để commit trực tiếp. Tài nguyên bắt buộc cần được cung cấp theo README của từng thành phần.

## Kiểm thử

Chạy kiểm thử cầu lông:

```bash
cd Badminton_3D
python -m unittest discover -s tests -t . -v
```

Chạy kiểm thử GUI xuất phát thấp:

```bash
cd AI_COACH_Main
python -m pytest gui_app/tests -q
```

## Tài nguyên và giới hạn

- Điểm số phụ thuộc chất lượng video, góc quay, ánh sáng, tốc độ khung hình và độ che khuất khớp.
- Chuẩn cầu lông được dựng từ một tập video HLV nhất định; kết quả nên được diễn giải cùng điều kiện quay tương thích.
- Chuẩn xuất phát thấp và các ngưỡng chấm nên được xem trong phạm vi dữ liệu đánh giá đã thu thập.
- Kết quả hiện là hỗ trợ đánh giá kỹ thuật, không thay thế tư vấn chuyên môn của huấn luyện viên.
- Một số thư mục dữ liệu/video trong repository có thể chứa thông tin huấn luyện hoặc dữ liệu cá nhân; cần kiểm tra trước khi chia sẻ công khai.

## Tài liệu liên quan

- [Kiến trúc desktop](./AI_COACH_Desktop/docs/ARCHITECTURE.md)
- [Hướng dẫn sử dụng desktop](./AI_COACH_Desktop/docs/USER_GUIDE.md)
- [Cơ sở dữ liệu desktop](./AI_COACH_Desktop/docs/DATABASE.md)
- [Danh sách chức năng desktop](./AI_COACH_Desktop/docs/FEATURES.md)
- [Báo cáo kiểm thử desktop](./AI_COACH_Desktop/docs/TEST_REPORT.md)
- [Phương pháp cầu lông](./Badminton_3D/docs/METHOD.md)
- [Kết quả và hạn chế cầu lông](./Badminton_3D/docs/RESULTS.md)
