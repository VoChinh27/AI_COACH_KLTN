# Kiểm định AI V1.1

## Nguồn trong workspace

| Khu vực | Tệp và cách đọc |
| --- | --- |
| Điểm Điền kinh V3.2 | Tìm báo cáo V3.2 mới nhất có diem.csv trong assessment/ket_qua_chinh, assessment hoặc reports. Lần chạy đang đọc là app_demo_11HV_20261205_124739_013619 |
| Phản hồi kỹ thuật | phan_hoi.csv cùng báo cáo V3.2. Nhãn tham chiếu gồm hai phiếu HLV A/B và điều kiện có số đo |
| Phân pha | Metadata V5 từ registry, phase_v5/oof_v5_review.json và reports/phase_eval_model.json. Mỗi nguồn có hàng, dung sai và phạm vi riêng |
| Cầu lông | Output/_tong_hop/evaluation.csv, các report.json theo video, Reference/ready.json, Reference/serve.json, docs/RESULTS.md và docs/METHOD.md. Nguồn bảng LOO và bảng điểm từ từng phiên được trình bày riêng |
| Chất lượng và hiệu suất | normalized_json ở SQLite Desktop, config_snapshot.yaml của phiên và nhật ký lỗi storage/verification_attempts từ V1.1. Dashboard đọc kết quả đã lưu |
| Kiểm tra phiên bản | registry của Sprint, config sport YAML, SHA-256 checkpoint hiện hành, __version__ của Badminton3D và hash chuẩn đang chọn |

## Cách tính và mẫu số

**Đối chiếu điểm Sprint.** Mỗi pha dùng các dòng có đủ ba điểm AI, HLV A và HLV B. Điểm tham chiếu là trung bình A và B. Sai lệch bằng AI trừ điểm tham chiếu. Từ cùng tập cặp này, tính MAE, RMSE, bias, tỷ lệ có trị tuyệt đối sai lệch ≤10 điểm, Pearson và Spearman với thứ hạng trung bình cho giá trị đồng hạng. Tương quan thiếu khả năng xác định ở mẫu không biến thiên được hiển thị là chưa đánh giá.

ICC(A,1) là hệ số tương hợp tuyệt đối hai chiều cho phương pháp đo AI và trung bình HLV trên clip có cặp điểm. Bland–Altman dùng trung bình hai phương pháp làm trục X và sai lệch làm trục Y. Đường giới hạn là bias ±1,96 độ lệch chuẩn mẫu của sai lệch. Các đại lượng này mô tả tập đã đánh giá và cách đo của nó. [Shrout và Fleiss](https://pubmed.ncbi.nlm.nih.gov/18839484/) · [Bland và Altman](https://www-users.york.ac.uk/~mb55/meas/sizemeth.htm)

**Phản hồi kỹ thuật.** Tiêu chí đủ điều kiện khi hai HLV thống nhất nhãn Đạt/Cao/Thấp và AI có số đo. Dự đoán khớp đúng hướng kỹ thuật là TP. Sai hướng tính FP và FN nếu HLV xác nhận có lỗi. Precision dùng TP + FP, Recall dùng TP + FN. F1 dùng 2TP/(2TP + FP + FN). Cảnh báo đo lường được đếm riêng.

**Phân pha.** Metadata OOF dùng mẫu số mốc có nhãn, gồm mốc bị bỏ sót. MAE dùng các mốc ghép được. Đánh giá lại chuyển sai lệch từ frame sang ms theo FPS từng clip. Khoảng tin cậy lấy từ tệp gốc. Kết quả theo ±3 frame và ±0,2 giây có cách tổng hợp khác nhau, mỗi giá trị giữ phương pháp riêng.

**Cầu lông.** LOO cho video HLV được dựng lại chuẩn từ video còn lại. Điểm học viên ngoài tập chuẩn được lấy từ lần chấm theo chuẩn đầy đủ. Tập này thiếu điểm chấm và nhãn lỗi/thời gian độc lập cho độ chính xác tổng quát. Các mục tương ứng hiện chưa đánh giá. Phân bố điểm và số đoạn là đầu ra kỹ thuật ghi trong nguồn.

**Phiên Desktop.** Tỷ lệ hợp lệ theo khớp và đặc trưng được lấy từ giá trị lưu. Tỷ lệ nội suy là số lượt khớp–frame nội suy chia cho số frame nhân số khớp có trong báo cáo. Pose Reliability Proxy nằm trên thang 0–1 và giữ nguyên cách gọi của engine. Phiên có chỉ báo chất lượng là phiên đã chấm và có độ phủ frame, khớp, đặc trưng hoặc proxy. Hiệu suất dùng thời gian lưu trong báo cáo, trung bình, trung vị và tỷ số xử lý/video khi có đủ thời lượng. Lỗi worker được đếm theo lượt từ khi dùng V1.1.

## Đọc cảnh báo phiên bản

Báo cáo điểm V3.2 công bố SHA-256 của YAML. Dashboard so trực tiếp với tệp cấu hình đang dùng. Checkpoint Body7 công khai được nhận diện bằng SHA-256 và gắn bối cảnh thử nghiệm tương thích. Nguồn lịch sử thiếu dấu vết checkpoint được đánh dấu chưa đủ căn cứ để xác nhận trùng nhau. Mỗi báo cáo HTML xuất ra giữ tên nguồn, số mẫu, bộ lọc, phương pháp, giới hạn và biểu đồ.

