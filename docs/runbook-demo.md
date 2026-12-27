# Runbook demo 3 phút

Kịch bản đầy đủ: §21 của [plan](./HOC-TRO-AI-PROJECT-v2.3.md). Trang này là tờ giấy cầm tay.

## Trước giờ diễn
- [ ] `.env`: `DEMO_MODE=true`. Build lại web để nút phiên trình diễn hiện ra (`docker compose up --build`).
- [ ] Tạo sẵn 1 tài khoản phụ huynh, 1 hồ sơ bé với tên hư cấu, đồng ý đủ `app_use` và `voice_stt`. Chỉ dùng hồ sơ này để trình diễn: mỗi lần bấm, ký ức của Bơ về bài Phép cộng phân số bị đặt lại từ đầu.
- [ ] Học trọn một buổi thường để có báo cáo thật cho phần cuối. Phiên trình diễn không sinh báo cáo, không vào CSV và không làm Bơ lên cấp thật, nên tập bao nhiêu lần thì báo cáo này vẫn nằm trên cùng.
- [ ] Mở sẵn hai tab: tab 1 là hồ sơ bé ở màn chọn bài, tab 2 đăng nhập phụ huynh và để ở đúng báo cáo đó. Mỗi tab đăng nhập riêng; hồ sơ bé hết giờ sau 3 tiếng nên đưa máy cho bé sát giờ diễn.
- [ ] Mở trang đầu một lần khi còn mạng, để lúc mất mạng vẫn xem được báo cáo mẫu.
- [ ] Xuất sẵn ảnh CSV ẩn danh.
- [ ] Hai video nằm trên máy, mở được khi rút mạng: video backup **60 giây** quay đúng nhịp bên dưới, và ảnh từng màn.
- [ ] Thử mic, loa, mạng tại chỗ, cho phép micro sẵn. Thử hai phím tắt trên đúng máy sẽ diễn. Tắt thông báo. Cắm sạc.
- [ ] Mỗi thành viên bấm giờ đủ 3 lượt.

## Nhịp
Bấm **"Phiên trình diễn 3 phút"** ở màn chọn bài. Phiên mở sẵn phần Dạy Bơ của bài Phép cộng phân số: các phần khác Bơ đã biết, còn đúng một phần để dạy.

| Giây | Việc | Thao tác |
|---|---|---|
| 0–20 | **Bí kíp mật.** Bé học trước đã | Bấm **Bí kíp**, chạm hai vết mực, đọc lướt hình → **Quay lại dạy Bơ** |
| 20–55 | **Dạy sai cho Bơ xem.** Bơ không chê, Bơ làm theo rồi tự thấy lạ | **Lắp thẻ** → *cộng lại* + *cộng lại* → **Đưa vào não Bơ**. Chỉ vào phép tính Bơ vừa làm và hai nửa cái bánh |
| 55–80 | **Chấm vở.** Bé tìm bước hỏng, không phải chọn đáp án | **Cho Bơ đi thi** → khoanh bước 1 → **Alt+1**, Enter → Thẻ Sự Thật → **Đã xem xong** → tô 3 phần |
| 80–120 | **Bơ thi hỏng "vì bạn nhỏ dạy vậy"** | **Phát đề cho Bơ** → đọc to lời Bơ giải thích → **Bơ làm sai** → **Alt+1**, Enter → chấm nốt hai câu |
| 120–155 | **Sửa được, thi lại, lên cấp** | **Cho Bơ thi lại** → chấm → "Bơ thi đỗ rồi!", "Bơ lên cấp!" |
| 155–180 | **Radar.** Phụ huynh thấy đúng chỗ con nhầm và con đã tự sửa | **Xem tổng kết** → kéo tới "Bố mẹ sẽ thấy gì trong báo cáo". Còn giờ thì sang tab phụ huynh |

Hai câu nên nói, trùng với câu phím **Alt+1** điền sẵn:
- Lúc chấm vở: *"Bơ sai rồi, 1/4 + 1/8 = 3/8, vì mẫu số khác nhau thì phải quy đồng trước."*
- Lúc dạy lại câu Bơ làm hỏng: *"Cộng hai tử số thôi, giữ nguyên mẫu số, 1/5 + 2/5 = 3/5, vì các phần to bằng nhau."*

Chỉ có 2 phút thì bỏ hàng Bí kíp và dừng ở "Bơ cần thi lại", kể miệng phần thi lại.

## Hai phím tắt
Chỉ có tác dụng khi đang ở trong phiên trình diễn. Máy Mac dùng Option thay cho Alt. Bơ đang trả lời thì phím bị bỏ qua, chờ xong rồi bấm lại.

| Phím | Việc |
|---|---|
| **Alt+1** | Chuyển sang gõ chữ, kể cả khi máy còn đang hỏi quyền micro, và điền sẵn câu hợp với bước đang đứng. Chưa gửi: đọc lại rồi bấm Enter |
| **Alt+2** | Diễn lại từ đầu, từ bất kỳ bước nào của phiên trình diễn |

## Hỏng thì làm gì
| Dấu hiệu | Làm | Nói |
|---|---|---|
| Ồn, mic không nhận | Bấm **Alt+1** rồi Enter (hoặc bấm nút bàn phím, gõ một trong hai câu trên) | "Để rõ phần suy luận, tôi nhập bằng chữ." |
| Bơ im quá **15 giây** | Bật video backup từ đúng đoạn đang diễn | "Tôi chuyển sang bản chạy offline để tiếp tục đúng kịch bản." |
| Chậm nhịp, đã tới giây 120 mà chưa thi xong | Dừng ở "Bơ cần thi lại", sang thẳng báo cáo ở tab 2 | "Và đây là điều phụ huynh nhìn thấy." |
| Mất mạng, chưa mở được báo cáo | Sang tab 2 nếu báo cáo đang mở sẵn. Nếu không thì vào trang đầu, bấm **"Xem báo cáo mẫu"** | "Đây là báo cáo minh họa, đúng mẫu mà phụ huynh nhận." |
| Mất tiếng | Đọc phụ đề, mọi câu đều có chữ | "Phần lời vẫn hiện trên màn hình." |

## Diễn lại từ đầu
Bấm **Alt+2**. Đã sang màn tổng kết cuối buổi hay màn chọn bài thì bấm lại nút phiên trình diễn. Phiên cũ tự đóng, phiên mới mở, không cần xóa dữ liệu. Các câu Bơ làm bài không đổi giữa các lần tập; lời giải thích trích đúng điều vừa nói với Bơ.
