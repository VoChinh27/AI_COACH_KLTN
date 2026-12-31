from PyQt5.QtWidgets import QVBoxLayout, QWidget

from ..widgets.common import card, label, scroll, translate
from ..widgets.workspace import workspace_panel


class BadmintonGuide(QWidget):
    """Hướng dẫn thao tác Cầu lông cho học viên và huấn luyện viên."""

    def __init__(self, window):
        super().__init__()
        body, layout = workspace_panel("Hướng dẫn học viên và huấn luyện viên")
        self.sections = []
        for title, groups in (
            ("Học viên", [
                ("Tạo và tìm hồ sơ", "Trong tab Chấm điểm Video hoặc Quay & Chấm trực tiếp, bấm Tạo hồ sơ để nhập mã và họ tên. Trước khi tập có thể bấm Tra cứu để tìm theo mã hoặc họ tên của HLV để tham khảo góc quay tư thế cho phù hợp ; hồ sơ được giữ nguyên khi quay lại màn hình chấm."),
                ("Chấm video", "Chọn bài tập, chọn hồ sơ học viên, chọn video trong Input hoặc tải video từ máy. Chọn tay cầm vợt trái/phải thủ công nếu là bài tập phát cầu, kiểm tra ngày giờ quay rồi bấm Bắt đầu Phân tích & Chấm điểm. Video đầu vào được sao chép vào thư mục phiên; bản gốc không bị sửa."),
                ("Tập cùng camera", "Chọn hồ sơ và tay cầm vợt (bài tập phát cầu) trước khi mở camera. Giữ toàn thân và hai bàn chân trong khung, đặt máy cố định theo góc quay của HLV mà tham khảo, đủ sáng và tránh người khác che khuất. Hình xem trước có khung xương, trạng thái và gợi ý theo chuẩn HLV. Đây là phản hồi từng khung hình; điểm chính thức và lỗi theo pha chỉ có sau khi dừng quay và phân tích toàn video."),
                ("Xem tiến bộ", "Mở Tra cứu học viên / HLV, tìm hồ sơ bằng mã hoặc họ tên, chọn học viên rồi xem phiên đã chấm, video gốc, video overlay và biểu đồ tiến bộ. Bỏ liên kết video hoặc xóa phiên chỉ tác động quan hệ/lịch sử trong cơ sở dữ liệu; tệp video và báo cáo đã lưu không bị xóa."),
            ]),
            ("Huấn luyện viên", [
                ("Tạo hồ sơ HLV", "Mở tab Chuẩn HLV & Cấu hình hoặc Tra cứu học viên / HLV, bấm Tạo hồ sơ và nhập mã HLV cùng họ tên nếu muốn bản thân HLV làm chuẩn . Có thể tìm hồ sơ theo mã hoặc tên."),
                ("Gắn video mẫu", "Trong tab Chuẩn HLV & Cấu hình, chọn hồ sơ HLV, bài tập và tay cầm vợt trái/phải thủ công ( bài phát cầu), sau đó tải video mẫu. Video được lưu thành bản sao riêng trong dữ liệu và liên kết với hồ sơ HLV của bản thân."),
                ("Dựng chuẩn tham chiếu", "Chọn video HLV thực hiện đúng rồi bấm Dựng lại bộ chuẩn. Chuẩn được dùng để so sánh học viên ở bài tương ứng. Chất lượng chuẩn phụ thuộc số lượng video, góc quay, độ rõ của khớp và tính nhất quán khi thực hiện; hệ thống không thay thế đánh giá trực tiếp của HLV."),
                ("Quản lý dữ liệu", "Trong Tra cứu HLV, mở hồ sơ để xem các video mẫu. Trong tra cứu học viên, mở hồ sơ học viên để xem học viên đó tập như thế nào và quản lý toàn bộ học viên đang sử dụng .Bỏ liên kết chỉ gỡ video khỏi hồ sơ; xóa hồ sơ chỉ được phép khi hồ sơ không còn video tham chiếu. Các tệp video lưu trong kho không tự bị xóa."),
            ]),
        ):
            page, page_layout = workspace_panel()
            for heading, text in groups:
                section, section_layout = card(heading)
                section_layout.addWidget(label(text, "muted", True))
                page_layout.addWidget(section)
            page_layout.addStretch()
            self.sections.append((title, scroll(page)))

        from PyQt5.QtWidgets import QTabWidget
        tabs = QTabWidget()
        for title, page in self.sections:
            tabs.addTab(page, translate(title))
        layout.addWidget(tabs, 1)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(body)
