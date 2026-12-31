# Hướng dẫn sử dụng

Mở `AI_COACH_Desktop/run_app.bat`, rồi chọn **Điền kinh** hoặc **Cầu lông**. Dùng **Trang chủ** trên thanh trên để đổi môn. Dùng **VI / EN** hoặc nút sáng/tối để đổi giao diện.

## Chạy bộ

Giao diện Chạy bộ mặc định dùng nền sáng và cỡ chữ 9 pt. Dùng **A− / A+** để chỉnh cỡ chữ, hoặc bấm nút chế độ sáng/tối. Các lựa chọn này được lưu riêng cho Chạy bộ.

1. Đọc **Hướng dẫn** đến cuối, tích xác nhận và bấm tiếp tục. Bấm đúp hình minh họa để xem lớn. Nếu đã có clip HLV02 thật, dùng **Chọn đường dẫn HLV02** để mở.
2. Vào **Video & Cấu hình**, chọn video, kiểm tra metadata, điền mã và tên học viên, ngày giờ và ghi chú. Có thể đổi YAML. Ứng dụng hiển thị nội dung, kết quả kiểm tra và cảnh báo FPS trước khi tiếp tục.
3. Vào **Trích xuất pha** và bấm **Trích xuất pha**. Tua cùng timeline, kéo hoặc dịch mốc theo bước, đặt mốc tại frame đang xem, hoàn tác hoặc khôi phục. Nếu phân pha tự động gặp lỗi, có thể đánh dấu thủ công sau khi có pose. Chọn chân trước, tích xác nhận đã kiểm tra video rồi bấm **Xác nhận – Chạy chấm điểm**.
4. Trong **Kết quả**, xem bốn thẻ điểm và mở các nhóm chỉ số ở bảng bên phải để đọc thông số, mốc tham chiếu và lời khuyên. Bật **Tự động dừng tại lỗi** để xem lại các lỗi trên video. Dùng **⋯** trong trình phát để đổi video gốc/overlay, phóng to hoặc mở toàn màn hình. **Sửa pha** mở lại mốc cho một lần chấm mới.
5. Dùng **Báo cáo & Lưu** để xem tiến bộ và nhận xét theo pha. Tích **PDF**, **TXT** hoặc cả hai, bật **Kèm ảnh pha** nếu muốn có ảnh trong PDF, rồi bấm **Xuất báo cáo** và chọn thư mục. **Lịch sử** trên thanh trên cho phép tìm theo mã/tên, mở lại phiên hoặc xuất CSV.

## Cầu lông

1. Trong **Chấm điểm Video**, chọn bài tập, chọn hồ sơ học viên (hoặc bấm **Tạo hồ sơ…** ngay tại đây), rồi chọn video từ Input hoặc tải từ máy. Có thể mở **Tra cứu…** để tìm theo mã/tên hoặc tạo hồ sơ rồi quay lại; video đã chọn vẫn được giữ. Chọn tay cầm vợt trái/phải thủ công, nhập ROI `x0,y0,x1,y1` trong khoảng 0–1 nếu cần, kiểm tra ngày giờ và bấm phân tích.
2. Trong **Quay & Chấm trực tiếp**, chọn hồ sơ học viên và tay cầm vợt trước khi mở camera. Khi camera bật, hệ thống tải bộ pose và chuẩn HLV, sau đó hiển thị khung xương, trạng thái và gợi ý trực tiếp. Đưa toàn thân, hai bàn chân vào khung, chọn webcam hoặc URL HTTP/RTSP và thời lượng tối đa. Bấm Space hoặc nút quay; bấm **Dừng và lưu** để chạy phân tích toàn video. Phản hồi trên camera chỉ là ước lượng từng khung, không phải điểm cuối.
3. Trong **Chuẩn HLV & Cấu hình**, chọn hồ sơ HLV, bài tập và tay cầm vợt thủ công trước khi tải video mẫu. Chọn các video HLV thực hiện đúng rồi dựng lại chuẩn. Nút **Xóa khỏi thư viện** gỡ liên kết hoặc ẩn mục Input khỏi danh sách, nhưng giữ tệp gốc; chuẩn đang hoạt động không đổi cho đến khi dựng lại. Có thể tạo hoặc tra cứu hồ sơ HLV ngay trong tab này. **Cấu hình nhanh** và **Tất cả tham số** ghi YAML riêng cùng bản sao lưu trong kho Desktop.
4. Trong **Thống kê & Báo cáo tổng hợp**, bấm **Run & Evaluate**. Xem báo cáo từng video, Leave-One-Video-Out, độ phủ, biểu đồ chuẩn và HTML tổng hợp. Xuất bảng tương ứng dưới dạng CSV hoặc lưu HTML. Liên kết từ HTML xuất ra tới video và báo cáo từng phiên dùng đường dẫn cục bộ của máy.
5. Trong **Tra cứu học viên / HLV**, tìm hồ sơ bằng mã hoặc họ tên. Mở học viên để xem phiên chấm, video và tiến bộ; mở HLV để xem video mẫu. Nút **Bỏ liên kết / xóa phiên** xóa liên kết hoặc bản ghi lịch sử khỏi SQLite nhưng giữ các tệp video/báo cáo. **Xóa hồ sơ** chỉ dùng được khi hồ sơ không còn dữ liệu liên quan; có thể lưu trữ thay cho xóa để giữ lịch sử.
6. Tab **Hướng dẫn** có các bước riêng cho học viên và HLV. Bảng lỗi, dashboard, góc theo thời gian và báo cáo đầy đủ xem trong trang kết quả; hồ sơ Cầu lông gốc vẫn chỉ đọc dữ liệu cũ.

## Phóng to video và ảnh

Trên trình phát, dùng nút −/+ hoặc bấm tỷ lệ hiện tại để chọn 50%, 75%, 100%, 125%, 150%, 200%, 300% hoặc 400%. Dùng **Vừa khung** để xem toàn cảnh. **100%** dùng kích thước gốc của hình trên vùng xem. **Đặt lại** đưa hình về giữa và vừa khung. Giữ Ctrl và cuộn chuột để zoom quanh điểm đang quan sát. Kéo bằng nút trái khi hình lớn hơn vùng xem.

Kéo thanh chia để đổi kích thước video, vùng lỗi, timeline duyệt pha và bảng kết quả. Bấm **Mở rộng** để ưu tiên video, rồi chọn **Bố cục thường** để hiện lại các vùng bên cạnh. Chế độ **Toàn màn hình** giữ trình phát, tốc độ và vị trí đang xem. Bấm Esc để thoát.

| Phím khi tập trung vào vùng xem | Thao tác |
| --- | --- |
| Space | Phát hoặc tạm dừng |
| Ctrl + + / Ctrl + − | Tăng / giảm zoom |
| Ctrl + 0 | Đặt lại góc xem |
| F / Esc | Vào / thoát toàn màn hình |
| ← / → | Lùi / tiến một frame khi tạm dừng |

Trong kết quả, bấm đúp snapshot hoặc chọn **Mở ảnh**. **Đến frame** đưa video về mốc của lỗi. **Ảnh sau** duyệt qua các lỗi có ảnh thật. Trình xem ảnh độc lập có nút ảnh trước/sau, kích thước ảnh gốc và lưu ảnh. Có thể bấm đúp biểu đồ hoặc hình hướng dẫn để xem lớn.

## Khi gặp lỗi

Di chuột lên trạng thái engine ở thanh dưới để xem tài nguyên còn thiếu. Đường dẫn engine, trọng số và kho dữ liệu được đọc từ `desktop.local.yaml`. Tiến trình lỗi trả đường dẫn log trong `storage/jobs`. Báo cáo HTML gốc dùng văn bản và thiết kế nguồn khi hiển thị trong Qt.

