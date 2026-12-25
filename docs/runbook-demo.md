# Runbook demo 120 giây

Kịch bản đầy đủ: §21 của [plan](./HOC-TRO-AI-PROJECT-v2.3.md). Trang này là tờ giấy cầm tay.

## Trước giờ diễn
- [ ] `.env`: `DEMO_MODE=true`. Build lại web để nút phiên trình diễn hiện ra (`docker compose up --build`).
- [ ] Tạo sẵn 1 tài khoản phụ huynh, 1 hồ sơ bé với tên hư cấu, đồng ý đủ `app_use` và `voice_stt`. Chỉ dùng hồ sơ này để trình diễn: mỗi lần bấm, ký ức của Bơ về bài So sánh phân số bị đặt lại từ đầu.
- [ ] Học trọn một buổi thường để có báo cáo thật cho phần cuối. Phiên trình diễn không sinh báo cáo và không vào CSV, nên tập bao nhiêu lần thì báo cáo này vẫn nằm trên cùng.
- [ ] Xuất sẵn ảnh CSV ẩn danh.
- [ ] Hai video nằm trên máy, mở được khi rút mạng: video chính 55 giây, video backup **30 giây**.
- [ ] Thử mic, loa, mạng tại chỗ. Tắt thông báo. Cắm sạc.
- [ ] Mỗi thành viên bấm giờ đủ 3 lượt.

## Nhịp
| Giây | Việc | Thao tác |
|---|---|---|
| 0–55 | Video chính | Phát từ máy |
| 55–100 | Live | Hồ sơ bé → **"Phiên trình diễn: vào thẳng phần Bắt lỗi"** → nói vì sao Bơ sai → Thẻ Sự Thật → tô hình hoặc nói lại → 1 câu Bơ làm bài |
| 100–120 | Báo cáo + CSV | Mở báo cáo của buổi đã học sẵn, ảnh CSV |

Câu nên nói ở phần live: *"Bơ sai rồi, 1/3 bé hơn 1/2, vì chia 3 phần thì mỗi phần nhỏ hơn."*

## Hỏng thì làm gì
| Dấu hiệu | Làm | Nói |
|---|---|---|
| Ồn, mic không nhận | Bấm nút bàn phím, gõ câu trên | "Để rõ phần suy luận, tôi nhập bằng chữ." |
| **15 giây** đầu phần live mà Bơ chưa trả lời | Bật video backup 30 giây (15 + 30 = đủ 45 giây) | "Tôi chuyển sang bản chạy offline để tiếp tục đúng kịch bản." |
| Live chạy nhưng chậm, đã tới giây 40 | Dừng, sang thẳng báo cáo | "Và đây là điều phụ huynh nhìn thấy." |
| Mất tiếng | Đọc phụ đề, mọi câu đều có chữ | "Phần lời vẫn hiện trên màn hình." |

## Diễn lại từ đầu
Bấm lại nút phiên trình diễn: phiên cũ tự đóng, phiên mới mở. Không cần xóa dữ liệu. Các câu Bơ làm bài không đổi giữa các lần tập; lời giải thích trích đúng điều vừa nói với Bơ.
