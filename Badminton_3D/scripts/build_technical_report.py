"""Build the Vietnamese technical and validation report (DOCX) using Python stdlib only."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "Bao_cao_ky_thuat_va_kiem_dinh_Badminton3D.docx"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
ET.register_namespace("w", W)
ET.register_namespace("r", R)

def tag(name: str) -> str:
    return f"{{{W}}}{name}"

doc = ET.Element(tag("document"))
body = ET.SubElement(doc, tag("body"))
rels: list[tuple[str, str, str]] = []

def run(p: ET.Element, text: str, *, bold=False, italic=False, color=None, size=None):
    r = ET.SubElement(p, tag("r"))
    if bold or italic or color or size:
        rp = ET.SubElement(r, tag("rPr"))
        if bold: ET.SubElement(rp, tag("b"))
        if italic: ET.SubElement(rp, tag("i"))
        if color: ET.SubElement(rp, tag("color"), {tag("val"): color})
        if size: ET.SubElement(rp, tag("sz"), {tag("val"): str(size)})
    t = ET.SubElement(r, tag("t"))
    if text[:1].isspace() or text[-1:].isspace():
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    return r

def para(text="", style=None, *, bold=False, italic=False, color=None, size=None, align=None, keep=False):
    p = ET.SubElement(body, tag("p"))
    pp = ET.SubElement(p, tag("pPr"))
    if style: ET.SubElement(pp, tag("pStyle"), {tag("val"): style})
    if align: ET.SubElement(pp, tag("jc"), {tag("val"): align})
    if keep: ET.SubElement(pp, tag("keepNext"))
    run(p, text, bold=bold, italic=italic, color=color, size=size)
    return p

def heading(text, level=1):
    para(text, f"Heading{level}", keep=True)

def bullet(text, level=0):
    p = ET.SubElement(body, tag("p"))
    pp = ET.SubElement(p, tag("pPr"))
    ET.SubElement(pp, tag("ind"), {tag("left"): str(360 + level * 300), tag("hanging"): "180"})
    run(p, "•  " + text)

def number(text, n):
    p = ET.SubElement(body, tag("p"))
    pp = ET.SubElement(p, tag("pPr"))
    ET.SubElement(pp, tag("ind"), {tag("left"): "420", tag("hanging"): "360"})
    run(p, f"{n}.  " + text)

def pagebreak():
    p = ET.SubElement(body, tag("p"))
    r = ET.SubElement(p, tag("r"))
    ET.SubElement(r, tag("br"), {tag("type"): "page"})

def table(headers, rows, widths=None):
    tbl = ET.SubElement(body, tag("tbl"))
    pr = ET.SubElement(tbl, tag("tblPr"))
    ET.SubElement(pr, tag("tblStyle"), {tag("val"): "TableGrid"})
    borders = ET.SubElement(pr, tag("tblBorders"))
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        ET.SubElement(borders, tag(edge), {tag("val"): "single", tag("sz"): "4", tag("space"): "0", tag("color"): "C9D8D0"})
    if widths:
        grid = ET.SubElement(tbl, tag("tblGrid"))
        for width in widths: ET.SubElement(grid, tag("gridCol"), {tag("w"): str(width)})
    for ri, vals in enumerate([headers, *rows]):
        tr = ET.SubElement(tbl, tag("tr"))
        trpr = ET.SubElement(tr, tag("trPr"))
        if ri == 0: ET.SubElement(trpr, tag("tblHeader"))
        for ci, value in enumerate(vals):
            tc = ET.SubElement(tr, tag("tc"))
            tcp = ET.SubElement(tc, tag("tcPr"))
            if ri == 0: ET.SubElement(tcp, tag("shd"), {tag("fill"): "0B3D2E", tag("val"): "clear"})
            if widths and len(widths) == len(vals): ET.SubElement(tcp, tag("tcW"), {tag("w"): str(widths[ci]), tag("type"): "dxa"})
            p = ET.SubElement(tc, tag("p"))
            pp = ET.SubElement(p, tag("pPr"))
            ET.SubElement(pp, tag("spacing"), {tag("before"): "40", tag("after"): "40", tag("line"): "220"})
            run(p, str(value), bold=ri == 0, color="FFFFFF" if ri == 0 else None, size=18)
    para("")
    return tbl

def hyperlink(p: ET.Element, text: str, url: str):
    rid = f"rId{len(rels)+3}"
    rels.append((rid, url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"))
    h = ET.SubElement(p, tag("hyperlink"), {f"{{{R}}}id": rid})
    r = ET.SubElement(h, tag("r"))
    rp = ET.SubElement(r, tag("rPr"))
    ET.SubElement(rp, tag("color"), {tag("val"): "0563C1"})
    ET.SubElement(rp, tag("u"), {tag("val"): "single"})
    ET.SubElement(r, tag("t")).text = text

def citation(num, title, url, detail):
    p = ET.SubElement(body, tag("p"))
    run(p, f"[{num}] {title}. ")
    hyperlink(p, url, url)
    run(p, " " + detail)

# Cover
para("BADMINTON 3D", "Title", align="center", color="0B3D2E", size=36, keep=True)
para("BÁO CÁO KỸ THUẬT VÀ KẾ HOẠCH KIỂM ĐỊNH", "Subtitle", align="center", color="0E7A56", size=25, keep=True)
para("Phân tích từ video 3D pose đến phản hồi kỹ thuật cầu lông", align="center", size=22)
para("Phiên bản dự án được rà soát: 1.4.0  |  Ngày: 05/12/2026", align="center", color="666666")
para("")
table(["Phạm vi sử dụng", "Kết luận trung thực"], [[
    "Phản hồi luyện tập cơ bản cho tư thế ready và các pha phát cầu; video RGB một camera.",
    "Đã có kiểm soát độ phủ và chất lượng pose. Chưa có bộ nhãn HLV độc lập hoặc đối chứng motion-capture cho chính bộ video này; vì vậy chưa thể tuyên bố độ chính xác thực tế của điểm số."
]], [3000, 6200])
para("Nguyên tắc tài liệu: không biến kết quả chấm thử, độ tin cậy do mô hình xuất ra hoặc video HLV dùng dựng chuẩn thành bằng chứng kiểm định độc lập.", italic=True, color="8A3B12")
pagebreak()

heading("Mục lục", 1)
for item in [
    "1. Tóm tắt và kết luận kiểm định", "2. Phạm vi, dữ liệu và cấu trúc dự án", "3. Luồng xử lý từ video đến báo cáo",
    "4. Khung xương: nguồn sai số và các lớp kiểm soát", "5. Định nghĩa góc và phân đoạn chuyển động",
    "6. Chuẩn HLV và phép tính điểm", "7. Dữ liệu hiện tại chứng minh điều gì?", "8. Bằng chứng từ tài liệu công bố",
    "9. Quy trình kiểm định thực tế với HLV", "10. Giới hạn và hướng phát triển", "11. Câu hỏi phản biện và câu trả lời",
    "12. Bảng tham số chính", "Tài liệu tham khảo"]:
    bullet(item)

heading("1. Tóm tắt và kết luận kiểm định", 1)
para("Badminton3D là hệ thống phản hồi kỹ thuật dựa trên một video RGB, MediaPipe Pose Landmarker, một số góc/đặc trưng được cấu hình, và dải tham chiếu dựng từ video huấn luyện viên. Hệ thống xử lý trong phạm vi hai bài: tư thế sẵn sàng (ready) và động tác phát cầu (serve).")
bullet("Sai lệch khung xương là có thể xảy ra. Điểm số visibility/presence, độ phủ, nội suy, độ rung và kiểm tra chiều dài đoạn xương giúp phát hiện một phần rủi ro, nhưng không chứng minh mọi khớp đều nằm đúng vị trí giải phẫu.")
bullet("Video HLV chỉ tạo ra chuẩn nội bộ của dự án. Vì các video này được dùng để ước lượng tâm và dung sai, chúng không thể đồng thời được tính như một tập kiểm định độc lập.")
bullet("Tài liệu bên ngoài cho thấy hiệu năng pose estimation phụ thuộc tác vụ, khớp, góc máy, che khuất và ngưỡng confidence. Số liệu từ squat/gait hoặc hệ nhiều camera không được chuyển thành độ chính xác của Badminton3D.")
bullet("Cải tiến mã trong dự án: yêu cầu đồng thời visibility và presence ở cấp khớp; proxy reliability rõ ràng; chẩn đoán phân tán chiều dài đoạn xương; cache pose cũ được nhận diện và trích lại để có presence. Không có ngưỡng nào được gọi là xác suất đúng nếu chưa hiệu chuẩn.")
para("Kết luận khoa học hiện tại: có thể nói hệ thống đã xây dựng một pipeline chấm điểm có thể giải thích và có cảnh báo chất lượng; chưa thể nói hệ thống đã được chứng minh chấm đúng như HLV ngoài thực tế. Muốn đưa ra tuyên bố sau, cần thu thập nhãn HLV độc lập theo giao thức ở mục 9.", bold=True, color="8A3B12")

heading("2. Phạm vi, dữ liệu và cấu trúc dự án", 1)
para("Bản chụp thư mục Input tại ngày rà soát có 10 video MP4: 4 video coach và 6 video trainee. `Reference/ready.json` được dựng từ `coach_ready_01`, `coach_ready_04`; `Reference/serve.json` từ `coach_serve_02`, `coach_serve_07`. Dữ liệu này phù hợp phát triển thử nghiệm, nhưng nhỏ và không đại diện cho người chơi, bối cảnh, tốc độ hay góc camera rộng.")
table(["Thành phần", "Vai trò"], [
    ["Input/", "Video nguồn và JSON annotation tùy chọn (tay vợt, ROI, cửa sổ phát)."],
    ["models/", "Model `pose_landmarker_full.task`; mã dự án gọi MediaPipe Tasks."],
    ["config/badminton3d.yaml", "Ngưỡng detector, lọc chất lượng, phân đoạn, đặc trưng, trọng số và dải dung sai."],
    ["Reference/*.json", "Tâm, dung sai, số video và danh sách clip dùng để tạo chuẩn HLV."],
    ["Output/<session_uid>/", "pose.csv, angles.csv, report.json/html, overlay, biểu đồ và snapshots của từng phiên."],
    ["app_data/badminton3d.db", "Lịch sử học viên, pha, findings; tách biệt khỏi file kết quả phân tích."]
])
para("Không có bộ ground-truth riêng hay nhãn HLV đối chứng được khai báo trong các file đầu vào hiện tại. Điểm số nằm trong Output là kết quả thuật toán; không phải nhãn thật.")

heading("3. Luồng xử lý từ video đến báo cáo", 1)
table(["Bước", "Xử lý trong mã nguồn", "Đầu ra / kiểm soát"], [
    ["1. Đọc video", "OpenCV đọc frame, FPS, chiều rộng/cao; video được nhận diện bài qua tên ready/serve.", "Thông tin clip, số frame, thời lượng; nếu tên không nhận ra thì dừng chấm."],
    ["2. Dò pose", "MediaPipe chạy IMAGE mode trên từng frame; tìm tối đa `num_poses`; tracker chọn ban đầu theo ROI/khung lớn nhất/tâm rồi liên kết bằng IoU và khoảng cách tâm.", "2D px, 3D world, visibility, presence, detection, n_people và số lần đổi người."],
    ["3. Làm sạch", "Áp mặt nạ chất lượng, nội suy khuyết ngắn, Savitzky–Golay theo các đoạn liên tục.", "Khớp thiếu bị NaN; không nội suy đầu/cuối hoặc khoảng dài."],
    ["4. Phân đoạn", "Ready: vận tốc thân và thời gian ổn định. Serve: hoạt động tay, đỉnh vung, vùng chuẩn bị và các pha.", "Đơn vị chấm và frame/pha được ghi trong report."],
    ["5. Đặc trưng", "Tính góc/độ cao/tầm với/tỷ lệ chân, gom theo đơn vị bằng weighted median.", "Mỗi đặc trưng có coverage, reliability proxy và tỷ lệ thay thế."],
    ["6. So chuẩn", "Đối chiếu từng đặc trưng với Reference; bỏ qua đặc trưng dưới ngưỡng reliability.", "Điểm, hướng lệch, severity, advice và lỗi riêng."],
    ["7. Xuất", "Vẽ overlay, ảnh lỗi, biểu đồ, CSV và báo cáo.", "Một `session_uid` cho mỗi lần chạy; thời gian xử lý ghi trong report.json."]
])

heading("4. Khung xương: nguồn sai số và các lớp kiểm soát", 1)
heading("4.1. Sai số có thể đến từ đâu?", 2)
for text in [
    "Che khuất, motion blur, người nhỏ trong khung, quần áo/nền khó tách, hoặc khớp nằm ngoài ảnh làm mô hình dự đoán vị trí thay vì quan sát trực tiếp.",
    "Video đơn camera không chứa đầy đủ chiều sâu. Nhiều cấu hình 3D khác nhau có thể chiếu về ảnh 2D tương tự; che khuất và chuyển động ngoài mặt phẳng làm bài toán khó hơn [2].",
    "Tracker có thể mất người hoặc đổi sang người khác. Bounding box bám đúng không bảo đảm mọi landmark bên trong chính xác.",
    "Ngay cả pose ổn định về thời gian vẫn có thể bị lệch có hệ thống. Làm mượt giảm rung ngẫu nhiên, nhưng không sửa bias hoặc điểm khớp bị đặt sai ổn định.",
    "Góc máy, FPS thấp/frame trùng, khoảng cách camera, tốc độ vung và chọn sai tay vợt tác động đến phép đo hoặc thời điểm phân đoạn."
]: bullet(text)
heading("4.2. Kiểm soát đã có và cải tiến trong phiên bản này", 2)
table(["Cơ chế", "Tham số / tính toán", "Ý nghĩa và giới hạn"], [
    ["Độ hiện rõ landmark", "visibility ≥ 0,50; presence ≥ 0,50; tọa độ 3D hữu hạn.", "Không dùng landmark nếu detector cho thấy khớp không đủ hiện rõ/hiện diện. Ngưỡng là cấu hình kỹ thuật, chưa hiệu chuẩn theo góc sai số."],
    ["Reliability proxy", "min(visibility, presence); nội suy ×0,70; thay bên ×0,70.", "Là trọng số chất lượng tương đối do mô hình/luồng xử lý tạo ra; không phải 70% xác suất đúng."],
    ["Gating điểm", "Đặc trưng có reliability trung bình <0,40 bị `NOT_ASSESSED`, không trừ điểm.", "Tránh phạt khi thiếu cơ sở quan sát; giá trị 0,40 chưa được tối ưu bằng nghiên cứu thực địa."],
    ["Nội suy", "Chỉ gap ≤0,25 giây và có điểm hợp lệ ở hai đầu.", "Nội suy tuyến tính không tái tạo chuyển động thật trong khoảng mất."],
    ["Làm mượt", "Savitzky–Golay, cửa sổ xấp xỉ 0,23 giây, bậc 2, tách tại gap.", "Giảm jitter; có thể làm phẳng đỉnh nhanh và không khắc phục sai lệch giải phẫu."],
    ["Theo dõi người", "IoU + khoảng cách tâm; cảnh báo khi tracker phải chọn lại.", "Người dùng vẫn cần xem overlay khi có nhiều người/đổi tracker."],
    ["QC video", "FPS, frame trùng, rung nền, chiều cao người, jitter 2D trước/sau lọc.", "Là điều kiện chất lượng đầu vào, không phải phép đo độ chính xác góc."],
    ["Ổn định đoạn xương", "1,4826 × MAD / median chiều dài từng đoạn ×100%, trên frame trực tiếp hợp lệ.", "Chẩn đoán mức độ dao động độ dài đoạn thân thể; không tự sửa pose và không quy đổi thành sai số góc."]
])
para("Report có `joint_reliability_proxy_mean` và `segment_length_robust_cv_pct`. Các tên trường nêu rõ đây là proxy/chẩn đoán. Nếu một khớp bị định vị sai nhưng vẫn nhận visibility/presence cao và độ dài đoạn vẫn hợp lý, cơ chế hiện tại có thể không phát hiện.", italic=True)
heading("4.3. Cache pose", 2)
para("Pose CSV từ phiên cũ không có cột `*_presence` không còn được dùng làm cache tương thích cho luồng mới. Khi chạy lại video, hệ thống trích pose lại một lần để bổ sung trường này; file cache cũ trong phiên cũ được giữ nguyên. Có thể dùng `--force-pose` để buộc trích lại bất cứ lúc nào.")

heading("5. Định nghĩa góc và phân đoạn chuyển động", 1)
heading("5.1. Không gian và đặc trưng", 2)
para("MediaPipe xuất landmark 2D chuẩn hóa và `worldLandmarks` 3D (API mô tả đơn vị mét, origin ở giữa hông) [1]. Badminton3D dùng tọa độ world tương đối: x sang phải, y xuống, z hướng camera. Góc ba điểm tính từ hai vector tại khớp đỉnh bằng arccos của tích vô hướng đã chuẩn hóa.")
table(["Bài", "Đặc trưng chính", "Cách hiểu"], [
    ["Ready", "Góc gối, góc hông, khuỷu, góc nâng tay, trunk lean, stance ratio.", "Chấm các đoạn người chơi đã về tư thế ổn định; đoạn quá ngắn/đang di chuyển không chấm."],
    ["Serve", "Góc khuỷu, vai, độ cao cổ tay, tầm với, gối, hông, trunk lean.", "Chấm theo pha chuẩn bị, rút vợt, chạm cầu, kết thúc; tay đo có thể được khai báo hoặc chọn theo khả năng thấy rõ/hoạt động."],
    ["Lỗi riêng", "Vung xả đà; nhấc gót.", "Có ngưỡng/rule riêng, không phải tất cả đều đã xác thực. Tài liệu dự án ghi nhấc gót chưa tách ổn định khỏi video HLV."]
])
heading("5.2. Phân đoạn", 2)
para("Ready dùng vận tốc thân: vượt `v_move_mps` thì coi là đang di chuyển; phải xuống dưới `v_settle_mps` liên tục `settle_time_s` mới chuyển sang READY; episode ngắn hơn `min_episode_s` bị loại. Serve tìm đỉnh vận động tay theo prominence/height/distance, mở rộng đoạn hoạt động rồi chia các pha theo thời điểm tay rút về, đỉnh vận tốc và thời gian giữ sau đỉnh. Video cắt sát có thể không có pha chuẩn bị thật và được gắn `no_prep`.")

heading("6. Chuẩn HLV và phép tính điểm", 1)
heading("6.1. Reference là baseline nội bộ", 2)
para("Mỗi video HLV được rút ra giá trị đặc trưng theo từng đơn vị; `Reference` tổng hợp median của các video. Với ≥2 clip, dung sai được lấy `max(floor, range_margin × (max−min)/2)`. Với 1 clip, dung sai sàn nhân `single_video_floor_factor`. Cấu hình hiện có ready ×1,5 và serve ×1,25 floor so với các floor gốc trong YAML. Các con số là tham số thiết kế/thử trên bộ nhỏ; chưa phải khoảng tin cậy thống kê của kỹ thuật đúng.")
para("Do Reference của mỗi bài đang dùng chính 2 clip HLV liệt kê ở mục 2, chấm lại một trong các clip đó là in-sample. Report có cờ này và cảnh báo. Điểm cao của HLV trong trường hợp đó không phải accuracy trên dữ liệu độc lập.")
heading("6.2. Điểm đặc trưng, tổng điểm", 2)
para("Với giá trị x, tâm c và dung sai t: nếu |x−c|≤t thì điểm góc 100; nếu vượt, điểm giảm tuyến tính `100 × (1 − (|x−c|−t)/(1,5t))`, chặn trong [0,100]. Mức PRIMARY có trọng số 1, SECONDARY 0,5; trọng số còn nhân reliability proxy. Ready tổng hợp có trọng số theo thời lượng đoạn. Serve dùng trọng số pha 20%/20%/40%/20%, chỉ chấm tổng khi coverage trọng số pha đạt tối thiểu 0,5. Lỗi PRIMARY có điểm 0 có thể áp trần overall 69 theo cấu hình.")
para("Xếp loại Tốt/Khá/Cần cải thiện/Chưa đạt theo các ngưỡng 85/70/50/0 là quy ước sản phẩm, không phải thang điểm do BWF hoặc nghiên cứu độc lập xác nhận. Điểm 80 không có nghĩa kỹ thuật đúng 80%.", bold=True)

heading("7. Dữ liệu hiện tại chứng minh điều gì?", 1)
table(["Quan sát hiện có", "Có thể kết luận", "Không thể kết luận"], [
    ["10 clip Input; 4 clip HLV tạo Reference; 6 clip trainee.", "Pipeline chạy trên các clip được chọn và có ví dụ lỗi cơ bản.", "Khả năng khái quát cho người/kiểu phát/tốc độ/góc quay mới."],
    ["Reference n=2 cho ready và n=2 cho serve.", "Có thể tạo baseline trung vị và dung sai cấu hình.", "Độ đồng thuận với mọi HLV hoặc kỹ thuật sinh cơ học chuẩn."],
    ["Không có nhãn HLV độc lập từng lỗi/góc trong dự án.", "Có thể mô tả output và cảnh báo.", "Precision, recall, sensitivity, specificity, κ, ICC, MAE hoặc RMSE của dự án."],
    ["Có điểm số, snapshots, overlay, quality fields.", "Có thể truy vết vì sao thuật toán gắn lỗi và tại frame nào.", "Bản thân có ảnh overlay không chứng minh vị trí xương đúng."]
])
para("Hiện không có số liệu độ đúng thực tế được báo cáo cho Badminton3D. Không điền số thay thế vào tài liệu này. Các score trong Output là kết quả từ công thức đã cấu hình, không phải nhãn HLV.", bold=True, color="8A3B12")

heading("8. Bằng chứng từ tài liệu công bố", 1)
table(["Nguồn", "Kết quả liên quan", "Giới hạn khi áp dụng vào dự án"], [
    ["MediaPipe Pose Landmarker docs [1]", "33 landmark; API đưa visibility/presence; world landmarks được mô tả bằng mét, origin giữa hông.", "Mô tả đầu ra API; không phải tuyên bố sai số góc cho badminton hoặc clip này."],
    ["Survey pose 3D monocular [2]", "Depth ambiguity, occlusion, background và dữ liệu huấn luyện là thách thức cơ bản.", "Bằng chứng tổng quan, không đo sai số riêng của Badminton3D."],
    ["Single-camera BlazePose knee study [3]", "15 người khỏe mạnh; static target overall MAE 10,01°, RMSE 15,49°, 95% LoA −28,85° đến +31,87°; task/detection làm kết quả khác nhau.", "Knee, tác vụ chức năng và BlazePose Heavy; không phải cầu lông, không phải model/config này. Pooled conditional results không thể chuyển thành độ đúng ở đây."],
    ["MediaPipe 3D vs marker-based [4]", "Báo cáo mean ICC của MediaPipe 3D khoảng 0,66 và biến thiên lớn theo khớp/chuyển động.", "Nghiên cứu dùng một người và các chuyển động cơ bản, tốc độ thấp; không đại diện cho cú vung nhanh hoặc đa dạng người."],
    ["Multi-view MediaPipe vs Vicon [5]", "6 người, squat/lunge, 3 camera: mean overall angle error 6,4°; visibility/cấu hình camera ảnh hưởng dữ liệu và sai số.", "Đây là hệ nhiều camera có triangulation, không tương đương hệ một camera của dự án."],
    ["MultiSenseBadminton [6]", "Dataset cầu lông có 7.763 swing của 25 người, nhiều cảm biến và nhãn/tiêu chí dựa trên phỏng vấn coach.", "Chứng minh giá trị của nhãn theo ngữ cảnh/HLV; không phải ground truth cho dataset hiện tại và không tự xác nhận các score của dự án."]
])
para("Thông điệp từ nghiên cứu: chỉ số tương quan cao không thay thế bias/limits of agreement và sai số tuyệt đối. Ngưỡng chấp nhận phải gắn với mục đích sử dụng và sai khác nhỏ nhất cần phát hiện, không chọn chỉ vì một bài báo dùng ngưỡng đó [3][4].")

heading("9. Quy trình kiểm định thực tế với HLV", 1)
heading("9.1. Hai câu hỏi cần kiểm định riêng", 2)
number("Độ đo khớp/góc: landmark và góc của thuật toán có gần phép đo tham chiếu (motion-capture/goniometer/manual 2D) không?", 1)
number("Độ đúng coaching: khi hệ thống gọi một lỗi cơ bản, HLV độc lập có đồng ý lỗi đó tồn tại trong đúng pha/frame không?", 2)
para("Một câu hỏi không thay thế câu hỏi kia: hình học tốt không đảm bảo lời khuyên hữu ích; đồng thuận HLV không chứng minh góc 3D chính xác tuyệt đối.")
heading("9.2. Protocol đề xuất, không gán nhãn trước", 2)
for i, text in enumerate([
    "Chốt rubric trước khi xem output hệ thống: định nghĩa từng lỗi/pha, hướng cao-thấp, severity, điều kiện 'không đánh giá được', và mức khác biệt HLV xem là có ý nghĩa.",
    "Thu video mới theo ready/serve, tay thuận, góc quay, tốc độ và mức lỗi. Lưu mã người/phiên; không để các clip này vào tập dùng chỉnh Reference nếu chúng dùng làm hold-out.",
    "Tối thiểu 2 HLV có kinh nghiệm đánh giá độc lập; ẩn score/overlay của máy, xáo trộn clip, dùng cùng rubric. Một tập con được chấm lặp để đo intra-rater.",
    "Nếu kiểm định số đo góc 3D, ghi đồng bộ với hệ marker-based hoặc thiết bị đã được xác nhận và thống nhất định nghĩa trục/góc. Đo sai khác định nghĩa landmark trước khi quy mọi chênh lệch cho AI.",
    "Khóa phiên bản model, code, cấu hình, camera và ngưỡng trước test. Tách train/tune/test theo người chơi, không chia frame cùng một người sang cả hai tập.",
    "Phân tích theo từng bài, pha, khớp, camera view và nhóm detection-quality; báo số mẫu, mẫu bị loại/không đánh giá được và lý do. Không chỉ báo một số gộp."
], 1): number(text, i)
heading("9.3. Chỉ số báo cáo", 2)
table(["Đầu ra", "Chỉ số", "Diễn giải"], [
    ["Nhãn lỗi dạng phân loại", "Confusion matrix; sensitivity/recall, specificity, precision, F1, balanced accuracy; 95% CI.", "Đếm false positive và false negative theo từng lỗi/pha; không gộp mọi loại lỗi."],
    ["Đồng thuận HLV", "Weighted Cohen κ cho 2 người; Fleiss κ hoặc Krippendorff alpha cho >2; CI.", "Cho biết rubric có được hiểu nhất quán không trước khi dùng làm reference."],
    ["Góc liên tục", "MAE, RMSE, bias, 95% Bland–Altman limits of agreement; ICC absolute agreement kèm CI.", "MAE/RMSE là cỡ sai số; bias/LoA là độ lệch và khoảng khác biệt; ICC đo độ tin cậy tương đối, không dùng riêng."],
    ["Độ lặp lại", "ICC absolute agreement hoặc test-retest; SEM/MDC nếu phù hợp.", "Đo kết quả có ổn định khi cùng người, cùng setup, nhiều phiên không."],
    ["Chất lượng pose", "PCK/normalized landmark error nếu có annotation khớp; coverage/failure rate, tracking switches, proxy bins.", "Phân tích xem confidence proxy có phân tầng được sai số thật hay không; nếu không thì không được coi là confidence calibration."]
])
heading("9.4. Kế hoạch khả thi", 2)
bullet("Giai đoạn pilot: làm rubric với HLV, lấy một nhóm clip mới và đo độ nhất quán giữa HLV; mục tiêu là kiểm tra quy trình thu/nhãn, chưa công bố benchmark.")
bullet("Giai đoạn kiểm định: dùng ước lượng biến thiên từ pilot để tính cỡ mẫu theo độ rộng CI/sai số cần phát hiện; giữ một tập test khóa theo người chơi.")
bullet("Giai đoạn chấp nhận: đặt tiêu chí trước dựa trên tác vụ—ví dụ lỗi cơ bản cần tránh bỏ sót hay cần tránh báo nhầm—rồi mới quyết định hệ thống dùng để tự phản hồi, hỗ trợ HLV hay chỉ minh họa.")
para("Không đặt một con số người/clips duy nhất ở đây vì chưa có pilot variance, mục tiêu CI, tỷ lệ prevalence lỗi hoặc tiêu chí chấp nhận của HLV.", italic=True)

heading("10. Giới hạn và hướng phát triển", 1)
table(["Hạn chế hiện tại", "Bước phát triển"], [
    ["Single-camera 3D, không calibration ngoài và có depth ambiguity.", "Protocol camera cố định; cân nhắc 2–3 camera đồng bộ/triangulation hoặc depth sensor cho các góc trọng yếu."],
    ["Visibility/presence là score đầu ra mô hình, chưa hiệu chuẩn với sai số góc.", "Gom nhãn sai số; vẽ reliability diagram theo score bins, tính calibration error; chỉ đổi cách gọi sang confidence khi có hiệu chuẩn phù hợp."],
    ["Đoạn xương CV hiện chỉ chẩn đoán, không có ground truth để chặn pose sai.", "So sánh biến thiên, tốc độ khớp, ràng buộc xương với video đã gắn marker; tune reject rules trên validation, khóa test."],
    ["Reference có 2 HLV clip/bài và tolerance floor thủ công.", "Tăng clip HLV đa người; giữ clip độc lập để leave-one-player/coach-out; version hóa reference và lưu rubric."],
    ["Điểm số là hàm tuyến tính có ngưỡng sản phẩm.", "Kiểm định ordinal/continuous outcome đối chiếu rating HLV; xem calibration và impact của ngưỡng false alarms/missed errors."],
    ["Nhấc gót có thể nhầm do chân nhỏ trong khung.", "Tạm không dùng như phán quyết tự động; quay cận chân hoặc camera thứ hai và đánh giá riêng."],
    ["Advice không xem đủ cầu, vợt, shuttle, kết quả cú đánh hay chiến thuật.", "Mở rộng rubric với coach, racket/shuttle tracking, vị trí chạm và chất lượng cầu; đừng suy luận những biến hệ thống chưa đo."]
])
para("Mục đích hợp lý hiện tại: công cụ tham khảo/feedback cho lỗi cơ bản trong điều kiện quay được hướng dẫn; không dùng để phán xử luật thi đấu, chẩn đoán y khoa hoặc xếp hạng năng lực chính thức.", bold=True)

heading("11. Câu hỏi phản biện và câu trả lời", 1)
qas = [
    ("Hệ thống có chứng minh độ chính xác so với HLV chưa?", "Chưa. Có hai clip HLV mỗi bài dùng dựng baseline, nhưng chưa có nhãn HLV độc lập trên tập hold-out. Cần protocol blinded trong mục 9."),
    ("Nếu HLV video đã tạo chuẩn, vì sao không gọi đó là ground truth?", "Vì đó là mẫu để xây reference, không phải đánh giá độc lập; cùng dữ liệu vừa fit vừa test gây lạc quan."),
    ("Pose 3D từ một video có phải 3D đo bằng camera không?", "Không. Model suy diễn pose 3D từ RGB và prior đã học. API trả world landmarks tương đối; dự án không triangulate đa camera hay calibration bằng marker."),
    ("Visibility 0,8 có nghĩa khớp đúng 80% không?", "Không. Đây là score model, không phải xác suất sai số khớp/góc dưới một mức nào đó. Cần hiệu chuẩn với ground truth."),
    ("Dùng presence giải quyết được xương lệch chưa?", "Nó chặn thêm landmark có điểm hiện diện thấp, giảm một nhóm lỗi. Khớp bị đo sai nhưng score cao vẫn có thể lọt."),
    ("Savitzky–Golay có làm pose đúng hơn không?", "Nó giảm rung tần số cao, không sửa bias, landmark bị đặt sai hay độ sâu mơ hồ; cửa sổ còn có thể làm phẳng đỉnh nhanh."),
    ("`segment_length_robust_cv_pct` là sai số cơ thể?", "Không. Nó là mức biến thiên robust của độ dài segment model dự đoán; dùng để rà soát jitter/deformation, không quy thành sai số giải phẫu."),
    ("Điểm 90/100 có nghĩa động tác đúng 90% không?", "Không. Đây là điểm tổng hợp theo dải tolerance, weight, reliability và rule cấu hình; chưa được hiệu chuẩn thành phần trăm đúng."),
    ("Tại sao có `NOT_ASSESSED`?", "Tránh trừ điểm khi visibility/presence hoặc reliability không đủ. Tỷ lệ không đánh giá được cũng phải báo vì lọc nhiều có thể che thất bại."),
    ("Dùng ICC cao có đủ chứng minh máy khớp HLV?", "Không. ICC chịu ảnh hưởng dải biến thiên; phải xem bias, MAE/RMSE, limits of agreement và CI cùng nhau."),
    ("Vì sao literature có con số sai số nhưng không gán cho bài này?", "Khác model variant, góc camera, task, khớp, đối tượng và cách định nghĩa góc. Chỉ dùng để đặt kỳ vọng/thiết kế test, không để thay phép đo của mình."),
    ("Tại sao chưa đưa precision/recall vào báo cáo?", "Chưa có nhãn HLV cho từng clip/lỗi, nên không có true positive/false positive/false negative để tính."),
    ("Làm sao tránh rò rỉ dữ liệu?", "Chia train/tune/test theo người chơi và phiên, không theo frame. Video cùng người/phiên không xuất hiện cả ở reference tuning và test."),
    ("2–3 video HLV có đủ không?", "Đủ để tạo baseline prototype, không đủ để ước lượng đa dạng kỹ thuật và đánh giá khái quát. Cỡ mẫu kiểm định cần dựa pilot variance và CI mục tiêu."),
    ("Hệ thống xử lý lỗi huấn luyện viên đánh giá khác nhau thế nào?", "Rubric và đo inter-rater trước. Không ép bất đồng thành một nhãn nếu không có quy tắc consensus; báo mức đồng thuận và adjudication."),
    ("Khả năng dùng trong thi đấu hoặc đánh giá chính thức?", "Chưa. Cần validation rộng hơn, ngưỡng chấp nhận định trước và đánh giá nhóm người/góc quay/thiết bị."),
    ("Khi nào nên tin output cho một clip?", "Khi người chơi đủ lớn, camera cố định, đủ FPS, ít che khuất, đúng tay và góc tương tự Reference; vẫn phải đọc QC, warnings và overlay."),
    ("Tại sao điểm có thể phạt false positive?", "Sai số pose, timing, camera, reference hẹp hoặc rubric có thể làm đặc trưng lệch. Cần human review/abstain khi reliability thấp và theo dõi false alarm."),
    ("Hiện đã kiểm định bằng Vicon/HLV chưa?", "Chưa cho bộ video và cấu hình hiện tại. Tài liệu công bố bên ngoài là bối cảnh phương pháp, không phải phép đo thực hiện trên dự án."),
    ("Bước tiếp theo có giá trị nhất là gì?", "Thu tập clip hold-out mới, có 2–3 HLV chấm mù theo rubric; giữ một tập riêng cho đánh giá. Nếu cần xác nhận góc 3D, đồng bộ marker-based trên một subset.")
]
for i, (q, a) in enumerate(qas, 1):
    p = ET.SubElement(body, tag("p"))
    run(p, f"{i}. {q}", bold=True, color="0B3D2E")
    p2 = ET.SubElement(body, tag("p"))
    pp = ET.SubElement(p2, tag("pPr"))
    ET.SubElement(pp, tag("ind"), {tag("left"): "360"})
    run(p2, "Trả lời: " + a)

heading("12. Bảng tham số chính", 1)
table(["Tham số", "Hiện tại", "Ảnh hưởng"], [
    ["pose.min_detection_conf / min_presence_conf / min_tracking_conf", "0,50 / 0,50 / 0,50", "Confidence đầu detector/presence/tracking."],
    ["quality.visibility_min / presence_min", "0,50 / 0,50", "Mỗi landmark phải qua cả hai điều kiện."],
    ["quality.min_reliability_to_score", "0,40", "Dưới mức này đặc trưng không được chấm."],
    ["quality.gap_interp_max_s / interp_reliability", "0,25 s / 0,70", "Khuyết ngắn mới được nội suy và giảm trọng số."],
    ["quality.smooth_window_s / smooth_poly", "0,23 s / 2", "Làm mượt từng chuỗi liên tục."],
    ["quality.substitute_reliability", "0,70", "Khi dùng bên đối xứng thay bên thiếu."],
    ["serve phase weights", "0,20 / 0,20 / 0,40 / 0,20", "Chuẩn bị/rút vợt/chạm cầu/kết thúc."],
    ["scoring level weights / decay_factor", "PRIMARY 1, SECONDARY 0,5 / 1,5", "Độ ưu tiên và tốc độ giảm điểm ngoài tolerance."],
    ["Reference clip count", "2 clip/bài ở snapshot hiện tại", "Ít clip: dung sai dựa vào floor, cần cảnh báo tham khảo."]
])

heading("Tài liệu tham khảo", 1)
citation(1, "Google AI Edge. Pose Landmarker: task output and model configuration.", "https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker", "Nguồn chính thức về landmark, world coordinates, visibility/presence và các confidence setting.")
citation(2, "Ji X, Fang Q, Dong J, Shuai Q, Jiang W, Zhou X. A survey on monocular 3D human pose estimation. Virtual Reality & Intelligent Hardware. 2020;2(6):471–500. DOI: 10.1016/j.vrih.2020.04.005.", "https://doi.org/10.1016/j.vrih.2020.04.005", "Tổng quan các thách thức depth ambiguity, occlusion và dữ liệu.")
citation(3, "Yue X, Gu Y, Yu B. Validation of Single-Camera MediaPipe BlazePose for Knee Joint Angle Measurement Across Multiple Functional Tasks. JMIR Rehabil Assist Technol. 2026;13:e102399. DOI: 10.2196/102399.", "https://rehab.jmir.org/2026/1/e102399", "15 người khỏe mạnh; study-specific knee tasks; xem mục kết quả để phân biệt MAE/LoA theo task và giới hạn chuyển giao.")
citation(4, "Balci IC et al. Reliability assessment of markerless technologies in biomechanical motion analysis: a performance comparison. Front Sports Act Living. 2025/online 2026;7:1712332. DOI: 10.3389/fspor.2025.1712332.", "https://doi.org/10.3389/fspor.2025.1712332", "Báo ICC MediaPipe 3D thay đổi theo joint/movement; thiết kế một người, động tác cơ bản, hạn chế khái quát.")
citation(5, "Hazeli K et al. Evaluation and Error Characterization of a Multi-View 3D Markerless Motion Capture System for Human Kinematics. Sensors. 2026;26(21):6773. DOI: 10.3390/s26216773.", "https://doi.org/10.3390/s26216773", "MediaPipe đa camera đối chiếu Vicon trên squat/lunge; nhấn mạnh visibility/camera geometry và không đồng nhất với đơn camera.")
citation(6, "Seong M et al. MultiSenseBadminton: Wearable Sensor–Based Biomechanical Dataset for Evaluation of Badminton Performance. Scientific Data. 2024;11:343. DOI: 10.1038/s41597-024-03144-z.", "https://doi.org/10.1038/s41597-024-03144-z", "Dataset cầu lông đa cảm biến, 25 người, 7.763 swing và các annotation liên quan coach/skill.")
para("Ngày truy cập tài liệu web: 05/12/2026. Nguồn ngoài chỉ dùng làm bằng chứng bối cảnh và thiết kế protocol; không được dùng để gán số accuracy cho Badminton3D.", italic=True, color="666666")

# Section/page settings
sect = ET.SubElement(body, tag("sectPr"))
ET.SubElement(sect, tag("footerReference"), {tag("type"): "default", f"{{{R}}}id": "rId2"})
ET.SubElement(sect, tag("pgSz"), {tag("w"): "11906", tag("h"): "16838"})
ET.SubElement(sect, tag("pgMar"), {tag("top"): "1100", tag("right"): "1050", tag("bottom"): "1050", tag("left"): "1050", tag("header"): "500", tag("footer"): "500", tag("gutter"): "0"})
ET.SubElement(sect, tag("cols"), {tag("space"): "425"})
ET.SubElement(sect, tag("docGrid"), {tag("type"): "default", tag("linePitch"): "360"})

styles = ET.Element(tag("styles"))
def style(style_id, name, based="Normal", size=21, color="222222", bold=False, before=0, after=120):
    s = ET.SubElement(styles, tag("style"), {tag("type"): "paragraph", tag("styleId"): style_id})
    ET.SubElement(s, tag("name"), {tag("val"): name})
    if based: ET.SubElement(s, tag("basedOn"), {tag("val"): based})
    rp = ET.SubElement(s, tag("rPr"))
    ET.SubElement(rp, tag("rFonts"), {tag("ascii"): "Aptos", tag("hAnsi"): "Aptos", tag("eastAsia"): "Aptos"})
    ET.SubElement(rp, tag("sz"), {tag("val"): str(size)})
    ET.SubElement(rp, tag("color"), {tag("val"): color})
    if bold: ET.SubElement(rp, tag("b"))
    pp = ET.SubElement(s, tag("pPr"))
    ET.SubElement(pp, tag("spacing"), {tag("before"): str(before), tag("after"): str(after), tag("line"): "270"})
    if style_id.startswith("Heading"):
        ET.SubElement(pp, tag("keepNext"))
style("Normal", "Normal", based=None, size=20, after=120)
style("Title", "Title", size=40, color="0B3D2E", bold=True, before=1000, after=220)
style("Subtitle", "Subtitle", size=27, color="0E7A56", bold=True, after=240)
style("Heading1", "heading 1", size=30, color="0B3D2E", bold=True, before=320, after=160)
style("Heading2", "heading 2", size=24, color="0E7A56", bold=True, before=240, after=100)

document_rels = ET.Element(f"{{{REL}}}Relationships")
for rid, target, typ in [
    ("rId1", "styles.xml", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles"),
    ("rId2", "footer1.xml", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer"),
]:
    ET.SubElement(document_rels, f"{{{REL}}}Relationship", {"Id": rid, "Type": typ, "Target": target})
for rid, target, typ in rels:
    ET.SubElement(document_rels, f"{{{REL}}}Relationship", {"Id": rid, "Type": typ, "Target": target, "TargetMode": "External"})

footer = ET.Element(tag("ftr"))
fp = ET.SubElement(footer, tag("p"))
fpp = ET.SubElement(fp, tag("pPr"))
ET.SubElement(fpp, tag("jc"), {tag("val"): "center"})
run(fp, "Badminton3D • Báo cáo kỹ thuật • ", color="666666", size=16)
fr = ET.SubElement(fp, tag("r"))
ET.SubElement(fr, tag("fldChar"), {tag("fldCharType"): "begin"})
fr2 = ET.SubElement(fp, tag("r")); ET.SubElement(fr2, tag("instrText")).text = " PAGE "
fr3 = ET.SubElement(fp, tag("r")); ET.SubElement(fr3, tag("fldChar"), {tag("fldCharType"): "end"})

content_types = ET.Element(f"{{{CT}}}Types")
ET.SubElement(content_types, f"{{{CT}}}Default", {"Extension": "rels", "ContentType": "application/vnd.openxmlformats-package.relationships+xml"})
ET.SubElement(content_types, f"{{{CT}}}Default", {"Extension": "xml", "ContentType": "application/xml"})
for part, ctype in [("document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"),
                    ("styles.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"),
                    ("footer1.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml")]:
    ET.SubElement(content_types, f"{{{CT}}}Override", {"PartName": f"/word/{part}", "ContentType": ctype})

package_rels = ET.Element(f"{{{REL}}}Relationships")
ET.SubElement(package_rels, f"{{{REL}}}Relationship", {"Id": "rId1", "Type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument", "Target": "word/document.xml"})
core = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>Báo cáo kỹ thuật và kế hoạch kiểm định Badminton3D</dc:title><dc:subject>Pose estimation, biomechanics, validation</dc:subject><dc:creator>Badminton3D Project</dc:creator><dc:description>Tài liệu kỹ thuật dựa trên mã nguồn hiện tại và nguồn nghiên cứu công bố; không khẳng định accuracy chưa được đo.</dc:description></cp:coreProperties>'''

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
with ZipFile(OUTPUT, "w", ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", ET.tostring(content_types, encoding="utf-8", xml_declaration=True))
    z.writestr("_rels/.rels", ET.tostring(package_rels, encoding="utf-8", xml_declaration=True))
    z.writestr("docProps/core.xml", core)
    z.writestr("word/document.xml", ET.tostring(doc, encoding="utf-8", xml_declaration=True))
    z.writestr("word/styles.xml", ET.tostring(styles, encoding="utf-8", xml_declaration=True))
    z.writestr("word/_rels/document.xml.rels", ET.tostring(document_rels, encoding="utf-8", xml_declaration=True))
    z.writestr("word/footer1.xml", ET.tostring(footer, encoding="utf-8", xml_declaration=True))
print(OUTPUT)
