# Cơ sở dữ liệu

SQLite nằm tại storage/database/ai_coach.db. Lần khởi động đầu áp dụng database/migrations/001_initial.sql, bật foreign keys và đặt user_version=1. Cơ sở dữ liệu chạy WAL và mỗi kết nối dùng giao dịch riêng.

| Bảng | Vai trò |
| --- | --- |
| students, coaches | Hồ sơ có mã duy nhất, tên, ghi chú và trạng thái hoạt động |
| sports, exercises | Danh mục môn và bài tập, khóa ngoại bài tập → môn |
| sessions | UUID, học viên, bài tập, thời điểm, điểm, trạng thái, phiên bản và hai bản JSON gốc/chuẩn hóa |
| session_phases, session_repetitions | Các pha và lần/đoạn có thứ tự, liên kết UUID |
| session_features, session_findings | Số đo và phản hồi từng phiên, hỗ trợ giá trị NULL |
| session_artifacts | Đường dẫn tương đối theo thư mục phiên |
| reference_profiles, reference_videos | Phiên bản chuẩn, trạng thái áp dụng và video thư viện theo HLV/bài tập |
| student_videos | Video luyện tập được liên kết ngoài hoặc trong kho |
| app_settings | Bản ghi thiết lập ứng dụng gần nhất |

Đường dẫn thư mục phiên tương đối theo storage. Một hồ sơ HLV chỉ liên kết một bản cùng nội dung cho mỗi bài tập. Bản ghi phiên được thêm một lần theo UUID. Gửi lại đúng dữ liệu dưới cùng UUID là thao tác idempotent. Thay đổi nội dung của UUID đã lưu gây lỗi và không ghi đè điểm. Xóa bản ghi phiên yêu cầu xác nhận và xóa các hàng con qua khóa ngoại. Video và tệp báo cáo còn trong storage.

Các cơ sở dữ liệu cũ được giữ riêng. Kiểm thử đọc báo cáo cũ trực tiếp từ tệp để kiểm tra khả năng chuẩn hóa.

