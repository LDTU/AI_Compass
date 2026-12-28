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
| Khóa LLM/giọng nói, `OPENROUTER_KEY` | Thu hồi ở trang nhà cung cấp, đặt khóa mới. Xem `/admin` có chi phí lạ không |
| Mật khẩu quản trị viên | Chạy lại `scripts/create_admin.py` với cùng email để đặt mật khẩu mới. Tài khoản này thấy chi phí, tên hiển thị của người lớn, liên hệ đã che, tên lớp, số buổi học của từng bé (không có tên bé); và **khóa được tài khoản**. Đổi mật khẩu xong thì vào hai thẻ Giáo viên, Gia đình xem có ai bị khóa oan không; log ghi `account_locked` |
| Tài khoản giáo viên lạ, hoặc phụ huynh báo mất máy | Khóa ở `/admin/teachers` hoặc `/admin/families`: phiên đang mở hết hiệu lực ngay |
| Mật khẩu DB | Đổi mật khẩu `app_owner`, `app_runtime`; đóng cổng DB |
| `ENC_KEY` | Coi như tên thật và liên hệ đã lộ. Chưa có công cụ mã hóa lại: dừng dịch vụ, mã hóa lại bằng khóa mới trước khi mở |
| `HMAC_KEY` | Đổi khóa làm mọi tài khoản không đăng nhập được, phải tính lại `login_hmac` từ liên hệ đã giải mã |
| CSV gửi nhầm | Yêu cầu người nhận xóa và xác nhận bằng văn bản; không gửi lại cho tới khi rà xong danh sách đồng ý |

3. Nếu chưa chắc đã chặn được: tắt dịch vụ. Một buổi học bị gián đoạn nhẹ hơn dữ liệu tiếp tục lộ.

## 24 giờ: biết phạm vi
- Bao nhiêu trẻ, loại dữ liệu nào, trong khoảng thời gian nào. Log chỉ có mã phiên và mã luật nên phải tra trong DB.
- Dữ liệu **không thể** lộ vì hệ thống không lưu: audio, ảnh, vị trí. Có thể lộ: tên thật và liên hệ (đã mã hóa), biệt danh, lời thoại và tin nhắn đã che, điều bé kể cho Bơ, báo cáo, đồng ý.

## 72 giờ: báo
- Báo gia đình bị ảnh hưởng: chuyện gì, dữ liệu nào, đội đã làm gì, gia đình nên làm gì, gọi ai. Nói thẳng, không giảm nhẹ.
- Báo cơ quan chức năng theo thời hạn và mẫu trong Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP. **Đối chiếu văn bản gốc trước khi có trẻ thật**; con số 72 giờ ở đây là mục tiêu nội bộ.

## Sau đó
Viết biên bản không đổ lỗi: nguyên nhân, vì sao không phát hiện sớm hơn, thay đổi gì. Cập nhật [DPIA](./privacy-dpia.md) và thêm test chặn lỗi đó.

## Sao lưu và khôi phục
Sao lưu mỗi ngày, chạy ở thư mục gốc của dự án:

```bash
docker compose exec -T db pg_dump -U postgres -Fc hoctroai > hoctroai-$(date +%F).dump
```

Bản sao chứa lời thoại và liên hệ của gia đình: để ở nơi mã hóa, chỉ người vận hành đọc được, **xóa sau 7 ngày** để yêu cầu xóa dữ liệu của phụ huynh có hiệu lực cả với bản sao. File `.env` (có `ENC_KEY`) cất riêng, không để chung với bản sao; mất `ENC_KEY` thì tên thật và liên hệ không giải mã được nữa.

Khôi phục (ghi đè dữ liệu đang có):

```bash
docker compose stop api
```

```bash
docker compose exec -T db pg_restore -U postgres -d hoctroai --clean --if-exists < hoctroai-2027-01-15.dump
```

```bash
docker compose start api
```

Khôi phục xong, chạy lại `process_deletions.py --apply`: bản sao có thể còn hồ sơ đã được xóa sau thời điểm sao lưu. Yêu cầu xóa gửi sau thời điểm đó cũng mất theo, phải tra trong email hoặc sổ theo dõi.
