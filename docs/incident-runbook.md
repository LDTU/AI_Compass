# Runbook sự cố dữ liệu

Dùng khi nghi dữ liệu của trẻ hoặc gia đình bị lộ, mất, gửi nhầm, hoặc khóa bí mật bị lộ. Tín hiệu trẻ gặp nguy hiểm thì theo [safeguarding-runbook](./safeguarding-runbook.md).

| Vai | Người | Liên hệ |
|---|---|---|
| Chỉ huy sự cố (mặc định A) | *chưa điền* | |
| Liên lạc gia đình (mặc định C) | *chưa điền* | |
| Cố vấn pháp lý/giảng viên | *chưa điền* | |

## 1 giờ đầu: chặn
1. Ghi giờ phát hiện, ai phát hiện, thấy gì. Không xóa log.
2. Chặn đường lộ:

| Lộ cái gì | Làm |
|---|---|
| `JWT_PRIVATE_KEY` | Thay khóa, khởi động lại API. Mọi người phải đăng nhập lại |
| Khóa LLM/giọng nói | Thu hồi ở trang nhà cung cấp, đặt khóa mới |
| Mật khẩu DB | Đổi mật khẩu `app_owner`, `app_runtime`; đóng cổng DB |
| `ENC_KEY` | Coi như tên thật và liên hệ đã lộ. Chưa có công cụ mã hóa lại: dừng dịch vụ, mã hóa lại bằng khóa mới trước khi mở |
| `HMAC_KEY` | Đổi khóa làm mọi tài khoản không đăng nhập được, phải tính lại `login_hmac` từ liên hệ đã giải mã |
| CSV gửi nhầm | Yêu cầu người nhận xóa và xác nhận bằng văn bản; không gửi lại cho tới khi rà xong danh sách đồng ý |

3. Nếu chưa chắc đã chặn được: tắt dịch vụ. Một buổi học bị gián đoạn nhẹ hơn dữ liệu tiếp tục lộ.

## 24 giờ: biết phạm vi
- Bao nhiêu trẻ, loại dữ liệu nào, trong khoảng thời gian nào. Log chỉ có mã phiên và mã luật nên phải tra trong DB.
- Dữ liệu **không thể** lộ vì hệ thống không lưu: audio, ảnh, vị trí. Có thể lộ: tên thật và liên hệ (đã mã hóa), biệt danh, lời thoại đã che, báo cáo, đồng ý.

## 72 giờ: báo
- Báo gia đình bị ảnh hưởng: chuyện gì, dữ liệu nào, đội đã làm gì, gia đình nên làm gì, gọi ai. Nói thẳng, không giảm nhẹ.
- Báo cơ quan chức năng theo thời hạn và mẫu trong Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP. **Đối chiếu văn bản gốc trước khi có trẻ thật**; con số 72 giờ ở đây là mục tiêu nội bộ.

## Sau đó
Viết biên bản không đổ lỗi: nguyên nhân, vì sao không phát hiện sớm hơn, thay đổi gì. Cập nhật [DPIA](./privacy-dpia.md) và thêm test chặn lỗi đó.
