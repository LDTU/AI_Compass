# Đánh giá tác động xử lý dữ liệu cá nhân (DPIA rút gọn)

> **Bản nháp do đội kỹ thuật viết, không phải ý kiến pháp lý.** Phải đối chiếu văn bản gốc và có cố vấn ký trước khi tiếp xúc trẻ thật. Phiên bản điều khoản đang dùng: `privacy-2027-02` (thêm trò chuyện với Bơ, trí nhớ của Bơ, nói rõ dịch vụ AI ở nước ngoài).

| Mục | Nội dung |
|---|---|
| Bên kiểm soát dữ liệu | *Chưa điền: cá nhân hay pháp nhân nào chịu trách nhiệm* |
| Đầu mối cho gia đình | *Chưa điền* |
| Ai bị ảnh hưởng | Trẻ 9–11 tuổi, phụ huynh, giáo viên champion |
| Mục đích | Cho bé luyện Toán bằng cách dạy lại, ôn bài và tập nêu lý do bằng cách trò chuyện với Bơ; cho phụ huynh và giáo viên thấy tín hiệu luyện tập |
| Căn cứ | Đồng ý của phụ huynh **và** của bé (từ 7 tuổi), riêng cho từng mục đích, rút được bất cứ lúc nào |

## Dữ liệu nào, giữ bao lâu

| Dữ liệu | Vì sao cần | Lưu thế nào | Giữ bao lâu | Ra khỏi hệ thống? |
|---|---|---|---|---|
| Tên thật của bé (không bắt buộc) | Để bộ lọc nhận ra và che | Mã hóa AES-256-GCM | Tới khi xóa tài khoản | Không |
| Email/SĐT phụ huynh, giáo viên | Đăng nhập | Mã hóa; tra cứu bằng HMAC | Tới khi xóa tài khoản | Không. Quản trị viên chỉ thấy bản đã che (`ho***@example.com`) cạnh tên hiển thị của người lớn; không thấy biệt danh của bé |
| Biệt danh, năm sinh | Gọi bé; biết có cần bé tự đồng ý | Bản rõ | Tới khi xóa | Biệt danh gửi cho LLM. Giọng Bơ đọc ngay trên máy chủ. Bố mẹ cho con vào lớp thì giáo viên của lớp thấy biệt danh và ngày vào lớp |
| Giọng nói | Chuyển thành chữ | **Không lưu**, chỉ ở RAM vài giây | — | Không. Nghe ngay trên máy chủ (`VOICE_PROVIDER=local`), chỉ khi có `voice_stt` |
| Lời bé (đã che thông tin riêng) | Bơ trả lời, trích trong Não của Bơ và báo cáo của phụ huynh (kể cả câu dạy sai mà code tự kiểm được; giáo viên không bao giờ thấy) | Bản rõ trong DB | 12 tháng, hoặc kết thúc pilot + 3 tháng nếu sớm hơn; buổi có tín hiệu nguy cấp thì giữ tới khi người phụ trách đóng mục | LLM |
| Tin nhắn với Bơ (đã che thông tin riêng) | Bơ trả lời đúng mạch chuyện | Bản rõ trong DB | 12 tháng; tin có tín hiệu nguy cấp thì giữ tới khi người phụ trách đóng mục | LLM: lời của lượt đó và tối đa 6 câu trong 1 giờ trước. Phụ huynh, giáo viên, quản trị viên không đọc được trong ứng dụng |
| Trí nhớ của Bơ: câu ngắn về phần bài bé đã dạy và **điều bé tự kể** (đã che), kèm vector, ngày học, ngày ôn | Để bé kiểm tra bài cũ của Bơ | Bản rõ trong DB; vector tính ngay trên máy chủ | Tới khi bé gạch hoặc xóa hồ sơ; mỗi bé tối đa 300 điều tự kể | LLM: 5 ghi chú gần nhất với câu bé nói |
| Sao và đồ của Bơ | Bé thấy Bơ lớn lên nhờ mình | Bản rõ: mã phần bài đã học, món đồ đã đổi; không có lời bé | Tới khi xóa hồ sơ | Không. Không vào báo cáo hay CSV |
| Tín hiệu luyện tập, báo cáo | Cho phụ huynh, giáo viên | Bản rõ | Tới khi xóa | CSV, trang lớp (tiến độ từng bài của em có đồng ý) và radar cho đúng giáo viên được đồng ý; rời lớp là hết; radar chỉ có số đếm, nhóm dưới 3 em thì giấu |
| Tài liệu PDF giáo viên tải lên, bản nháp bài học | Soạn bài cho lớp | Bản rõ trong DB; chỉ người tải mở được | File gốc 30 ngày; bản nháp tới khi giáo viên xóa | Các trang được chọn gửi cho LLM soạn bài và LLM đọc soát. SĐT, email trong phần chữ được che; **ảnh trang thì không che được** |
| Báo lỗi của giáo viên ở bài AI soạn (loại lỗi, lời ghi, bản chụp phần bị báo) | Sửa phần soạn bài | Bản rõ trong DB; chỉ đội đọc được bằng role quản trị | Tới khi giáo viên xóa tài khoản | Không gửi ra ngoài. Màn hình nhắc không ghi tên học sinh |
| Sự kiện an toàn | Bảo vệ trẻ | Chỉ mã luật | Tới khi xóa | Không |

Không thu ảnh, vị trí, danh bạ, định danh quảng cáo. Không có SDK phân tích bên thứ ba.

## Bên nhận dữ liệu

| Bên | Nhận gì | Cần xác nhận trước khi dùng |
|---|---|---|
| Nhà cung cấp LLM khác, nếu đổi `LLM_PROVIDER` (Anthropic; đã thử bằng câu mẫu: Agnes AI) | Biệt danh, lời bé đã che, tên bài | Điều khoản về **sản phẩm cho trẻ em**, thời gian lưu, có dùng để huấn luyện không, nơi xử lý. Đây là chuyển dữ liệu ra nước ngoài |
| OpenRouter, rồi nơi chạy model DeepSeek do OpenRouter chọn (`LLM_PROVIDER=openrouter`: buổi học, trò chuyện, soạn và soát bài) | Biệt danh, lời bé đã che, tên bài, 5 ghi chú của Bơ; các trang tài liệu giáo viên chọn | Như trên. **Ở nước ngoài, và nơi chạy có thể đổi theo từng lượt.** Code đã đặt `data_collection: deny` để loại nơi giữ lại dữ liệu; đây là cam kết của họ, chưa phải hợp đồng với mình. Phải đọc điều khoản về trẻ em của cả hai |
| Nhà cung cấp LLM soạn bài và đọc soát | Chữ và ảnh của các trang giáo viên chọn. Không có dữ liệu của bé | Quyền gửi tài liệu có bản quyền; thời gian lưu; có dùng để huấn luyện không |
| Nhà cung cấp giọng nói (hiện không có; nghe và nói đều chạy trên máy chủ của mình) | Nếu sau này chọn bên ngoài: đoạn ghi âm, lời Bơ | Như trên; thêm: có lưu giọng trẻ không. Phải sửa chữ xin đồng ý và tăng `POLICY_VERSION` trước khi bật |
| Máy chủ/DB (chưa chọn) | Toàn bộ dữ liệu ở bảng trên | Nơi đặt, mã hóa đĩa, ai có quyền vào |
| Giáo viên champion | CSV theo biệt danh, ZIP có mật khẩu | Cam kết không chuyển tiếp |

## Rủi ro và cách giảm

| Rủi ro | Mức | Đã làm trong code | Còn hở |
|---|---|---|---|
| Bé nói ra thông tin riêng | Cao | Bộ lọc chạy trước LLM và trước khi ghi DB; lượt có thông tin riêng không gửi đi đâu | Bộ lọc là luật, không bắt được hết. **Bộ lọc chạy sau khi chuyển giọng thành chữ**, nên chọn nhà cung cấp giọng nói bên ngoài thì họ nghe được nguyên văn |
| Lộ cơ sở dữ liệu | Cao | Tên và liên hệ mã hóa; tiến trình API không có quyền xóa người dùng hay sửa nội dung | Biệt danh và lời bé là bản rõ; dựa vào mã hóa đĩa của nơi đặt máy chủ |
| Phụ huynh gây hại đọc được lời bé kể | Cao | `abuse_signal` không vào báo cáo, CSV | Cần người thật xem hàng đợi ([safeguarding-runbook](./safeguarding-runbook.md)) |
| CSV gửi nhầm | Trung bình | Chỉ gồm bé có đồng ý cho đúng giáo viên; nhóm dưới 3 em bị ẩn số | Người gửi vẫn có thể nhầm |
| Người lạ tự nhận là giáo viên rồi gửi mã lớp cho gia đình | Trung bình | Phụ huynh thấy tên lớp và giáo viên trước khi bấm, kèm lời nhắc chỉ nhận mã từ chính giáo viên của con; vào lớp chỉ lộ biệt danh; tiến độ cần cả bố mẹ và con đồng ý; giới hạn số lần tra mã; rời lớp bất cứ lúc nào | Quản trị viên khóa được tài khoản lạ, nhưng **ứng dụng không xác minh danh tính giáo viên.** Bài do người đó tự soạn sẽ hiện cho bé trong lớp mà không qua giáo viên cố vấn. Phải có cách xác minh trước khi mở rộng ngoài pilot |
| Giáo viên tải nhầm tài liệu có thông tin học sinh (bảng điểm, danh sách lớp) | Trung bình | Màn tải lên nhắc không dùng file có thông tin học sinh; che SĐT, email; file tự xóa sau 30 ngày | Tên học sinh trong tài liệu không tự nhận ra được |
| Bé kể chuyện riêng trong lúc trò chuyện tự do | Cao | Như trên; điều có thông tin riêng không vào trí nhớ của Bơ; Bơ không hỏi chuyện riêng (câu của LLM hỏi thì bị thay); bé tự gạch được điều đã kể | Chuyện gia đình không có tên, số hay địa chỉ thì bộ lọc không nhận ra, có thể được ghi và gửi đi |
| Bé kể cho Bơ một điều sai rồi tin là đúng | Trung bình | Phép toán sai thì code không cho ghi; điều khác hiện nhãn "Chưa ai kiểm lại" | Kiến thức ngoài Toán không kiểm được bằng code |
| Bé tin điều Bơ nói sai | Trung bình | Báo trước, chỉ câu đã duyệt, luôn kết thúc bằng Thẻ Sự Thật | Cần quan sát ở pilot |
| Dữ liệu dùng để xếp loại bé | Trung bình | Không có điểm số; báo cáo ghi rõ là tín hiệu của một buổi | Phụ thuộc cách giáo viên dùng |
| Máy dùng chung trong nhà | Thấp | Hồ sơ bé 3 giờ, PIN tùy chọn, không lưu dữ liệu API trên máy. Phụ huynh chọn nhớ máy (30 ngày) thì sau khi đưa máy cho con chỉ còn thẻ mở hồ sơ bé, phần của phụ huynh cần mật khẩu; đăng xuất là quên. Bỏ chọn thì đóng tab là hết phiên | — |

## Quyền của gia đình
Xem, tắt từng mục, xóa toàn bộ ngay trong mục "Dữ liệu của con". Yêu cầu xóa được thực hiện trong 7 ngày bằng `scripts/process_deletions.py`. Bé muốn dừng thì bố mẹ tắt trong cùng trang đó. API đã phân biệt được bé tự rút (`revoked_by: child_assent`), nhưng **chưa có nút riêng cho bé** trên giao diện.

## Phải xong trước khi có trẻ thật
- [ ] Điền bên kiểm soát dữ liệu và đầu mối.
- [ ] Đối chiếu bản gốc: Luật 91/2025/QH15, NĐ 356/2025, NĐ 330/2026, Luật AI 134/2025/QH15, Luật Trẻ em 102/2016/QH13 và NĐ 56/2017 (plan §15.1).
- [ ] Hỏi cố vấn: có phải nộp hồ sơ đánh giá tác động, hồ sơ chuyển dữ liệu ra nước ngoài không; sản phẩm có thuộc nhóm AI rủi ro cao trong giáo dục không.
- [ ] Lưu điều khoản của từng nhà cung cấp vào `docs/`.
- [ ] Voice Spike và Wizard-of-Oz: phiếu đồng ý giấy riêng (`research_voice_spike`, `wizard_of_oz`), xóa mẫu sau khi chốt cổng.

Phụ huynh muốn xóa tài khoản: xóa hết hồ sơ con trong ứng dụng trước, sau đó người vận hành chạy `process_deletions.py --account <email hoặc SĐT> --apply`.

| Người viết | Người duyệt | Ngày |
|---|---|---|
| | | |
