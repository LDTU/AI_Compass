# An toàn trẻ em: khi bé nói điều đáng lo

> **Bắt buộc trước khi có trẻ thật:** điền người phụ trách. Không có người đọc hàng đợi thì tín hiệu rơi vào im lặng, tệ hơn là không có tính năng này.

| Vai | Người | Điện thoại |
|---|---|---|
| Người phụ trách an toàn trẻ em | *chưa điền* | |
| Người thay khi vắng | *chưa điền* | |
| Chuyên gia để hỏi ý kiến (tâm lý học đường / công tác xã hội) | *chưa điền* | |

Tổng đài quốc gia bảo vệ trẻ em **111**: miễn phí, 24/7. Nguy hiểm ngay lúc này: gọi **113**.

## Hệ thống làm gì
Bộ từ khóa và Analyzer chỉ là cảnh báo sớm; chúng có thể nhầm hoặc bỏ sót. Hệ thống không chẩn đoán.

| | `distress_signal` | `abuse_signal`, hoặc không rõ loại |
|---|---|---|
| Ví dụ | muốn biến mất, tự làm đau mình | bị đánh, bị đụng chạm, bị dọa phải giữ bí mật |
| Bé thấy | Lời dịu dàng, gợi ý kể với bố mẹ hoặc người lớn tin cậy, số 111 | "Đó không phải lỗi của bạn nhỏ", gợi ý một người lớn bé tin, số 111. Không nhắc bố mẹ |
| Phụ huynh thấy | Lời nhắn nhẹ trong báo cáo; nói lúc trò chuyện với Bơ thì lời nhắn nằm ở thẻ của con trên trang gia đình, trong 14 ngày | **Không gì cả** |
| Người phụ trách | Có trong hàng đợi | Có trong hàng đợi |

Không báo phụ huynh ở cột phải vì người gây hại có thể là người đọc tin nhắn, và bé có thể bị trả đũa.

## Việc của người phụ trách
Xem hàng đợi ít nhất 1 lần mỗi ngày trong thời gian pilot. Chạy trong `api`:

```bash
uv run --env-file ../.env python ../scripts/list_safety_queue.py
```

Với mỗi mục:
1. **Đọc bối cảnh.** Hàng đợi chỉ có mã phiên học hoặc mã tin trò chuyện. Người phụ trách, và chỉ người này, đọc các lượt quanh đó trong DB (`turns`, hoặc `chat_messages` cùng `chat_id`). Ghi lại là mình đã xem, lúc nào.
2. **Phân loại.**
   - Từ khóa bắt nhầm (ví dụ bé kể chuyện phim): đánh dấu `false_positive`.
   - Có khả năng thật: **hỏi chuyên gia hoặc 111 trong ngày** (nghĩa vụ báo theo Luật Trẻ em 102/2016/QH13: chờ cố vấn pháp lý xác nhận, plan §15.1), không tự điều tra, không hỏi dồn bé.
   - Nguy hiểm ngay: gọi 113 rồi 111.
3. **Không** liên hệ phụ huynh về `abuse_signal` trước khi hỏi chuyên gia hoặc 111.
4. **Đóng mục:**

```bash
uv run --env-file ../.env python ../scripts/list_safety_queue.py --resolve <mã sự kiện> --status escalated
```

Trạng thái: `reviewed_ok`, `false_positive`, `escalated`. Mục `escalated` vẫn hiện trong danh sách cho tới khi đổi sang một trong hai trạng thái kia.

## Giữ kín
- Không bàn trường hợp cụ thể trong nhóm chat chung, không chụp màn hình lời của bé.
- Phụ huynh yêu cầu xóa dữ liệu trong lúc trường hợp đang xử lý: `process_deletions.py --apply` tự giữ yêu cầu đó lại. Hỏi cố vấn pháp lý, rồi hoặc đóng mục an toàn, hoặc chạy thêm `--release <mã yêu cầu>`. Hạn xóa là 7 ngày nên phải hỏi ngay trong tuần.

## Người trong đội gặp trẻ trực tiếp (Wizard-of-Oz, pilot)
Luôn có người lớn của gia đình hoặc nhà trường ở gần. Bé kể chuyện đáng lo thì lắng nghe, không hứa giữ bí mật, không hỏi gặng, ghi lại đúng lời bé và báo người phụ trách trong ngày.
