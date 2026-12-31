# Kiến trúc Desktop

## Không gian làm việc Redesign

`run_app.bat` mở `SportsWindow`. Trang chủ có hai lựa chọn. `ui/athletics` tổ chức hướng dẫn, cấu hình, pha, kết quả, báo cáo và lịch sử Điền kinh. `ui/badminton` tổ chức chấm video, camera trực tiếp, chuẩn HLV, đánh giá tổng hợp, tra cứu hồ sơ và hướng dẫn. Hai không gian dùng chung `VideoPlayer`, `MediaSurface`, `ImageViewer`, splitter và QProcess. `MainWindow` của V1.1 còn trong mã nguồn để giữ cách mở lại và kiểm thử cũ.

`sprint_yaml` gọi bộ kiểm tra YAML của Điền kinh. Worker đóng dấu trạng thái duyệt pha và chân trước. Nếu V5 lỗi sau khi có pose hợp lệ, yêu cầu đánh dấu thủ công. Chấm lại pha tạo UID mới từ pose và cấu hình đã lưu, bảo toàn phiên cũ.

Phần Cầu lông dùng cấu hình từ `storage/config/badminton3d.yaml` khi đã lưu qua Desktop. Video mẫu được gắn với hồ sơ HLV và tay cầm vợt do người dùng chọn. Dựng chuẩn tạo hồ sơ tham chiếu phiên bản riêng. Run & Evaluate tạo riêng Input, Reference và Output dưới `storage/badminton/evaluations/<uid>`. Adapter tương thích hai biểu thức định dạng HTML cho Python 3.11 rồi gọi batch gốc trong bộ nhớ. QTextBrowser chỉ đọc HTML và tài nguyên tệp cục bộ thuộc phạm vi báo cáo. Camera ghi khung hình gốc trong khi một luồng riêng dùng `badminton3d.live_feedback` vẽ phản hồi tạm thời lên preview; kết quả chính thức vẫn chạy trên video đã ghi sau khi dừng.

SQLite Desktop tiếp tục dùng schema 1. Lịch sử tra theo mã môn/bài. Tra cứu Cầu lông dùng liên kết đã có, phiên đã lưu hoặc hồ sơ được đăng ký trong tab Cầu lông. Cơ sở dữ liệu gốc của Cầu lông được mở đọc trong mục hồ sơ nguồn. Luồng mặc định tự ghi kết quả lượt chấm vào SQLite Desktop. Đầu ra kiểm thử dùng kho riêng.

## Thành phần dùng chung

| Thành phần | Trách nhiệm |
| --- | --- |
| main.py và ui/ | Khởi động Qt, điều hướng, nhập video, duyệt pha và xem kết quả |
| core/ | Cấu hình, mã bài tập, định danh phiên, chuẩn dữ liệu và hàm băm |
| engines/ | Kiểm tra tài nguyên, gọi API nguồn cho từng bài và chuẩn hóa |
| workers/ | QProcess phân tích/xuất/dựng chuẩn, QThread ghi camera và luồng nền riêng cho phản hồi khung xương trực tiếp |
| database/ | SQLite, migration, truy vấn hồ sơ và phiên |
| services/ | Ghi phiên, kiểm tra video, chuẩn kỹ thuật, tiến bộ và xuất |

## Luồng phân tích

1. Giao diện lưu yêu cầu dưới dạng JSON UTF-8 và mở tiến trình riêng. Tệp nhật ký đặt trong storage/jobs. Tiến độ là tên công đoạn khi engine chưa có bộ đếm.
2. Worker kiểm tra tệp đầu vào và tài nguyên rồi cấp UUID. Mỗi phiên giữ bản video làm việc, băm SHA-256, metadata và tham số.
3. Sprint gọi RTMPose-M và YOLO/ByteTrack qua Pipeline của nhánh gốc. Worker lưu pose và mốc đề xuất LightGBM v5/HSMM. Sau khi người dùng sửa hoặc chấp nhận mốc và xác nhận chân trước, worker lưu PhaseSet có nhãn auto_reviewed rồi mới gọi scorer.
4. Adapter Sprint xử lý extractor cũ yêu cầu đủ bốn khóa. Bộ dựng summary tương ứng pha vắng mặt trả về dữ liệu trống để scorer dùng nhánh thiếu summary có sẵn. Các pha hiện diện đi qua cùng bộ trích đặc trưng và quality gate. Trọng số lấy từ YAML của engine.
5. Cầu lông gọi badminton3d.runner.process_video với exercise truyền tường minh, force_pose và thư mục phiên riêng. Adapter đọc chú thích người dùng nếu được bật rồi chuyển ROI, tay vợt hoặc mốc bằng sidecar trong phiên. Báo cáo HTML do engine tạo là artifact lưu trữ, còn giao diện chạy bằng Qt.
6. Worker lưu report.json, raw_result.json và config_snapshot.yaml. Giao diện lưu phiên vào SQLite bằng một giao dịch. Khi xem lịch sử, giao diện đọc kết quả và artifact đã lưu.
7. Xuất báo cáo qua tiến trình riêng. Tệp đích chỉ được thay thế sau khi xuất thành công.

## Phân tách engine

Tiến trình chỉ nhập mã nguồn của engine được gọi. Điều này tránh xung đột với package core của Sprint và cho phép mỗi adapter giữ cách giải đường dẫn tài nguyên của engine. Môi trường làm việc của engine trỏ vào kho Desktop. Các engine gốc được lấy từ đường dẫn đã cấu hình.

## Truy vết

Bản cấu hình của phiên gồm tham số thực tế, dấu vết nguồn chuẩn, phiên bản engine/mô hình và hàm băm liên quan. Sprint giữ thêm nguồn mốc, quyết định duyệt pha và chân trước. Cầu lông chỉ dùng lại pose khi video, model, cấu hình pose và ROI trùng nhau. Lịch sử là nguồn dữ liệu của biểu đồ, quản lý học viên và báo cáo.

## Trình xem và mã lưu trữ V1.1

MediaSurface vẽ khung hoặc ảnh gốc qua một hình chữ nhật giữ tỷ lệ. Điểm trung tâm trong tọa độ chuẩn hóa cho phép chuyển giữa nguồn gốc và overlay có kích thước khác nhau. Fullscreen di chuyển widget hiện có cùng bộ giải mã, thanh điều khiển và timeline trong kết quả. Công cụ zoom chỉ đọc frame và ảnh.

Worker verification đọc tệp đánh giá, phiên bản và SQLite trong tiến trình riêng. Các phép tính, nguồn và giới hạn nằm trong services/verification*.py. Giao diện chỉ lọc, hiển thị và mở nguồn. Worker verification_export tạo HTML từ dữ liệu đã lọc và cùng hàm vẽ biểu đồ. Nhật ký lỗi phân tích bổ sung từ V1.1 nằm trong storage/verification_attempts. Bố cục chia vùng nằm trong storage/viewer-layout.ini.

