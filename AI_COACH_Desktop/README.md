# AI Personal Sports Coach Desktop

Ứng dụng Windows/PyQt5 dùng chung cho chạy xuất phát thấp, tư thế sẵn sàng và phát cầu trái tay. Các adapter gọi mã nguồn và tài nguyên của hai engine trong thư mục dự án. Ứng dụng lưu hồ sơ và lịch sử vào SQLite riêng.

## Giao diện Redesign

- Trang chủ chọn **Điền kinh** hoặc **Cầu lông**. Không gian Cầu lông có hướng dẫn riêng cho học viên/HLV, chấm video, camera có phản hồi trực tiếp, chuẩn HLV, đánh giá tổng hợp và tra cứu hồ sơ.
- Điền kinh khôi phục hướng dẫn quay, chọn và xem YAML, duyệt pha/chân trước, xem kết quả và xuất PDF/TXT. Lịch sử chỉ liệt kê Điền kinh.
- Cầu lông yêu cầu gắn hồ sơ học viên và chọn tay trái/phải thủ công trước khi chấm. Video mẫu được gắn với hồ sơ HLV. Camera hiển thị khung xương và phản hồi tạm thời theo chuẩn HLV; điểm cuối vẫn do phân tích toàn video tạo ra. Báo cáo HTML được đọc trong ứng dụng Qt.
- Tám nhóm thao tác dùng chung gồm zoom, kéo khung nhìn, toàn màn hình, thanh chia vùng, timeline, xuất, theme và ngôn ngữ.
- Dùng `run_app.bat` để mở giao diện Redesign với SQLite, đường dẫn và trọng số hiện tại. Các thư mục `dist` và `dist-v1.1` là bản đóng gói trước Redesign nếu còn trong workspace.

## Mở ứng dụng

Mở PowerShell tại D:\KLTN_K28_TKD và chạy lệnh sau.

~~~powershell
.\AI_COACH_Desktop\run_app.bat
~~~

Có thể gọi trực tiếp Python trong môi trường hiện tại của workspace.

~~~powershell
.\.venv\Scripts\python.exe .\AI_COACH_Desktop\main.py
~~~

Khi máy chưa có các gói cần thiết, cài Python 3.11 x64 rồi chạy hai lệnh sau.

~~~powershell
.\AI_COACH_Desktop\setup_env.bat
.\AI_COACH_Desktop\run_app.bat
~~~

Bộ cài mặc định có MediaPipe và phần giao diện. Dùng đối số sprint để cài thêm các gói điền kinh, bao gồm PyTorch do Ultralytics yêu cầu.

~~~powershell
.\AI_COACH_Desktop\setup_env.bat sprint
~~~

## Tài nguyên engine

Các đường dẫn mặc định trỏ tới AI_COACH_Main và Badminton_3D cùng cấp với AI_COACH_Desktop. Tên các tệp trọng số tối thiểu như sau.

| Bài tập | Mô hình và dữ liệu |
| --- | --- |
| Chạy xuất phát thấp | AI_COACH_Main/weights/rtmpose-m.onnx, AI_COACH_Main/weights/yolo11n.pt, AI_COACH_Main/models/phase_segmenter/registry.json và hai tệp của v5 được chỉ định trong registry, cấu hình V3.2 và các ReferenceModel nếu có |
| Tư thế sẵn sàng | Badminton_3D/models/pose_landmarker_full.task, Badminton_3D/config/badminton3d.yaml, Badminton_3D/Reference/ready.json |
| Phát cầu trái tay | Cùng MediaPipe và YAML, với Badminton_3D/Reference/serve.json |

Có thể đặt đường dẫn trọng số trong `desktop.local.yaml`. CPU là thiết bị mặc định. GPU Sprint cần CUDA khả dụng trong cả PyTorch và ONNX Runtime. Phần cầu lông dùng MediaPipe CPU theo cấu hình engine.

Cả hai bài cầu lông đã suy luận thật trên video dự án. Với Sprint, mở bằng run_app.bat để dùng môi trường Python có PyTorch, Ultralytics và ONNX Runtime. Bản EXE onedir mặc định chỉ kèm runtime cầu lông.

Trong workspace đã cấu hình, desktop.local.yaml trỏ đến RTMPose-M Body7 và YOLO11n COCO ở storage/models/. Khi chuyển sang máy khác, cài môi trường bằng setup_env.bat sprint và mang theo trọng số được cấu hình. Mở tab của môn để xem trạng thái engine ở thanh dưới. Dùng trọng số gốc và đối chiếu SHA-256 khi cần tái lập điểm đã báo cáo.

## Dữ liệu

- Cơ sở dữ liệu mặc định nằm tại storage/database/ai_coach.db.
- Mỗi lượt phân tích có một thư mục storage/sessions/<uid>. Lượt chấm thành công lưu vào SQLite. Nếu ghi thất bại, nút Lưu vào lịch sử cho phép thử lại.
- Màn hình kết quả mở được video gốc, overlay, mốc lỗi, ảnh và cảnh báo đã lưu mà không gọi lại mô hình.
- Các báo cáo mặc định xuất vào storage/reports. Đổi thư mục dữ liệu sẽ mở kho tại vị trí mới.
- Thiết lập khởi động nằm trong desktop.local.yaml. Các phiên đã lưu giữ bản cấu hình và chuẩn tại thời điểm chấm.

## Đóng gói Windows

Chạy các lệnh sau từ thư mục dự án với môi trường đã cài các gói Desktop.

~~~powershell
.\AI_COACH_Desktop\.venv\Scripts\python.exe -m pip install pyinstaller
.\AI_COACH_Desktop\.venv\Scripts\python.exe -m PyInstaller --noconfirm --workpath AI_COACH_Desktop\build --distpath AI_COACH_Desktop\dist AI_COACH_Desktop\AI_COACH_Desktop.spec
~~~

Giữ toàn bộ thư mục dist/AI_COACH_Desktop, gồm EXE và _internal. Cấu hình đóng gói mặc định gồm bộ chạy Desktop, ReportLab và MediaPipe. Khi chuyển sang máy khác, cung cấp hai thư mục engine theo bảng tài nguyên hoặc đặt đường dẫn trong desktop.local.yaml. Tệp .task, model phân pha, YAML và chuẩn phải đi cùng engine tương ứng. Trong cây thư mục dự án hiện tại, EXE tìm thư mục engine ở cấp trên. Kho dữ liệu của EXE mặc định nằm cạnh EXE.

Hồ sơ đóng gói Sprint có thể bật bằng AI_COACH_BUNDLE_SPRINT=1 sau khi cài requirements-sprint.txt và cung cấp đủ trọng số. Hồ sơ này còn cần kiểm thử toàn bộ từ video sau khi bổ sung tài nguyên.

## Bàn giao

- [Hướng dẫn sử dụng](docs/USER_GUIDE.md)
- [Kiến trúc](docs/ARCHITECTURE.md)
- [Thiết kế cơ sở dữ liệu](docs/DATABASE.md)
- [Danh sách chức năng](docs/FEATURES.md)
- [Đối chiếu giao diện và chức năng nguồn](docs/REDESIGN_MATRIX.md)
- [Báo cáo kiểm thử](docs/TEST_REPORT.md)
- [Trạng thái phát triển](docs/DEVELOPMENT_STATUS.md)

