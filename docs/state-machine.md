# Sơ đồ trạng thái của một buổi học

Bản rút gọn của §11.1 và §11.4.6 trong [plan](./HOC-TRO-AI-PROJECT-v2.3.md). Code: `api/app/engine/turn_engine.py`.

```mermaid
stateDiagram-v2
  [*] --> WARMUP
  WARMUP --> TEACHING: xem Bí kíp xong, hoặc lượt đầu của bé
  TEACHING --> RULE_REVIEW: dạy sai lần 2 · chọn xong · vừa sửa được
  TEACHING --> TWO_CHOICES: dạy sai lần 3
  TWO_CHOICES --> RULE_REVIEW: chọn cách nào cũng xem lại thẻ
  RULE_REVIEW --> TEACHING: close_rule
  TEACHING --> CHALLENGE_ACTIVE: dạy đúng ≥ 2/3 KU lõi trong buổi này, tự giảng ≥ 1 KU
  TEACHING --> HINT_REVIEW: hết 7 lượt, start_exam khi chưa đủ, hoặc không có câu sai phù hợp
  CHALLENGE_ACTIVE --> TRUTH_CARD: bắt được lỗi, hoặc hết 2 lượt
  TRUTH_CARD --> REINFORCE: ack_truth_card
  REINFORCE --> QUIZ: nói lại đạt · tô hình đúng · bỏ qua · hết 2 lần
  HINT_REVIEW --> QUIZ: close_hint
  QUIZ --> SUMMARY: hết câu
  SUMMARY --> QUIZ: retake, một vòng mỗi buổi
  SUMMARY --> [*]: báo cáo
```

`RULE_REVIEW` và `TWO_CHOICES` là bước nhỏ bên trong pha `TEACHING`. Đang ở `RULE_REVIEW` mà đã đủ hoặc hết lượt thì `close_rule` đi thẳng sang `CHALLENGE`.

**Thang cứu trợ (§11.4.7)**, chỉ khi code chắc chắn là bé dạy sai:

| Lần dạy sai cùng một phần | Bơ làm gì |
|---:|---|
| 1 | Làm thử theo lời bé, ra kết quả lạ. Ở nguyên `TEACHING` |
| 2 | Rủ xem thẻ cùng (`RULE_REVIEW`), rồi hỏi lại |
| 3 | Đưa hai cách để chọn (`TWO_CHOICES`), radar của phụ huynh ghi "Nên học cùng con phần này" |

Trong Quiz, mỗi câu đi như sau:

```mermaid
stateDiagram-v2
  [*] --> QUIZ_VERIFY: Bơ đã chọn đáp án
  QUIZ_VERIFY --> KhepCau: Bơ đúng, bé bấm "đúng"
  QUIZ_VERIFY --> QUIZ_CARD: Bơ sai mà bé bấm "đúng" · Bơ đúng mà bé bấm "sai" · bé bấm "chưa chắc"
  QUIZ_VERIFY --> QUIZ_REPAIR: Bơ sai và bé bấm "sai" · Bơ chưa được dạy
  QUIZ_REPAIR --> QUIZ_CARD: lần đầu, đạt hay chưa đều xem thẻ
  QUIZ_CARD --> QUIZ_REPAIR: bé chưa nói lại đạt
  QUIZ_CARD --> KhepCau: đã nói lại đạt, hoặc chỉ xem để đối chiếu
  QUIZ_REPAIR --> KhepCau: đạt, bỏ qua, hoặc hết 2 lần (thẻ đã hiện)
  KhepCau --> [*]: câu kế, hoặc SUMMARY
```

Từ mọi trạng thái đang mở:

| Khi nào | Đi đâu |
|---|---|
| Bé bấm Nghỉ, đóng tab, hoặc im lặng 3 lượt liền | `PAUSED`, quay lại trong 24 giờ là tiếp đúng chỗ. Nghỉ lúc Bơ đang nói sai (ở Bắt lỗi, ở phép tính Bơ làm thử, hoặc ở câu quiz) thì Thẻ Sự Thật hiện trước |
| Tín hiệu an toàn mức L3 | `SAFETY_PAUSED`, kết thúc buổi, không tiếp tục được |
| 30 lượt hoặc 12 phút | Pha kế tiếp, luôn qua Thẻ Sự Thật nếu Bơ còn câu sai chưa đính chính |
| Chi phí sắp vượt 3.000đ | Giữ nguyên pha, chỉ còn câu soạn sẵn và kiểm toán bằng code |
| Client biến mất 2 giờ, hoặc quá hạn `PAUSED` | `ABORTED`, báo cáo `partial` |

Hai điều không bao giờ xảy ra: phiên bị treo chờ LLM (hết giờ thì coi là `unclear`), và một câu sai của Bơ khép lại mà bé chưa thấy Thẻ Sự Thật.
