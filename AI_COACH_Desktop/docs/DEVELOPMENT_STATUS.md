# Trạng thái phát triển

## Bàn giao Redesign

| Nhóm tệp | Hạng mục |
| --- | --- |
| `ui/sports_window.py`, `ui/main_window.py`, `ui/i18n.py`, `ui/styles/theme.py` | Trang chủ hai môn, điều hướng ngang, lưu tùy chọn và chuyển giao diện tại chỗ |
| `ui/athletics/guide.py`, `workspace.py`, `history.py`, `ui/resources/sprint/*.png` | Năm tab và lịch sử Điền kinh, nội dung nguồn, ảnh trích từ tài liệu gốc |
| `ui/badminton/video.py`, `reference.py`, `aggregate.py`, `lookup.py` | Năm chức năng Cầu lông, báo cáo và hồ sơ nguồn trong Qt |
| `ui/pages/result.py`, `people.py`, `ui/widgets/workspace.py`, `common.py`, `phase_review.py`, `video.py` | Tái sử dụng kết quả và hồ sơ theo môn, mốc pha, trình xem ảnh/video/HTML |
| `ui/dialogs/camera.py`, `workers/camera_worker.py`, `workers/process_entry.py`, `workers/qt_process.py` | Webcam/URL, giới hạn thời lượng ghi, QProcess cấu hình, dựng chuẩn, đánh giá và xuất |
| `engines/sprint_engine.py`, `engines/badminton_engine.py`, `services/analysis_service.py`, `badminton_workspace.py`, `reference_service.py`, `report_service.py` | Cấu hình phiên, duyệt thủ công, lưu phiên chấm lại, cấu hình và batch riêng, mở/ghi báo cáo |
| `AI_COACH_Desktop.spec` | Khai báo kèm bốn ảnh hướng dẫn ở lần đóng gói tiếp theo |
| `tests/test_redesign.py`, README và sáu tài liệu trong `docs` | Hồi quy theo luồng mới, hướng dẫn và [bảng đối chiếu](REDESIGN_MATRIX.md) |

Redesign dùng `run_app.bat`. Kho SQLite giữ schema 1. Các tệp đóng gói V1.1 vẫn là bản trước Redesign. HLV02 chưa có video mẫu trong workspace. Camera được kiểm tra luồng ghi bằng nguồn video, chưa xác minh webcam/điện thoại vật lý.

## Bàn giao

Mã nguồn nằm trong AI_COACH_Desktop. Giao diện mặc định tiếng Việt và dùng PyQt5. Kết quả analysis chỉ xuất phát từ API hai engine, có bản gốc, cảnh báo, dữ liệu pose hoặc đặc trưng và cấu hình phiên để truy vết.

Hai bài cầu lông đã qua kiểm thử từ video đến SQLite, xem lại và xuất. Cơ chế dựng một phiên bản chuẩn Ready mới đã dùng thật video coach_ready_04.mp4. Sprint đã qua phân pha v5 và scorer V3.2 trên pose V001 lưu sẵn, với bước xác nhận trước khi chấm và xử lý pha Chạy lao vắng mặt trong adapter.

| Tệp hoặc nhóm tệp | Nội dung |
| --- | --- |
| main.py, run_app.bat, setup_env.bat, requirements.txt, requirements-sprint.txt | Điểm vào, bộ chạy và bộ cài Windows |
| AI_COACH_Desktop.spec, dist/AI_COACH_Desktop/ | Cấu hình PyInstaller và bản onedir đã kiểm chứng với Ready |
| config/app_config.yaml, config/sports.yaml | Thiết lập mặc định và danh mục bài |
| core/config_manager.py, core/result_schema.py, core/sport_registry.py | Đường dẫn và thiết lập, mô hình kết quả, danh mục |
| database/connection.py, database/repositories.py, database/migrations/001_initial.sql | Cơ sở dữ liệu và migration |
| engines/base_engine.py, engines/sprint_engine.py, engines/badminton_engine.py, engines/registry.py | Adapter hai engine |
| services/, workers/, ui/ | Luồng nghiệp vụ, tiến trình và giao diện |
| tests/test_desktop.py, tests/test_ui.py, tests/run_e2e.py, tests/run_sprint_cache.py | Kiểm thử và chạy xác minh |
| README.md, docs/ | Hướng dẫn cài/chạy và sáu tài liệu bàn giao |

## Các giới hạn còn lại

| Hạng mục | Điều kiện thực tế |
| --- | --- |
| Sprint từ video | Môi trường Python của Desktop đã có PyTorch CPU, Ultralytics và hai trọng số ở storage/models. Đã chạy IMG_7029.MOV qua trích pose và đề xuất pha. Checkpoint RTMPose-M Body7 công khai được dùng cho thử nghiệm tương thích. Khi tái lập kết quả đồ án, dùng checkpoint gốc đối chiếu bằng SHA-256 |
| Kiểm chứng camera | Không xác minh được phần cứng camera trong môi trường kiểm thử. Luồng ghi video đã được cài đặt |
| Dịch giao diện | English hỗ trợ điều hướng và các mục chính. Phản hồi engine, báo cáo và một số nhãn động sử dụng tiếng Việt |
| Chuẩn Sprint | Desktop xem chuẩn V3.2 và không chỉnh bảng trọng số của engine. Xây dựng lại chuẩn đa video chỉ có cho Ready và Serve |
| Điểm tổng Sprint | Dùng điểm thật của scorer. Engine Sprint không trả trường xếp loại tổng trong hợp đồng SprintStartFullResult nên trường grade để trống |
| Phiên cũ | Có kiểm thử đọc báo cáo gốc. Không có chức năng nhập hàng loạt lịch sử cũ vào SQLite mới |
| Dữ liệu cầu lông lưu trước quality gate mới | Có thể thiếu chỉ số. Adapter giữ các trường có sẵn và không điền lại số đo chưa được engine sinh ra |
| Đóng gói toàn bộ Sprint | Hồ sơ gói mở rộng chưa được kiểm thử. Dùng run_app.bat để chạy Sprint trong môi trường Python |

## Lỗi nguồn đã xác minh

- Badminton_3D/badminton3d/batch.py dòng 328 lỗi f-string trên Python 3.11. Adapter Desktop gọi runner, pose và reference trực tiếp.
- test_history_filter_and_order của SQLite gốc cầu lông vẫn cho thứ tự khác kỳ vọng. Desktop có truy vấn lịch sử và thứ tự tiến bộ riêng.
- Sprint extractor đòi khóa cho cả bốn pha. Adapter đưa pha vắng mặt vào nhánh bỏ qua summary của scorer mà không thêm số đo.
- v5 dùng scikit-learn 1.7.2 để tuần tự hóa LabelEncoder. Bộ cài Sprint ghim phiên bản này.
- Console Windows với mã hóa ANSI có thể lỗi khi in tiếng Việt. Launcher và worker dùng UTF-8.

## Bàn giao V1.1

| Tệp | Thay đổi |
| --- | --- |
| `ui/widgets/media.py`, `image_viewer.py`, `layout.py` | Thêm vùng hiển thị zoom/kéo, trình xem ảnh và lưu kích cỡ QSplitter |
| `ui/widgets/video.py`, `plot.py`, `ui/dialogs/camera.py` | Dùng vùng hiển thị chung, giữ điều khiển phát và mở ảnh/biểu đồ riêng |
| `ui/pages/analysis.py`, `result.py`, `people.py`, `settings_reference.py` | Cập nhật bố cục, trình xem chi tiết và ảnh lỗi, ảnh hồ sơ và tư liệu chuẩn |
| `ui/pages/verification.py`, `ui/main_window.py`, `ui/i18n.py` | Thêm trang Kiểm định AI, điều hướng, nhãn giao diện và thông tin phiên bản |
| `services/verification.py`, `verification_metrics.py`, `verification_sessions.py`, `verification_charts.py`, `verification_export.py`, `workers/process_entry.py` | Đọc và đối chiếu nguồn, tổng hợp lịch sử, vẽ biểu đồ, xuất HTML và ghi lỗi worker phân tích |
| `tests/test_verification.py`, `tests/test_ui.py` | Thêm kiểm thử số liệu, viewer, dữ liệu nguồn, bộ lọc và worker xuất báo cáo |
| `README.md`, `docs/ARCHITECTURE.md`, `FEATURES.md`, `USER_GUIDE.md`, `VERIFICATION.md`, `TEST_REPORT.md`, `DEVELOPMENT_STATUS.md` | Hướng dẫn sử dụng, phương pháp kiểm định, nguồn và kết quả QA |
| `.gitignore` | Bỏ qua thư mục build và dist riêng của V1.1 |

V1.1 dùng tiếp schema SQLite phiên bản 1 và kết quả gốc của hai engine. Bản `run_app.bat` dùng kho Desktop hiện tại và các tài nguyên Sprint được cấu hình tại máy. Bản `dist-v1.1/AI_COACH_Desktop` đóng gói theo cấu hình Cầu lông. Cầu lông thiếu tập nhãn độc lập cho sai số điểm, nhận diện lỗi và phân đoạn. Tệp đánh giá Sprint ghi cấu hình khác với YAML đang vận hành.

