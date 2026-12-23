# Nhật ký Quyết định Soi lỗi & Nâng cấp `HOC-TRO-AI-PROJECT-v2.md` → `v2.1`

> **Hội đồng:** Antigravity · Claude Opus 5.5 (`low`) · Codex Luna 6 (`medium`) · OpenCode DeepSeek v4.1
> **Quy trình:** 2 vòng (Vòng 1 soi lỗi độc lập 3.749 dòng → Vòng 2 phản biện chéo & chốt phương án sửa → Áp dụng trực tiếp lên `HOC-TRO-AI-PROJECT-v2.md`).

---

## 1. Biên bản vòng soi lỗi & phản biện
- **Vòng 1 (độc lập):** [v2-audit-r1-antigravity.md](./v2-audit-r1-antigravity.md), [v2-audit-r1-claude-opus-5.5-low.md](./v2-audit-r1-claude-opus-5.5-low.md), [v2-audit-r1-codex-luna-6.md](./v2-audit-r1-codex-luna-6.md), [v2-audit-r1-opencode-deepseek-v4.1.md](./v2-audit-r1-opencode-deepseek-v4.1.md)
- **Vòng 2 (phản biện chéo):** [v2-audit-r2-brief.md](./v2-audit-r2-brief.md), [v2-audit-r2-antigravity.md](./v2-audit-r2-antigravity.md), [v2-audit-r2-claude-opus-5.5-low.md](./v2-audit-r2-claude-opus-5.5-low.md), [v2-audit-r2-codex-luna-6.md](./v2-audit-r2-codex-luna-6.md), [v2-audit-r2-opencode-deepseek-v4.1.md](./v2-audit-r2-opencode-deepseek-v4.1.md)

---

## 2. Tổng hợp 22 lỗi đồng thuận (A1–A22) & Lưu ý chống phát sinh lỗi mới

| Mã | Mục tiêu sửa | Lưu ý chống lỗi mới đã khóa từ Stage 2 |
|---|---|---|
| **A1–A3** | Hợp nhất 1 schema `Analyzer` (`analyzer-output-v1`), đồng bộ `Bơ Speaker` (`SpeakerContext`), chuẩn hóa `Quiz Phrasing` (5 enum viết hoa) & `Template Báo cáo` (`duration_minutes`, `ai_check_counts`) | Phần 2 chỉ giữ quy tắc/schema; toàn văn prompt đặt duy nhất tại Phụ lục B (Single Source of Truth) |
| **A4–A5** | Chuẩn hóa ID (`ku_ss_*`, `misc_ss_*`, `q_ss_*`, `card_ss_*`) và đồng bộ YAML Phụ lục A ↔ DDL §12.2 (`textbook_series` slug, `naive_prompt`, `not_taught_option_id`, `knowledge_cards.code`, `topics UNIQUE`) | Coi Phụ lục A là fixture chuẩn chạy được qua `audit.py` + `seed_content.py` |
| **A6–A7** | Sửa lỗi toán học (`misc_ss_cung_mau_so_sanh_mau`, bỏ tích chéo/phân số đơn vị, sửa `3/5 > 2/5`, bỏ lộ quy tắc `q_ss_vi_du_01`), xóa dòng bảng cắt ngang `\| **Chat`, sửa chính tả, gộp 1 bảng Red-team 20 ca | Ưu tiên misconception phổ biến *"cùng tử, mẫu lớn hơn thì phân số lớn hơn"* làm lỗi chính ở Khái niệm 2 |
| **A8–A9** | Sửa `math_check.py` (chuẩn hóa theo token hỗ trợ `không`, `tư`, `mốt`, `100`, không bắt *"không biết"* → 0; `5/0` → `invalid_input`; thêm `shade` & `reduce_step`/`reduce_full`) và `redact()` (chạy `DATE` có năm trước `protect_fractions()`) | `math_check` luôn chạy trên **text gốc trong RAM**; `redact()` chỉ áp cho log/LLM |
| **A10–A11** | Phòng thủ `KeyError`/`IndexError`/`UUID vs str` trong `gate_passed`, `pick_fake_fact`, `select_quiz_items`, `decide_bo_answer`; thêm nhánh `pick_fake_fact() is None → HINT_REVIEW` | Không khởi tạo sẵn `not_taught` để tránh nhiễu báo cáo — suy ra `not_taught` lúc đọc kết hợp `.get()` |
| **A12–A14** | Tách `SAFETY_PAUSED`, giới hạn tối đa 1 `PAUSED`/bé (`resume_expires_at`, kiểm tra trong transaction khi resume), cap 3 lần `silence` liên tiếp; thêm `POST /sessions/{id}/event`; `birth_year` CHECK chỉ áp cho `student`; đổi cột CSV `kid_verification_accurate_count/total` | Endpoint `/event` có whitelist chuyển trạng thái nghiêm ngặt ở server; `reports.status` có đủ vòng đời `queued → processing → ready/partial/failed` |
| **A15–A16** | Cầu dao chi phí kiểm tra **reserve động** (`cost_vnd_accum + estimated_next_call_vnd > 3.000đ`), định nghĩa tổng chi phí = `SUM(llm_usage.cost_vnd)`; HITL publish có trạng thái `audio_pending` | Không viết cứng mốc tĩnh 2.700đ |
| **A17–A22** | Gói Miễn phí sửa thành **2–3 buổi/tháng**; tách doanh thu phễu B2B2C (25 suất vs 15 consent, pilot 0đ); bỏ nhãn *"hòa vốn 33–40"* ở §5.5; chốt 1 mốc **Freeze cuối W7**; hoàn thành Consent giấy + DPIA **trước W0**; assent theo từng scope + `child_assent_revoked_at`; CSV đặt mật khẩu tách kênh; tách quyền xử lý `deletion_requests` | Viện dẫn **Luật 91/2025/QH15** & văn bản hướng dẫn ghi rõ *"cần đối chiếu văn bản gốc trước triển khai"* |

---

## 3. 5 Quyết định chốt từ Tranh luận Stage 2 (D1–D5) & 5 Lỗi bổ sung

| Chủ đề | Quyết định chốt cuối cùng cho bản `v2.1` |
|---|---|
| **D1 — Tinh gọn Phần 2 cho 1 Dev 6 tuần** | - **Bỏ Grader async LLM ở MVP** (xóa `grader_async` khỏi `llm_usage` MVP).<br>- Giữ **Analyzer async micro-batch 2 lượt/call** với **upsert đơn điệu** + **flush đồng bộ (timeout 3s) trước khi kiểm Mastery Gate**.<br>- Tách DDL §12.2 thành **Khối A — Core MVP (21 bảng tạo migration M0–M5)** và **Khối B — Schema dự phòng GĐ2–3 (5 bảng: `subjects`, `content_drafts`, `turn_evaluations`, `practice_signals`, `analytics_events` — CHƯA tạo migration ở MVP)**.<br>- MVP dùng **2 DB role** (`app_runtime`, `app_owner`), không cấp `DELETE ON users` cho `app_runtime`.<br>- SSE `/turn` chốt đúng **6 event** (`transcript`, `sentence`, `audio`, `truth_card`, `done` chứa `state/notebook/ui_hint`, `error`); `POST /quiz` trả **JSON thường**.<br>- `PATCH /memory` chỉ giữ `action=forget`; xuất CSV dùng **script CLI**; C sở hữu `audit.py` & `seed_content.py`. |
| **D2 — Payload Quiz & Snapshot bất biến** | - Trước `verify` chỉ trả `item_id, question_text, options, bo_option_id, bo_explanation`; ẩn tuyệt đối `bo_is_correct, correct_option_id, reason_code`.<br>- MVP dùng **template trích nguyên văn `evidence_quote`** (tắt LLM Quiz Phrasing mặc định).<br>- Khóa **snapshot bất biến** cả 2–3 câu lúc mở QUIZ (lưu luôn `correct_option_id`, `content_version`). `QUIZ_REPAIR` ghi `effective_from_session_id` áp cho buổi sau. |
| **D3 — Widget 1 thanh & `evidence_type`** | - Giữ Widget **1 thanh chữ nhật tối giản**.<br>- Thêm `knowledge_units.evidence_type ∈ {representation, rule, comparison}`: chỉ `representation` (Khái niệm 1, 3) được Widget nâng `taught_correct`; `rule/comparison` (Khái niệm 2) Widget chỉ minh họa (`reinforce_status='widget'`), bé phải nói/gõ câu so sánh mới nâng `taught_correct`. |
| **D4 — Xưng hô trung tính & Pilot lớp 4** | - Dùng **1 bộ stock lines trung tính duy nhất** (xưng *"Bơ"*, gọi *"bạn nhỏ"* / *"chuyên gia nhí"*, xóa đại từ giới tính khỏi 120 stock lines; không suy đoán/lưu giới tính).<br>- Pilot 2 (Pre/Post-test) **chỉ tuyển học sinh lớp 4 đã học bài Phân số trong vòng 4 tuần gần nhất**, dùng bộ đề `prepost_items` riêng khóa đáp án ngoài app. |
| **D5 — Demo 120s an toàn** | - `DEMO_MODE` dùng phiên seed sẵn (`is_demo=true`, loại khỏi báo cáo/chi phí), dừng ngay trước gate.<br>- Live 45s chạy **1 lượt ngắn → qua gate → 1 câu Quiz**, pre-render TTS kịch bản demo, có phím reset + phím chuyển text, mốc khóa **40s** chuyển video backup.<br>- Đưa **Voice Note (P1)** ra khỏi kịch bản 120s bắt buộc (20s cuối tập trung Báo cáo text P0 + mẫu CSV lớp). |
| **Bổ sung 5 lỗi Stage 2** | 1. Drain/flush pending Analyzer jobs (timeout 3s) trước Mastery Gate.<br>2. Snapshot Quiz lưu luôn `correct_option_id` & `content_version`.<br>3. Thêm `family_id` (không FK) vào `llm_usage` để giữ kiểm soát trần `36.000đ/hộ/tháng`.<br>4. Validator CI kiểm `correct_option_id` tồn tại trong `options_json`.<br>5. Tối đa 1 `PAUSED`/bé kèm `resume_expires_at` + kiểm tra cùng transaction khi resume + cap 3 lần `silence` liên tiếp. |
