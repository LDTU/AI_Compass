# Runbook demo 120 giây

Kịch bản đầy đủ: §21 của [plan](./HOC-TRO-AI-PROJECT-v2.3.md). Trang này là tờ giấy cầm tay.

## Trước giờ diễn
- [ ] `.env`: `DEMO_MODE=true`. Build lại web để nút phiên trình diễn hiện ra (`docker compose up --build`).
- [ ] Tạo sẵn 1 tài khoản phụ huynh, 1 hồ sơ bé với tên hư cấu, đồng ý đủ `app_use` và `voice_stt`. Chỉ dùng hồ sơ này để trình diễn: mỗi lần bấm, ký ức của Bơ về bài So sánh phân số bị đặt lại từ đầu.
- [ ] Học trọn một buổi thường để có báo cáo thật cho phần cuối. Phiên trình diễn không sinh báo cáo và không vào CSV, nên tập bao nhiêu lần thì báo cáo này vẫn nằm trên cùng.
- [ ] Mở sẵn hai tab: tab 1 là hồ sơ bé ở màn chọn bài, tab 2 đăng nhập phụ huynh và để ở đúng báo cáo đó. Mỗi tab đăng nhập riêng; hồ sơ bé hết giờ sau 3 tiếng nên đưa máy cho bé sát giờ diễn.
- [ ] Mở trang đầu một lần khi còn mạng, để lúc mất mạng vẫn xem được báo cáo mẫu.
- [ ] Xuất sẵn ảnh CSV ẩn danh.
- [ ] Hai video nằm trên máy, mở được khi rút mạng: video chính 55 giây, video backup **30 giây**.
- [ ] Thử mic, loa, mạng tại chỗ, cho phép micro sẵn. Thử hai phím tắt trên đúng máy sẽ diễn. Tắt thông báo. Cắm sạc.
- [ ] Mỗi thành viên bấm giờ đủ 3 lượt.

## Nhịp
| Giây | Việc | Thao tác |
|---|---|---|
| 0–55 | Video chính | Phát từ máy |
| 55–100 | Live | Hồ sơ bé → **"Phiên trình diễn: vào thẳng phần Bắt lỗi"** → nói vì sao Bơ sai → Thẻ Sự Thật → tô hình hoặc nói lại → 1 câu Bơ làm bài |
| 100–120 | Báo cáo + CSV | Mở báo cáo của buổi đã học sẵn, ảnh CSV |

Câu nên nói ở phần live: *"Bơ sai rồi, 1/3 bé hơn 1/2, vì chia 3 phần thì mỗi phần nhỏ hơn."*

## Hai phím tắt
Chỉ có tác dụng khi đang ở trong phiên trình diễn. Máy Mac dùng Option thay cho Alt. Bơ đang trả lời thì phím bị bỏ qua, chờ xong rồi bấm lại.

| Phím | Việc |
|---|---|
| **Alt+1** | Ở phần Bắt lỗi, kể cả khi máy còn đang hỏi quyền micro: chuyển sang gõ chữ và điền sẵn câu trên. Chưa gửi: đọc lại rồi bấm Enter |
| **Alt+2** | Diễn lại từ đầu, từ bất kỳ bước nào của phiên trình diễn |

## Hỏng thì làm gì
| Dấu hiệu | Làm | Nói |
|---|---|---|
| Ồn, mic không nhận | Bấm **Alt+1** rồi Enter (hoặc bấm nút bàn phím, gõ câu trên) | "Để rõ phần suy luận, tôi nhập bằng chữ." |
| **15 giây** đầu phần live mà Bơ chưa trả lời | Bật video backup 30 giây (15 + 30 = đủ 45 giây) | "Tôi chuyển sang bản chạy offline để tiếp tục đúng kịch bản." |
| Live chạy nhưng chậm, đã tới giây 40 | Dừng, sang thẳng báo cáo | "Và đây là điều phụ huynh nhìn thấy." |
| Mất mạng, chưa mở được báo cáo | Sang tab 2 nếu báo cáo đang mở sẵn. Nếu không thì vào trang đầu, bấm **"Xem báo cáo mẫu"** | "Đây là báo cáo minh họa, đúng mẫu mà phụ huynh nhận." |
| Mất tiếng | Đọc phụ đề, mọi câu đều có chữ | "Phần lời vẫn hiện trên màn hình." |

## Diễn lại từ đầu
Bấm **Alt+2**. Đã sang màn tổng kết cuối buổi hay màn chọn bài thì bấm lại nút phiên trình diễn. Phiên cũ tự đóng, phiên mới mở, không cần xóa dữ liệu. Các câu Bơ làm bài không đổi giữa các lần tập; lời giải thích trích đúng điều vừa nói với Bơ.
