# Báo cáo quá trình phát triển Badminton3D

## Từ video đầu vào đến phản hồi kỹ thuật cầu lông

**Phiên bản mã nguồn được rà soát:** 1.4.0  
**Ngày lập:** 05/12/2026  
**Thư mục:** `D:\badminton-3d`  
**Nguồn tổng hợp:** tài liệu Markdown trong dự án và các mốc trao đổi phát triển. Không có nhật ký commit đầy đủ để gắn ngày chính xác cho từng thay đổi, nên phần lịch sử được trình bày theo thứ tự công việc.

> **Kết luận:** Badminton3D hiện là ứng dụng prototype có thể phân tích hai bài cầu lông `ready` và `serve`, tạo điểm, lỗi, hướng sửa, overlay, ảnh chụp lỗi và lịch sử học viên. Pose 3D được mô hình ước lượng từ video RGB một camera. Tài liệu dự án ghi nhận hệ thống phân biệt được một số lỗi cơ bản trong bộ video đã chọn; chưa chứng minh độ chính xác tổng quát so với HLV hoặc motion-capture.

## Mục lục

- Bài toán và phạm vi
- Quá trình phát triển đến hiện tại
- Dữ liệu đầu vào và cách chọn mẫu
- Pipeline từ video đến báo cáo
- Các quyết định kỹ thuật
- Đầu ra và vận hành
- Kết quả và cách diễn giải
- Hạn chế và hướng phát triển
- Câu hỏi phản biện
- Tái tạo kết quả và tài liệu nguồn

## 1. Bài toán và phạm vi

Mục tiêu là biến video tập thành phản hồi dễ đọc: người tập lệch ở đâu, mức lệch bao nhiêu, nên sửa thế nào và có thể xem lại frame mắc lỗi. Bản ban đầu lưu kết quả tĩnh theo tên video, có nguy cơ ghi đè; thiếu snapshot, thời gian xử lý và lịch sử tập nội bộ.

Trong quá trình hoàn thiện, phạm vi được giữ có chủ đích: bảo toàn video đầu vào và cách xử lý đang dùng, ưu tiên lỗi tư thế cầu lông cơ bản. Bản hiện tại tập trung `ready` và `serve`, không tuyên bố chấm được mọi kỹ thuật cầu lông, chiến thuật, quỹ đạo cầu hoặc môn thể thao khác.

## 2. Quá trình phát triển đến hiện tại

| Chặng | Công việc | Kết quả và giới hạn |
|---|---|---|
| 1. Chốt phạm vi | Giữ hai bài cầu lông cơ bản và các video người dùng đang có; đặt dự án độc lập trên ổ D. | Tập trung hoàn thiện pipeline thay vì mở rộng đầu vào sang nhiều video/môn chưa có chấm điểm. |
| 2. Lưu phiên | Thêm `session_uid` dạng `<video>_<YYYYMMDD_HHMMSS>`, `--no-timestamp`, `--recorded-at`, thời gian xử lý và snapshot. | Kết quả mỗi lượt có thư mục riêng; có thể tra lại frame lỗi. `processing_time_s` không tính thời gian quay trực tiếp. |
| 3. Lịch sử luyện tập | Tạo SQLite trong `app_data/`, các bảng học viên, phiên, pha và lỗi; lưu đường dẫn tương đối. | Truy vấn lịch sử và lỗi thường gặp; kết quả vẫn hoạt động nếu CSDL lỗi theo thiết kế fallback. |
| 4. Hồ sơ/giao diện | Bổ sung tìm học viên/HLV theo mã hoặc tên, tạo hồ sơ học viên và gắn video đầu vào với hồ sơ. | Hỗ trợ quy trình sử dụng và theo dõi tiến bộ; không tự làm tăng độ chính xác phân tích. |
| 5. Sửa lỗi giao diện | Traceback `NameError: json is not defined` tại `reference_rows`; engine hiện import `json`. | Khắc phục lỗi đọc bảng chuẩn HLV trong giao diện. |
| 6. Chạy thử | Người dùng báo đã chạy lại hai video sau các thay đổi trước đó. | Là smoke-test theo trao đổi; tên video và số liệu không được lưu trong hội thoại nên không coi là accuracy benchmark. |
| 7. Rà soát pose | Thêm cổng `visibility` + `presence`; báo reliability proxy và độ phân tán chiều dài đoạn xương. | Cảnh báo thêm một số pose đáng nghi; chưa đo sai số thật và không tự chỉnh pose. |
| 8. Tài liệu/đối chiếu | Tạo báo cáo kỹ thuật, đọc nghiên cứu thực tế, so sánh AI_COACH và quyết định chỉ mượn cách tổ chức báo cáo. | Không chuyển bài toán sang chạy nước rút; các phần kiểm định lớn để lại cho giai đoạn sau. |

**Lưu ý về phiên bản số liệu:** cổng `presence` và chỉ báo CV xương được thêm sau snapshot trong `docs/RESULTS.md`. Báo cáo này không tuyên bố đã chạy lại toàn bộ 31 video sau các thay đổi đó.

## 3. Dữ liệu đầu vào và chọn mẫu

### 3.1. Quy ước video

Tên tệp theo `<role>_<action>_<id>.mp4`: `role` là `coach` hoặc `trainee`; `action` là `ready` hoặc `serve`. Tệp JSON cùng tên có thể khai báo `racket_hand`, `person_roi` và `serve_windows_s` nếu cần.

Hướng dẫn quay: camera cố định, thấy toàn thân, người chiếm khoảng một nửa chiều cao khung hình, góc gần với video HLV dựng chuẩn; bài `serve` nên quay từ phía tay vợt để hạn chế che khuất. Đây là điều kiện quay được khuyến nghị, không bảo đảm mọi camera cho kết quả tương đương.

### 3.2. Bộ dữ liệu trong tài liệu hiện có

`docs/RESULTS.md` và `docs/SELECTION.md` ghi **31 video: 13 HLV và 18 người tập**. Snapshot minh họa chính chọn **10 video**: 4 HLV dựng chuẩn (2 mỗi bài) và 6 người tập (2 ready, 4 serve). Các video còn lại được chuyển vào `_luu_tru/`, không xóa.

Chọn mẫu giúp loại clip sai bài, di chuyển liên tục, che khớp, quay lệch hoặc trùng lỗi. Ví dụ, `coach_ready_07` gần nhóm người tập sai; khi thử đưa vào chuẩn, tài liệu ghi 0/7 người tập bị bắt lỗi, trong khi chuẩn từ `coach_ready_01` + `coach_ready_04` bắt 7/7 trong nhóm đó. `coach_serve_07` chỉ đóng góp ba pha do clip không có bước chuẩn bị thật.

**Hạn chế phương pháp:** video được tuyển sau khi xem độ ổn định và đầu ra chấm. Đây là bộ minh họa có chọn lọc, không phải tập test ngẫu nhiên hoặc độc lập. Không dùng các số liệu này để suy rộng sang người mới, góc quay mới hay các lỗi chưa được gắn nhãn.

**Điểm cần đồng bộ trước khi nộp:** `README.md` nói output mẫu có 9 video (4 HLV + 5 người tập), trong khi `docs/RESULTS.md` và `docs/SELECTION.md` mô tả 10 video (4 HLV + 6 người tập). Báo cáo này dùng snapshot 10 video của hai tài liệu kết quả/lựa chọn; nên chỉnh README để thống nhất. Tương tự, các con số coverage so với bản cũ trong README và snapshot đo 10 video không cùng mốc dữ liệu, không ghép thành một chuỗi benchmark nếu chưa xác định tập/mốc chạy.

## 4. Pipeline từ video đến báo cáo

```text
Video + annotation JSON (nếu có)
  → đọc frame/FPS và kiểm tra chất lượng video
  → MediaPipe Pose Landmarker: 2D + confidence + world 3D ước lượng
  → chọn/bám người, lọc khớp yếu, nội suy khe ngắn, làm mượt
  → đặc trưng khớp và phân đoạn ready/serve
  → so với Reference HLV, chấm điểm và sinh lỗi/hướng sửa
  → overlay, snapshot, HTML/JSON, CSV, SQLite
```

### 4.1. Chọn mô hình và trích pose

Dự án dùng `pose_landmarker_full.task` của MediaPipe, có sẵn trong thư mục `models/`. Lựa chọn này phù hợp prototype cần landmark thân/bàn chân và đầu ra world landmarks, đồng thời dễ triển khai trong dự án độc lập. Đây không phải kết luận rằng MediaPipe chính xác nhất trong mọi chuyển động.

`pose_io.py` đọc video tuần tự và gọi Pose Landmarker ở chế độ `IMAGE`. Hệ thống có thể dò tối đa ba người, chọn người lớn nhất/gần ROI và bám theo hộp giữa các frame; khi mất dấu có thể dò crop quanh vị trí trước hoặc quét tile. YOLO ONNX là tùy chọn; tài liệu ghi chưa chạy với trọng số mô hình thật.

Mỗi frame lưu pixel 2D, `visibility`, `presence` và world coordinates có gốc gần giữa hông. World coordinates là **ước lượng 3D đơn camera** từ mô hình. Dự án chưa hiệu chuẩn camera, triangulate nhiều camera hay đối chứng marker/Vicon. Vì vậy không gọi đây là phép đo 3D phòng thí nghiệm.

### 4.2. Chất lượng và xử lý mất khớp

Trong cấu hình hiện tại, landmark thân cần được phát hiện, `visibility ≥ 0,5`, `presence ≥ 0,5` và tọa độ 3D hợp lệ. Reliability trực tiếp dùng `min(visibility, presence)`. Pose cache cũ thiếu presence được trích lại để qua cổng mới.

Khe mất tối đa 0,25 giây được nội suy khi có đầu hợp lệ ở hai bên, rồi giảm trọng số ×0,7. Tín hiệu được làm mượt Savitzky–Golay khoảng 0,23 giây, bậc 2. Thay bên đối xứng trong một số đặc trưng cũng giảm trọng số ×0,7. Đơn vị có reliability dưới 0,4 có thể thành “không đánh giá” thay vì bị phạt.

Báo cáo có `joint_reliability_proxy_mean` và `segment_length_robust_cv_pct` cho tám đoạn xương. Đây là **chỉ báo sàng lọc**, không phải xác suất đúng, sai số góc hoặc sai số giải phẫu. Chỉ báo CV không tự sửa pose và không loại frame.

### 4.3. Đặc trưng và phân đoạn

| Bài | Đặc trưng | Cách chọn đoạn |
|---|---|---|
| `ready` | Góc gối, hông, khuỷu, nâng tay/vai, nghiêng thân, tỷ lệ rộng chân/vai. | Dựa vào tốc độ thân; chỉ chấm sau khi tốc độ thấp liên tục đủ lâu, đoạn ngắn hơn 0,5 giây bị bỏ. Đứng yên không bảo đảm người đó đang vào tư thế ready đúng. |
| `serve` | Góc khuỷu/vai, cao độ và tầm với cổ tay, gối, hông, thân; kiểm tra thêm vung xả đà và nhấc gót. | Tìm đỉnh hoạt động tay, xác định chuẩn bị, rút vợt, chạm cầu, kết thúc. Clip cắt sát có fallback 
o_prep`, không chấm pha chuẩn bị giả. |

Tốc độ thân dùng vị trí theo thời gian và tỷ lệ mét/pixel suy ra từ kích thước thân pose. Đây là xấp xỉ để phân đoạn, không phải phép đo tốc độ độc lập đã hiệu chuẩn.

### 4.4. Dựng chuẩn và tính điểm

Mỗi video HLV đóng góp một thống kê cho từng đặc trưng; trung vị các video tạo tâm chuẩn. Serve có chuẩn riêng từng pha. Dung sai là giá trị lớn hơn giữa floor cấu hình và một phần độ dao động giữa clip. Floor được rà soát bằng các hệ số trên bộ HLV nhỏ; lựa chọn hiện tại khoảng ×1,5 cho ready, ×1,25 cho serve.

Một đặc trưng đạt 100 điểm trong dung sai, sau đó giảm tuyến tính theo mức lệch. PRIMARY có trọng số 1, SECONDARY 0,5; trọng số còn nhân reliability. Điểm serve tổng hợp theo pha; lỗi PRIMARY cực nặng có thể giới hạn điểm tối đa ở 69. Xếp loại dùng các ngưỡng 85/70/50.

Điểm là **chỉ số nội bộ theo rubric/cấu hình**, không có nghĩa 90 điểm là đúng 90%. Dung sai chưa được hiệu chuẩn với điểm HLV độc lập và không phải chuẩn kỹ thuật cầu lông phổ quát.

## 5. Các quyết định và điều rút ra

- **Valid theo từng góc:** một khớp bị che không làm mất toàn bộ đặc trưng không liên quan; đổi lại phải báo coverage và không đánh giá khi dữ liệu yếu.
- **Sửa tách serve:** quy tắc bước chuẩn bị ban đầu chỉ tìm được ít nhất một cú ở 8/17 video trong lần rà soát; thêm xử lý đoạn tăng tốc và fallback clip cắt sát, tài liệu ghi 17/17. Đây chỉ là kết quả trên bộ rà soát.
- **Khai báo tay vợt:** bộ tự chọn nhầm tay ở hai video; annotation JSON làm rõ tay cầm vợt.
- **Giới hạn điểm nghiêm trọng:** trung bình có thể che lỗi PRIMARY lớn nên thêm cap 69; vẫn lưu điểm thô và thông tin lỗi.
- **Không đưa DTW vào chấm:** thử nghiệm cho thấy khác biệt nhịp giữa hai HLV lớn hơn khoảng cách của nhiều người tập đến HLV; chưa có lợi ích ổn định trong bộ nhỏ này.
- **Nhấc gót còn hạn chế:** trị số ca lỗi thật lẫn với dải HLV/người khác. Hạ ngưỡng có thể tăng báo nhầm; cần video cận chân/đối chứng tốt hơn.
- **Làm mượt theo thời gian:** đổi cửa sổ cố định số frame sang khoảng 0,23 giây để mức làm mượt gần nhất giữa các FPS.
- **YOLO chưa được coi là tính năng xác nhận:** nhánh ONNX cần trọng số thật; prototype hiện dùng MediaPipe và tracker/crop/tiling.

## 6. Đầu ra và vận hành

Mỗi lượt `analyze`/`record` tạo `Output/<session_uid>/` gồm `report.html`, `report.json`, overlay, biểu đồ, CSV và `snapshots/`. `processing_time_s` đo đến lúc xuất báo cáo, không tính thời gian quay. Snapshot có `pause_frame` và đường dẫn tương đối.

SQLite tại `app_data/badminton3d.db` lưu hồ sơ học viên, phiên chấm, pha và lỗi; đường dẫn lưu tương đối theo thư mục dự án. Giao diện có tra cứu mã/tên, tạo hồ sơ học viên/HLV, gắn video cho học viên và xem lịch sử. `--no-timestamp` giữ thư mục tên gốc khi cần chạy hàng loạt.

Ứng dụng phù hợp làm công cụ phản hồi bổ trợ cho ready/serve cơ bản trong điều kiện quay được hướng dẫn. HLV cần xem overlay và xác nhận chuyên môn; hệ thống chưa đánh giá luật thi đấu, chiến thuật, quỹ đạo cầu, an toàn y khoa hay năng lực tổng thể.

## 7. Kết quả đã ghi và ý nghĩa

Bảng trong `docs/RESULTS.md` ghi coverage trên bộ 10 video là **94,2% → 98,9% cho ready** và **99,6% → 100% cho serve**, theo các định nghĩa coverage của dự án. Coverage là tỷ lệ dữ liệu/đặc trưng sử dụng được, không phải tỷ lệ pose đúng.

| Nhóm | Điểm snapshot | Cách hiểu |
|---|---:|---|
| HLV ready (bỏ-một-video) | 92,7; 94,0 | Mỗi lượt chỉ còn một video HLV làm chuẩn đối chiếu; tài liệu gọi là tham khảo. |
| 2 trainee ready chọn | 37,4; 29,5 | Cho thấy các ca đứng quá thẳng bị chấm thấp trong ví dụ đã chọn. |
| HLV serve (bỏ-một-video) | 95,9; 95,9 | Chuẩn nhỏ, có clip chỉ đóng góp ba pha. |
| 4 trainee serve chọn | 65,0; 59,0; 47,8; 89,0 | Một số lỗi tay/cổ tay và thân được nêu; ca thân đổ 17° vẫn được 89, chỉ ra ngưỡng lỗi nhẹ còn rộng. |

Tài liệu ghi ready bắt 7/7 video sai đứng thẳng trong nhóm được rà soát; một số lỗi nặng serve cũng được phát hiện. Tuy nhiên chưa có nhãn lỗi độc lập cho từng clip, nên chưa tính được precision/recall/false alarm và chưa chứng minh điểm máy đồng thuận với HLV. Điểm trên bảng không phải accuracy.

## 8. Hạn chế và hướng phát triển

### Hạn chế hiện tại

1. Chỉ có hai video HLV mỗi bài làm chuẩn; khó đại diện nhiều người, kỹ thuật và góc quay.
2. Bộ minh họa được tuyển chọn sau khi xem đầu ra; chưa có tập test độc lập và nhãn lỗi có chủ đích.
3. Pose 3D đơn camera chịu ảnh hưởng góc nhìn, che khuất và kích thước người trong khung; chưa có ground truth marker/mocap.
4. Nhấc gót chưa đáng tin; bàn chân/cổ tay nhỏ hoặc mờ dễ sai.
5. Đứng yên có thể bị gán `READY` dù chỉ là đứng nghỉ.
6. Clip serve cắt sát hoặc tay vợt bị che làm thiếu pha/sai tay đo.
7. YOLO chưa chạy với trọng số thật; webcam thật chưa được xác nhận trong snapshot tài liệu. Người dùng có báo đã thử hai video sau cập nhật trước đó, nhưng không có tên/số liệu trong trao đổi.
8. Cổng presence và CV xương mới chưa được chạy lại toàn bộ 31 video cho báo cáo này.
9. Registry đa môn mới là kiến trúc mở rộng; engine chấm hiện tại chỉ có cầu lông.

### Hướng tiếp theo

- **Gần hạn:** quay thêm HLV `ready` cùng góc với người tập; quay người gần camera hơn; khai báo tay vợt; quay cận bàn chân để xem nhấc gót; gắn nhãn lỗi cơ bản và thử webcam thật.
- **Khi đủ dữ liệu:** có nhiều HLV chấm mù cùng video, giữ tập người/phiên độc lập, đo đồng thuận và sai số máy–HLV trước khi chỉnh ngưỡng.
- **Để xác nhận 3D:** đối chiếu một tập con với camera đa góc hiệu chuẩn hoặc motion-capture; không mượn accuracy từ bài báo khác.
- **Mở rộng môn:** chỉ thêm môn khi có engine, pha, đặc trưng, rubric HLV và reference riêng. Tạo YAML/giao diện mới chưa đồng nghĩa môn đó đã được chấm.

## 9. Câu hỏi phản biện và câu trả lời gợi ý

1. **Hệ thống hiện chấm gì?** — Ready và serve cơ bản của cầu lông; môn khác chưa có engine chấm.
2. **Đây có phải 3D đo bằng camera 3D?** — Không, là world landmarks ước lượng từ RGB một camera; chưa calibration/triangulation.
3. **Vì sao chọn MediaPipe?** — Có landmark thân/bàn chân và world output, model đi kèm dự án, phù hợp prototype độc lập; chưa chứng minh tốt nhất mọi model.
4. **Visibility 0,8 có nghĩa khớp đúng 80%?** — Không; là score mô hình, chưa hiệu chuẩn thành xác suất sai số.
5. **Presence/CV xương giải quyết được skeleton jitter?** — Chỉ giúp sàng lọc/cảnh báo; không phát hiện hết và không đo sai số góc thật.
6. **Tại sao nội suy và làm mượt?** — Giảm khe mất ngắn/rung; có thể làm phẳng đỉnh nhanh nên giới hạn và giảm trọng số.
7. **Vì sao không dùng deep learning chấm điểm?** — Nhãn nhỏ; đặc trưng/rule hiện tại dễ giải thích. ML cần tập train/test đủ độc lập.
8. **Hai video HLV mỗi bài đủ chưa?** — Đủ prototype, không đủ khái quát hóa.
9. **Vì sao loại `coach_ready_07`?** — Clip gần nhóm sai; thử đưa vào chuẩn làm mất khả năng bắt lỗi nhóm đó. Phải công khai đây là quyết định theo mục tiêu và có thể gây selection bias.
10. **89 điểm nghĩa đúng 89%?** — Không; là điểm rubric theo tolerance/weights/reliability.
11. **Đã chứng minh khớp đánh giá HLV chưa?** — Chưa; chưa có tập mới được HLV chấm độc lập.
12. **Tại sao thân đổ 17° vẫn được 89?** — Ngưỡng hiện tại xem là lỗi nhẹ và dung sai tương đối rộng.
13. **Coverage 99% có nghĩa pose chính xác?** — Không; chỉ là phần dữ liệu/đặc trưng sử dụng được.
14. **Vì sao bỏ DTW?** — Khác nhịp giữa HLV trong thử nghiệm lớn hơn tín hiệu ở nhiều người tập; chưa có lợi ích ổn định.
15. **Nhấc gót đã giải quyết?** — Chưa; hạ ngưỡng tăng báo nhầm, cần quay cận chân/đối chứng.
16. **Xử lý nhiều người ra sao?** — Dò nhiều pose, chọn/bám theo kích thước hoặc ROI; cần xem cảnh báo/overlay nếu người giao cắt.
17. **SQLite làm điểm chính xác hơn không?** — Không trực tiếp; giúp không mất phiên, truy xuất lịch sử và lỗi.
18. **Thời gian xử lý gồm gì?** — Từ đọc/xử lý đến xuất báo cáo; không gồm thời lượng quay.
19. **Kết quả `RESULTS.md` có phải test độc lập?** — Không; là snapshot trên mẫu đã chọn, HLV bỏ-một-video chỉ mang tính tham khảo.
20. **Có thể dùng thực tế thế nào?** — Tham khảo sửa lỗi cơ bản, trong góc quay phù hợp; HLV vẫn xác nhận.
21. **Tại sao chưa gọi là đa môn?** — Có registry/engine contract nhưng mới có engine cầu lông.
22. **Bước tiếp theo có giá trị nhất?** — Video HLV cùng góc, nhãn lỗi rõ, đánh giá mù trên người chưa dùng chỉnh chuẩn.

## 10. Tái tạo kết quả

```powershell
pip install -r requirements.txt
python -m badminton3d run
python -m badminton3d analyze Input/trainee_serve_01.mp4
# Xem Output/_tong_hop/index.html hoặc Output/<session_uid>/report.html
```

Dựng lại chuẩn chỉ khi video HLV phù hợp; lưu danh sách clip và cấu hình đi kèm. Video trong `_luu_tru/` không tham gia `run` mặc định.

## 11. Tài liệu nguồn và truy xuất

| Nội dung báo cáo | Tài liệu dự án |
|---|---|
| Phương pháp pose, lọc, phân đoạn, điểm | `docs/METHOD.md`, `config/badminton3d.yaml`, `badminton3d/` |
| Chọn video và các kết quả | `docs/SELECTION.md`, `docs/selection_table.csv`, `docs/RESULTS.md` |
| Chuẩn HLV | `Reference/README.md`, `Reference/ready.json`, `Reference/serve.json` |
| Đầu vào/annotation | `Input/README.md` |
| Session, snapshots, CSDL | `docs/SESSIONS_DB.md`, `badminton3d/database.py` |
| UI/engine đa môn | `docs/MULTISPORT.md`, `docs/engine_template.py`, `badminton3d/sports.py` |
| Cài đặt/CLI/giới hạn | `README.md`, `pyproject.toml` |

### Nghiên cứu tham khảo

- MediaPipe Pose Landmarker — API landmark/world coordinates/visibility/presence: [MediaPipe Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker). Tài liệu API không phải kiểm định Badminton3D.
- Yue, Gu & Yu (2026), BlazePose đơn camera đo góc gối ở các tác vụ chức năng: [Yue, Gu & Yu (2026)](https://rehab.jmir.org/2026/1/e102399). Kết quả chỉ thuộc cấu hình và tác vụ nghiên cứu đó, không chuyển thành accuracy của dự án.
- Ji et al. (2020), tổng quan ước lượng pose 3D đơn camera và thách thức độ sâu/che khuất: [Ji et al. (2020)](https://doi.org/10.1016/j.vrih.2020.04.005).

> Những gì chưa có phép đo đối chứng được ghi là giới hạn hoặc kế hoạch, không trình bày như kết quả đã đạt.
