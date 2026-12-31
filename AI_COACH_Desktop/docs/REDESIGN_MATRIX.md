# Đối chiếu chức năng hai giao diện nguồn

Redesign chạy trong một cửa sổ PyQt5. Mỗi môn có tab và kho làm việc riêng trên cùng SQLite Desktop. Nhóm chức năng tạo môn/bài mới trong hai giao diện cũ nằm ngoài yêu cầu Redesign. Màn quản lý chung và Kiểm định AI V1.1 giữ mã nguồn trong dự án để bảo toàn lịch sử phát triển.

## Điền kinh

| Chức năng gốc | Tệp nguồn, thành phần và xử lý | Tương ứng trong Desktop | Kiểm thử |
| --- | --- | --- | --- |
| Điều hướng, năm tab, cỡ chữ, Việt/Anh, sáng/tối, trang chủ và lịch sử | `gui_app/main.py`, `pages/home_page.py`, `pages/sport_page.py` · QMainWindow và QTabWidget | `ui/sports_window.py`, `ui/athletics/workspace.py` · thanh trên và tab theo môn | Kiểm thử mở, đổi môn, thứ tự tab, đổi ngôn ngữ giữ biểu mẫu, đổi theme |
| Hướng dẫn quay, cắt clip, nhận biết pha, chân trước, điều khoản và xác nhận | `tabs/running_guide.py`, `resources/running_guide.py` · nội dung VI/EN và khóa xác nhận tới cuối thanh cuộn | `ui/athletics/guide.py` đọc nội dung gốc và áp dụng quy trình cuộn, tích, tiếp tục | Kiểm thử khóa/mở ô xác nhận và chuyển tab |
| Bốn sơ đồ và video HLV02 | `gui_app/tabs/running_guide.py`, `DOCUMENT/D.Huong_dan_quay_cat_video_chuan.docx` | Ảnh PNG trích nguyên byte từ media 3, 7, 9, 8. Video đọc đường dẫn gốc hoặc đường dẫn do người dùng chọn | Đối chiếu media theo chú thích Word. Thiếu tệp HLV02 gốc trong workspace |
| Chọn/chọn lại/xóa video, xem trước, thông số, học viên, giờ quay, ghi chú, cảnh báo FPS | `tabs/upload_tab.py`, `services/file_service.py`, `services/pipeline_service.py` · metadata OpenCV và sao chép phiên | `SprintWorkspace`, trình xem Desktop và worker prepare | Video MOV thật, giữ SHA-256 và metadata, kiểm tra biểu mẫu |
| Chọn, xem và kiểm tra YAML | `tabs/upload_tab.py`, `widgets/yaml_viewer.py`, `services/config_service.py` · SportConfig | Worker gọi bộ kiểm tra gốc và lưu YAML thực tế cùng phiên | YAML hợp lệ và YAML hỏng đi qua QProcess |
| Trích pose, tự đề xuất pha V5, đánh dấu thủ công khi model pha lỗi | `tabs/phase_tab.py`, `workers/pose_phase_worker.py`, `services/pipeline_service.py` | Desktop Sprint adapter, hiển thị pose cache và sử dụng mốc được duyệt | Kiểm thử video thật, chế độ mất registry với pose thật |
| Timeline, kéo mốc, đặt mốc ở frame hiện tại, thay bước, Undo/Redo, reset, vắng pha, gợi ý và xác nhận chân trước | `widgets/phase_timeline.py`, `tabs/phase_tab.py`, `services/phase_review_service.py` | `ui/widgets/phase_review.py` và timeline frame | Kiểm thử thao tác duyệt và chặn chấm khi chưa xác nhận |
| Chấm điểm, kết quả, trọng số, giá trị đo/chuẩn, hướng dẫn sửa, lỗi đo lường và pha tham khảo | `tabs/result_tab.py`, `widgets/phase_score_cards.py`, `findings_panel.py`, `workers/score_worker.py` | `ResultPage` Điền kinh đọc điểm và chi tiết từ adapter gốc | Đối chiếu video thật, điểm và raw result. Pha Chạy lao có trọng số 0 theo YAML mặc định |
| Video xương, tự dừng, dừng cảnh báo, tiếp tục, chuyển lỗi, lưu MP4 và sửa pha | `tabs/result_tab.py`, `services/event_builder.py`, `workers/export_video_worker.py` | `ResultPage`, `VideoPlayer`, MP4 overlay lặp khung 2 giây tại mốc và phiên mới khi chấm lại | Kiểm thử thao tác xem, ca chấm lại lưu UID mới và đối chiếu số frame MP4 |
| Xem trước, PDF/TXT, ảnh pha, tiếp tục cùng/khác học viên và về trang chủ | `tabs/report_tab.py`, `services/report_service.py`, `services/progress_report.py` | Báo cáo Sprint trong Qt, báo cáo dịch vụ, lỗi lặp lại và tiến bộ cùng cấu hình | Ca xuất PDF/TXT thật. Dùng hộp thoại khi rời lượt chấm chưa xuất |
| Tìm học viên, lịch sử, điểm và độ tin cậy, chi tiết/video/báo cáo, CSV, xóa bản ghi | `pages/history_page.py`, `services/db_service.py` · truy vấn SQLite | `SprintHistory` hỏi xác nhận trước khi xóa, lọc `sport_id=athletics` | Lịch sử sau khi chấm. Bảo toàn database hiện hành, tệp phiên vẫn ở kho Desktop |

## Cầu lông

| Chức năng gốc | Tệp nguồn, thành phần và xử lý | Tương ứng trong Desktop | Kiểm thử |
| --- | --- | --- | --- |
| Sáu tab gồm hướng dẫn, chấm, camera, chuẩn, thống kê và tra cứu | `app_ui.py` · các tab Streamlit | `SportsWindow` và `ui/badminton/` · sáu tab Qt | Điều hướng, Việt/Anh, sáng/tối và cửa sổ Windows |
| Chọn Ready/Serve, từ Input, hồ sơ học viên hoặc máy; chọn tay trái/phải thủ công, ROI, chú thích, thời gian, trích lại pose | `app_ui.py` tab 1, `badminton3d/ui_backend.py`, `runner.py` | `BadmintonVideo` và adapter. Cache kiểm tra SHA video, model, tham số pose, ROI; video đã gắn được lọc theo hồ sơ | Hai ca video thật, giữ điểm engine gốc. Nút xem báo cáo có sẵn lấy từ Output |
| Tiến trình, điểm/xếp loại/lần tập, bảng lỗi, điểm có thể cải thiện, overlay, snapshot, dashboard, góc, quality và HTML | `app_ui.py` render_result, `runner.py`, `snapshots.py`, `report.py` | `ResultPage` đọc JSON và hình thật, trình phát Qt, QTextBrowser | Ready và Serve đi qua QProcess. Kiểm tra asset và các nhóm hiển thị |
| Chọn webcam/URL, bài, tay, thời lượng, xem trước skeleton/cảnh báo theo chuẩn HLV, Space quay/dừng, Q hủy, lưu và chấm | `app_ui.py` tab 2, `record.py`, `live_feedback.py` | `CameraDialog`, `CameraWorker`, `LiveFeedback` chạy riêng trong luồng nền; tệp ghi giữ khung gốc và tự gọi chấm sau ghi | Cơ chế preview được nối với bộ vẽ overlay. Chưa có ca webcam hoặc camera điện thoại vật lý |
| Xem chuẩn Ready/Serve, nguồn HLV, giá trị, dung sai, mức và khoảng, tải/chọn HLV, dựng chuẩn | `app_ui.py` tab 3, `engine_badminton.py`, `reference.py` | `BadmintonReference` đọc chuẩn, thư viện và dựng bản riêng qua worker thật | Đọc hai chuẩn. Dựng Ready từ video thật trong kho QA |
| Ngưỡng xả đà, nhấc gót, điểm trừ, điểm trần, tham số nâng cao, sao lưu | `engine_badminton.py` quick_settings, `ui_backend.py` save_config | Đọc form từ engine, chỉnh YAML và lưu trong `storage/config` | Sửa thử điểm trần, đối chiếu SHA-256 bản sao lưu và YAML gốc |
| Run & Evaluate, bảng điểm, kết quả từng video, độ phủ, LOO, biểu đồ chuẩn, HTML và xuất | `app_ui.py` tab 4, `ui_backend.py`, `batch.py` | QProcess chạy batch nguyên bản. Adapter đổi biểu thức định dạng HTML tương đương để Python 3.11 đọc được | Chạy thật 10/10 video được chấm. Có evaluation.csv, results.csv, coverage và biểu đồ |
| Tra mã/tên học viên, hồ sơ, liên kết video, lịch sử, chi tiết, tiến bộ, lỗi thường gặp | `app_ui.py` tab 5, `database.py` | `LookupWorkspace`, `PeoplePage` lọc môn, dữ liệu nguồn có tab đọc riêng | Kiểm thử lọc môn, hai phiên thật, phát video gốc/overlay đã liên kết |
| Tra cứu HLV, hồ sơ, video mẫu theo bài, xem tham chiếu, gỡ liên kết và xóa hồ sơ an toàn | `app_ui.py` tab 5, `database.py` | `PeoplePage` HLV, video được gắn theo hồ sơ và tay cầm vợt thủ công, bảng video, trình xem nội tuyến, QSplitter | Dùng video HLV được liên kết tường minh; xóa chỉ tác động DB, không xóa tệp nguồn |

## Chức năng dùng chung

Zoom 50–400%, kéo vùng nhìn và điểm neo con trỏ dùng trên cùng bề mặt vẽ Qt. Fullscreen di chuyển trình xem hiện hành cùng bộ giải mã. QSplitter ghi kích thước riêng theo màn hình. Các thao tác timeline và visual chạy theo frame, còn worker nhận tệp đầu vào nguyên byte. Định dạng báo cáo xuất theo asset có sẵn. Theme và ngôn ngữ lưu trong cấu hình Desktop. Lời nhận xét động và HTML do engine gốc sinh giữ ngôn ngữ của nguồn.

