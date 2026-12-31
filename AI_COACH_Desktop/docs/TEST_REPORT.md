# Báo cáo kiểm thử

## Giao diện Chạy bộ theo bản tham chiếu

| Hạng mục | Kết quả |
| --- | --- |
| Hồi quy Desktop | **26/26 đạt** trong 313,21 giây khi bật hai cờ kiểm thử video thật trong lệnh bên dưới |
| Giao diện Windows | Kiểm tra năm tab ở kích thước 1120 × 750 và xem trước báo cáo ở 1440 × 900. Kiểm tra xác nhận hướng dẫn, trạng thái trước và sau trích xuất pha, bốn thẻ điểm, cây chỉ số và chuyển video gốc/overlay giữ vị trí và zoom |
| Xuất báo cáo | Xuất đồng thời PDF và TXT từ giao diện trên phiên `IMG_7029.MOV`. Render cả ba trang PDF, kiểm tra bốn ảnh pha, dấu tiếng Việt, ký hiệu và số trang |

## Kết quả Redesign

| Nhóm | Bằng chứng kiểm thử |
| --- | --- |
| Hồi quy Desktop | 26/26 ca đạt khi bật kiểm thử video thật. Kiểm tra bổ sung xuất HTML tổng hợp giữ 7 biểu đồ và 10 liên kết báo cáo trên lần chạy batch |
| Điều hướng | Ảnh chụp Qt Windows tại 1120 × 750. Kiểm tra trang chủ, năm tab mỗi môn, hướng dẫn, cuộn xác nhận, bảng pha, giới hạn layout và HTML tổng hợp |
| Dark/Light và VI/EN | Chuyển trong cửa sổ mà biểu mẫu và tab hiện tại vẫn giữ. Nội dung Hướng dẫn dùng bản Việt/Anh gốc |
| Ba bài thực | Ready `trainee_ready_04.mp4` 37,42/100 và Serve `trainee_serve_01.mp4` 65/100 được chấm qua QProcess. So điểm với JSON nguyên bản của engine. Sprint `IMG_7029.MOV` đạt 73,8797582050046/100, trùng giá trị trước Redesign với cùng mốc và chân trước |
| Điều kiện chấm Điền kinh | YAML đúng/sai, mốc chưa chốt và chân trước chưa xác nhận. Kiểm tra nhánh thủ công bằng video thật khi registry V5 vắng. Với cùng mốc, điểm bằng luồng V5. Chấm lại tạo UID mới |
| Video và ảnh | Hồi quy zoom, pan, fullscreen, timeline, snapshot và chuyển gốc/overlay. Dùng video HLV liên kết thật để kiểm tra dừng/tự tiếp tục và khôi phục fullscreen. Ca MP4 có hai mốc kiểm thử tăng từ 513 lên 751 frame đúng công thức giữ lại 2 giây tại mỗi mốc |
| Quay video | CameraWorker ghi và mở lại MP4 từ nguồn video thử, kiểm tra giới hạn thời lượng. Webcam và camera điện thoại vật lý chưa kiểm thử |
| Chuẩn và YAML Cầu lông | Dựng Ready từ `coach_ready_04.mp4` trong kho QA. Lưu thử điểm trần, đối chiếu SHA-256 của cấu hình nguồn và bản sao lưu |
| Run & Evaluate | 10/10 video trong Input được chấm bằng batch gốc. Có results.csv, evaluation.csv, coverage, biểu đồ chuẩn và HTML. Worker chạy riêng và ghi trong `storage/badminton/evaluations` của kho QA |
| Báo cáo | Xuất TXT tiếng Việt và PDF có ảnh pha, mục tiến bộ và phản hồi. Mở báo cáo Cầu lông gốc trong QTextBrowser trên Windows |
| Phân tách dữ liệu | SQLite Desktop và SQLite Cầu lông nguồn đều trả `integrity_check = ok`. Các lượt QA lưu ở kho riêng. Tra cứu Desktop chỉ hiển thị phiên/video được liên kết đúng môn |

Lệnh kiểm thử trên Windows, chạy từ thư mục cha của Desktop.

~~~powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:QT_QPA_FONTDIR = "$env:WINDIR\Fonts"
$env:PYTHONPATH = (Join-Path $PWD "AI_COACH_Desktop/.deps")
$env:AI_COACH_REAL_E2E = "1"
$env:AI_COACH_REDESIGN_REAL = "1"
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider AI_COACH_Desktop/tests
~~~

Kiểm thử video thật cần các trọng số và clip mẫu của workspace. Tệp video HLV02 gốc hiện chưa có. Kết quả và lời nhận xét từ engine giữ văn bản nguồn.

## Kết quả các phiên bản trước

Môi trường kiểm thử Windows x64, Python 3.11.9, PyQt5 5.15.11, OpenCV 5.1, MediaPipe 1.3.0 và SQLite. Smoke test Qt chạy với màn hình offscreen và font Windows. Các database kiểm thử tách khỏi kho chính.

## Kết quả

| Hạng mục | Kết quả |
| --- | --- |
| Kiểm thử Desktop tự động | **14 đạt**. SQLite/migration/foreign key, CRUD và chống trùng, UUID và đường dẫn, chuẩn hóa báo cáo gốc, bộ lọc tiến bộ, xuất báo cáo, chín trang Qt, đổi theme, preview, duyệt pha, xem lại overlay/timeline, worker xuất và suy luận Ready thật qua QProcess |
| Ready từ video | **Đạt**. trainee_ready_04.mp4 qua MediaPipe, lưu và truy xuất SQLite, nhận 37.42/100 từ engine, có một đoạn ổn định và xuất đủ PDF, CSV, JSON, PNG, MP4. Smoke test cửa sổ dùng thêm coach_ready_04.mp4 |
| Serve từ video | **Đạt**. trainee_serve_01.mp4 qua MediaPipe, có một lần được chấm 65/100, có ảnh lỗi và overlay. Đã kiểm tra đầu vào có sidecar và giữ riêng các phiên khi chấm lại cùng video |
| Serve nhiều lần đề xuất | **Đạt luồng xử lý dữ liệu**. Nối hai bản của video thật thành hai_lan.mp4, chạy tự phân đoạn, giữ 4 đoạn engine đề xuất, lưu và xuất. Số lần máy đề xuất trên clip ghép cần HLV rà soát |
| Sprint từ pose lưu sẵn | **Đạt phần phân pha và chấm**. LightGBM/HSMM v5 chạy trên pose V001. Thử chấm khi chưa xác nhận bị chặn. Mốc được duyệt theo PHASE_TIMESTAMPS.csv, Chạy lao đánh dấu vắng mặt. Scorer V3.2 cho 76.867112, khớp với điểm V001 đã lưu trong sai số kiểm thử 0.01 điểm. Đã lưu SQLite và xuất PDF |
| Sprint từ video | **Đạt luồng đầu-cuối kỹ thuật** trên IMG_7029.MOV. RTMPose-M Body7 trả SimCC COCO17, phát hiện pose ở 508/513 frame và xuất đề xuất LightGBM/HSMM v5. Phiên QA dùng các mốc và chân trước đề xuất để thử chấm và dựng overlay. Phiên nằm trong kho QA, còn kết quả sử dụng chính thức phụ thuộc bước duyệt của người dùng |
| Dựng lại chuẩn | **Đạt Ready**. Dùng coach_ready_04.mp4, tạo phiên bản riêng, xác nhận liên kết SHA-256 video với nguồn chuẩn mới |
| PDF | Đã render bằng PyMuPDF và kiểm tra cách xuống trang, chữ tiếng Việt, bảng, ảnh và số trang của các báo cáo Ready, Serve và Sprint |
| Bản PyInstaller onedir | **Đạt**. Khởi tạo cửa sổ Qt và SQLite, chuyển việc kiểm tra engine sang worker, chạy Ready thật qua EXE, lưu điểm 98.831857 và overlay, sau đó xuất PDF Unicode với worker đóng gói |
| Cơ sở dữ liệu cũ cầu lông | 16 đạt, 1 lỗi có sẵn ở test_history_filter_and_order |
| Cú pháp batch.py gốc | Python 3.11 xác nhận lỗi f-string tại dòng 328. Luồng Desktop gọi runner trực tiếp |
| Webcam | Có triển khai QThread cho quay và preview. Chưa kiểm thử với thiết bị vật lý khả dụng |

## Chạy lại

Từ thư mục dự án và môi trường đã cài requirements.txt, thêm pytest để chạy kiểm thử. Đặt AI_COACH_REAL_E2E=1 để smoke test thực sự phân tích video Ready.

~~~powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:QT_QPA_FONTDIR = "$env:WINDIR\Fonts"
$env:AI_COACH_REAL_E2E = "1"
python -B -m pytest -q -p no:cacheprovider AI_COACH_Desktop/tests
python -B -m AI_COACH_Desktop.tests.run_e2e ready
python -B -m AI_COACH_Desktop.tests.run_e2e serve
python -B -m AI_COACH_Desktop.tests.run_e2e serve --multi
python -B -m AI_COACH_Desktop.tests.run_sprint_cache
~~~

Bài Sprint dùng scikit-learn 1.7.2, LightGBM và joblib. Chạy ba bài từ video cần OpenCV và file mẫu tương ứng. Các script ghi tệp trong .qa và truy xuất dữ liệu của engine nguồn ở chế độ đọc.

## Kiểm thử V1.1

| Hạng mục | Kết quả |
| --- | --- |
| Bộ kiểm thử Desktop | 21 kiểm thử đạt với `AI_COACH_REAL_E2E=1`. Gồm ca Ready thực từ cửa sổ qua QProcess, SQLite và xuất báo cáo |
| Khởi động bằng `run_app.bat` | Kiểm tra tài nguyên bằng worker từ launcher báo 3/3 bài sẵn sàng trên CPU |
| Trình xem video | Kiểm tra Fit, 100%, reset, Ctrl + cuộn quanh con trỏ, kéo hai trục, phím phát và chuyển frame, toàn màn hình và Esc. Timeline tiếp tục đồng bộ khi zoom. Khi chuyển gốc/overlay, vị trí phát, tỷ lệ zoom, vùng nhìn và tốc độ được giữ trong ca kiểm thử |
| Giao diện Windows | Kiểm tra bố cục Kết quả bằng Qt Windows tại 1110 × 750. Thanh phát và timeline cùng nằm trong cửa sổ ở cả bố cục thường và mở rộng |
| Trình xem ảnh | Mở ảnh lỗi, chuyển ảnh, kéo, zoom và lưu bản sao. Đối chiếu tệp lưu với tệp ảnh nguồn từng byte |
| Serve thực | `trainee_serve_01.mp4` đạt 65/100, có overlay, lưu vào SQLite QA và xuất báo cáo |
| Sprint thực | `IMG_7029.MOV` chạy qua RTMPose-M Body7, YOLO/ByteTrack và LightGBM/HSMM V5. Ca QA xác nhận các mốc đề xuất 312, 339, 398, 431, 485 và chân trước dùng trong lần thử. Điểm 73,8797582050046 trùng ca QA trước. SHA-256 video đầu vào khớp bản dùng đối chiếu |
| Dữ liệu kiểm định | Sprint MAE điểm tổng 1,74 điểm trên 10 video đủ cặp điểm trong tổng số 11 video. OOF V5 và đánh giá lại giữ riêng 40,87% và 45,22% trong ±3 frame. Ready/Serve đọc LOO từ CSV. Kiểm thử trạng thái thiếu dữ liệu, phiên bản khác, bộ lọc, mở nguồn, biểu đồ và xuất HTML |
| Đóng gói V1.1 | Đối chiếu 19 mô-đun trong EXE với mã nguồn cuối. Bản onedir cấu hình Cầu lông đọc 9 nhóm bằng chứng từ workspace và xuất HTML có 5 biểu đồ, đường dẫn nguồn và cảnh báo phiên bản |
| SQLite sử dụng thực tế | Kiểm tra đọc cho kết quả `integrity_check = ok` và `user_version = 1`. Các phiên thử V1.1 nằm trong thư mục QA |

Checkpoint Body7 trong ca Sprint thực là bản thử nghiệm tương thích. Cảnh báo phiên bản dựa trên SHA-256 của checkpoint và cấu hình. Phần điều khiển cửa sổ camera được dùng chung với trình xem video. Môi trường QA chưa có bài thử ghi hình với webcam vật lý.

