# Quy ước khi sửa code

`docs/HOC-TRO-AI-PROJECT-v2.3.md` là nguồn sự thật. Code và plan lệch nhau thì sửa cho khớp trong cùng thay đổi, đừng để lệch.

## Không được phá
- Toán do code quyết định (`api/app/engine/math_check.py`, `quiz_engine.py`). LLM chỉ diễn đạt và phân loại; nó không chọn đáp án, không mở gate, không viết báo cáo.
- `safety_guard.redact` chạy trước mọi lời gọi LLM và trước khi ghi `masked_text`. Tên thật, audio, token và `masked_text` không vào log.
- Mọi câu Bơ nói sai đều kết thúc bằng Thẻ Sự Thật, kể cả khi bé bỏ qua, thoát ngang hay phiên chạm trần.
- `gate_passed`, `select_quiz_items`, `decide_bo_answer` không nhận `kid_verification_signal`.
- `abuse_signal` không bao giờ tới phụ huynh, báo cáo hay CSV.
- Phía bé: không màu đỏ, không dấu ✗, không chữ "sai rồi" hướng vào bé. Bơ là người sai.
- `correct_option_id` chỉ rời server sau khi thẻ của câu đó đã hiện hoặc câu đã khép.

## Quy trình
- DDL (§12) và prompt (Phụ lục B) sửa **trong plan**, rồi chạy `uv run python ../scripts/check_plan_sync.py --write` từ `api/`.
- File plan dùng CRLF; giữ nguyên.
- Sửa nội dung trong `content/` thì tăng `content_version`; chỉ giáo viên cố vấn được đổi `teacher_approved`.
- `content/tai-len/` là bài của từng giáo viên, do `scripts/publish_lessons.py` ghi; không sửa tay, không đưa lên git. Chỉ giáo viên bấm duyệt mới phát hành được; API không ghi vào kho.
- Chữ hiển thị nằm trong `web/copy/`, màu và cỡ chữ trong `web/design/tokens.css`. Không viết cứng ở component; ESLint chặn chữ tiếng Việt ngoài `web/copy/`.
- `/learn` và `/pick` có trần 200 KB JS (gzip), hiện sát trần; `npm run build` báo lỗi khi vượt. `lib/schemas.ts` dùng `zod/mini`; hộp thoại tải khi mở.
- Đổi giao diện phía bé: chạy `npx playwright test`; ảnh chuẩn cập nhật bằng `--update-snapshots` sau khi đã nhìn ảnh mới.
- `@playwright/test` ghim đúng phiên bản vì ảnh chuẩn phụ thuộc trình duyệt.

Lệnh chạy và kiểm tra: xem `README.md`.
