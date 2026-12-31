# Danh sách chức năng

| Redesign | Chức năng |
| --- | --- |
| Trang chủ | Hai thẻ Điền kinh và Cầu lông, Việt/Anh và sáng/tối |
| Điền kinh | Hướng dẫn và xác nhận, video/YAML, LightGBM V5 và đánh dấu thủ công, kết quả theo pha và báo cáo. Thanh trên có cỡ chữ và lịch sử riêng |
| Cầu lông | Video Ready/Serve, tay trái/phải chọn thủ công, hồ sơ học viên/HLV, camera có phản hồi khung xương trực tiếp, chuẩn HLV và cấu hình, Run & Evaluate, hướng dẫn, tra cứu và xóa an toàn |
| Media | Zoom, pan, fullscreen, đổi vùng bằng QSplitter, timeline và ảnh lớn |
| Xuất | PDF/TXT Điền kinh, PDF/CSV/JSON/PNG/MP4 theo kết quả có sẵn, HTML gốc và bảng CSV tổng hợp Cầu lông |
| Dữ liệu | SQLite hiện tại, bản YAML Cầu lông riêng, báo cáo và chuẩn phiên bản. Hồ sơ Cầu lông gốc đọc riêng |
| Đối chiếu chi tiết | [Chức năng nguồn và kiểm thử](REDESIGN_MATRIX.md) |

## Mốc triển khai V1.1

Đây là chức năng của giao diện trước Redesign. Mã và dữ liệu cũ còn trong dự án.

| Chức năng | Trạng thái |
| --- | --- |
| Windows native, chín trang, chủ đề sáng/tối, cỡ chữ | Hoạt động qua giao diện Qt |
| Tiếng Việt/Anh | Thiết lập áp dụng cho điều hướng, nhiều trường và thao tác chính. Thông báo động, câu hướng dẫn và nội dung engine còn tiếng Việt |
| Dashboard và biểu đồ | Lấy số liệu SQLite. Xu hướng tách theo bài tập, cùng bộ lọc cho các biểu đồ |
| Nhập tệp, kéo/thả, metadata, phát video và chọn ROI | Hoạt động. ROI nhập bốn tọa độ chuẩn hóa |
| Badminton Ready và Serve | Suy luận thật qua MediaPipe. Có đoạn ổn định hoặc từng lần phát, quality gate, lỗi, overlay và ảnh khi engine có dữ liệu |
| Duyệt và chấm Sprint | v5, xác nhận pha và chấm V3.2 đã được kiểm thử từ pose thật lưu sẵn. Trích pose video cần RTMPose-M, YOLO và dependency Sprint |
| Timeline và phát lại | Seek, frame trước/sau, 0.25×–2×, giữ frame và zoom khi chuyển gốc/overlay, tùy chọn dừng tại lỗi |
| Trình xem video và ảnh V1.1 | Zoom 50–400%, zoom theo con trỏ, kéo vùng quan sát, mở rộng, fullscreen, thanh chia vùng, thư viện snapshot và lưu ảnh gốc |
| Kiểm định AI V1.1 | Sáu tab, sáu bộ lọc, đối chiếu HLV, OOF, LOO, chất lượng khớp, hiệu suất, dấu vết phiên bản và HTML |
| Hồ sơ, lịch sử, tiến bộ | Tạo/sửa/lưu trữ hồ sơ, liên kết video, lọc phiên, xem lại và so sánh phiên tương thích |
| Chuẩn kỹ thuật | Đọc chuẩn và nguồn video. Dựng lại chuẩn cầu lông vào kho Desktop. Sprint xem nguồn và tham số V3.2 |
| Báo cáo PDF, CSV, JSON, PNG, overlay MP4 | Đã xuất từ hai bài cầu lông và kiểm tra PDF tiếng Việt |
| Webcam | Có chọn chỉ số camera hoặc URL, preview overlay khung xương/phản hồi tức thời theo chuẩn HLV, bộ đếm, ghi video khung hình gốc và chuyển vào phân tích. Phần cứng camera thực tế cần kiểm chứng trên máy demo |
| Đóng gói | Hồ sơ PyInstaller onedir cho Desktop và cầu lông, bên cạnh tùy chọn gói thư viện Sprint khi có tài nguyên |

