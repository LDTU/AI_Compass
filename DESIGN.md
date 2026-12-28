# Ngôn ngữ thiết kế của Học Trò AI

> Web học phân số cho học sinh lớp 4 (9 đến 11 tuổi). Bé dạy Bơ, một quả bơ học trò, rồi bắt lỗi khi Bơ nói sai. Bố mẹ và giáo viên dùng các màn riêng, yên hơn.

Tài liệu này tóm tắt những gì **đang có trong code**, trích ngày 23/12/2026 từ `web/` và app chạy thật (14 màn, 390 px và 1280 px), sửa theo code ngày 24/12/2026. Thứ tự khi có mâu thuẫn: `docs/HOC-TRO-AI-PROJECT-v2.3.md` §14.6 đến §14.9 quyết định luật, `web/design/tokens.css` quyết định giá trị, tệp này để tra nhanh. Cột "Dùng" là số lần xuất hiện trong `app/` và `components/` lúc trích.

## 1. Visual Theme

**Tuyên ngôn:** ấm áp, rõ ràng, *quyển vở ô ly*.

**Tính cách:** Màn của bé là một trang vở toán: giấy kẻ ô, nét mực đậm, phân số viết chồng như trong sách. Bơ là chỗ duy nhất được phép ngộ nghĩnh; mọi thứ quanh Bơ gọn và yên để bé nghe và nghĩ. Màn người lớn giữ cùng chữ và màu nhưng bỏ ô ly, vì ở đó cần đọc.

**Điểm tựa:** vở ô ly 4 ô một dòng kẻ đậm, phân số chồng của SGK Toán 4, hình vẽ phẳng nét dày.

**Mỗi giọng nói một màu:**

| Ai đang nói | Màu | Hình thức |
|---|---|---|
| Bơ | Xanh lá `bo` | Bong bóng bo tròn, có đuôi chỉ về Bơ |
| Sách (Thẻ Sự Thật) | Chàm `truth` | Khung trắng viền 3 px, không bong bóng |
| Chế độ thám tử, Góc AI | Tím `detective` | Cả màn chuyển nền tím nhạt |
| Bé | Trắng, viền `line` | Bong bóng căn phải |

## 2. Color Palette

### Nền và chữ
| Token | Giá trị | Dùng | Vai trò |
|---|---|---:|---|
| `bg` | `#fff8ec` | 4 | Nền trang, chân màn |
| `paper` | `#fffdf7` | 9 | Nền giấy ô ly, nút phụ, hộp thoại |
| `white` | `#ffffff` | 27 | Mặt thẻ, ô nhập, ô phân số chưa tô |
| `ink` | `#2b2a33` | 22 | Chữ chính, viền của vật chính |
| `ink-soft` | `#5b5a66` | 19 | Chữ phụ, nút chữ |
| `line` | `#d8cfbd` | 14 | Kẻ ngăn trang trí. Tương phản 1,46:1, không được mang thông tin |
| `line-strong` | `#8a8172` | 5 | Viền của thứ bấm được, 3,64:1 |

### Bơ và hai giọng còn lại
| Token | Giá trị | Dùng | Vai trò |
|---|---|---:|---|
| `bo-100` | `#e3f4d3` | 7 | Bong bóng lời Bơ, dòng Bơ chọn |
| `bo-600` | `#2f7d32` | 13 | Nút chính, phần bé tô |
| `seed-600` | `#8a5a2b` | 6 | Tiến trình buổi học, bóng đèn gợi ý, vòng đếm giờ thu âm |
| `truth-50` | `#eef0ff` | 1 | Nền thông báo thường |
| `truth-600` | `#3949ab` | 6 | Thẻ Sự Thật, viền focus, nút gọi 111 |
| `truth-700` | `#2c3a8f` | 1 | Câu quy tắc trên thẻ |
| `detective-50` | `#f1eafd` | 4 | Nền màn thử thách |
| `detective-600` | `#6a3fc0` | 6 | Nút "Bơ làm sai", chữ mời thám tử |

### Trạng thái
| Vai trò | Chữ | Nền | Ghi chú |
|---|---|---|---|
| Chưa học | `todo` `#4b5563` | `todo-bg` `#f1f1f4` | Kèm vòng tròn rỗng |
| Đang mờ | `fuzzy` `#6b4a00` | `fuzzy-bg` `#ffe9ad` | Kèm vòng tròn nửa |
| Bơ đã hiểu, đáp án đúng | `done` `#1e5e26` | `done-bg` `#d7f2d4` | Kèm vòng tròn đặc hoặc dấu ✓ |
| Thông tin | `ink` | `truth-50` | `Notice` mặc định |
| Vừa làm xong | `ink` | `done-bg`, vạch trái `done` | `Notice tone="done"` |
| Cảnh báo | `ink` | `fuzzy-bg`, vạch trái `fix-700` | `Notice tone="warn"` |
| Lỗi ô nhập (chỉ người lớn) | `fix-700` `#b4441c` | trắng | Thay cho đỏ |

**Chỉ để vẽ Bơ, không dùng cho chữ, nút hay viền:** `bo-500` `#4caf50`, `bo-800` `#1d4f20`, `bo-flesh` `#f0f3b4`, `seed-300` `#c79a63`, `seed-800` `#5f3b19`.

**Tương phản:** thấp nhất đo được trên app là 5,12:1 (chữ trắng trên `bo-600`). Ngưỡng là 4,5:1 cho chữ và 3:1 cho viền ô bấm được; `web/tests/lib.test.ts` kiểm cả hai.

**Chế độ tối:** không làm ở bản này. Đây là quyết định, không phải thiếu sót (§14.6.2).

## 3. Typography

**Phông:** tự host qua `@fontsource`, bộ chữ `vietnamese` và `latin`. Không gọi Google Fonts.
- Tiêu đề, nút, nhãn: `"Baloo 2", system-ui, sans-serif`, chỉ có nét **700**.
- Nội dung: `"Nunito", system-ui, sans-serif`, nét **400, 500, 600, 700**.

Hai phông không cài sẵn trên máy; ai vẽ trong Figma thì lấy từ Google Fonts (giấy phép OFL).

**Thang cỡ chữ:** từ 20 px trở lên mỗi bậc hơn nhau khoảng 1,2 đến 1,33 lần.

| Token | Cỡ | Giãn dòng | Dùng | Vai trò |
|---|---|---|---:|---|
| cỡ của `body` | 17 px | 1,55 | – | Mọi màn người lớn, trang giới thiệu, ô nhập |
| `text-kid` | 18 px | 1,55 | 23 | **Nhỏ nhất ở phía bé** |
| `text-lg` | 18 px | 1,25 đến 1,55 | 6 | Nút nhỏ, tên bước |
| `text-bubble` | 20 px, từ 768 px là 24 px | 1,5 | 6 | Lời Bơ, nét 600 |
| `text-xl` | 20 px | 1,25 đến 1,6 | 17 | Nút chính, tên bài, phương án |
| `text-2xl` | 24 px | 1,25 đến 1,4 | 17 | Tiêu đề khối, câu hỏi, quy tắc |
| `text-3xl` | 30 px | 1,2 | 12 | Tiêu đề màn |
| `text-4xl`, `text-5xl` | 36, 48 px | 1,12 | 2, 1 | Chỉ trang giới thiệu |

**Phân số:** trong thẻ, bài và nhãn viết chồng bằng `<Frac>`, tử và mẫu to bằng chữ xung quanh. Trong bong bóng của Bơ và của bé viết `1/3` in đậm trên một dòng. Chuỗi chữ đi qua `<MathText>`, dấu câu dính liền phân số.

## 4. Components

### Gốc
| Component | Để làm gì | Biến thể | Trạng thái có |
|---|---|---|---|
| `Button` | Mọi hành động | `tone`: bo, detective, truth, paper, quiet. `size`: md, sm, pair, icon, text, flush. `wide`, `icon` | thường, rê chuột, nhấn, focus, tắt (mờ 60%), đang gửi (`isBusy`, vòng xoay, vẫn giữ focus) |
| `ButtonLink` | Đường dẫn trông như nút | `tone`, `wide` | như trên, trừ tắt |
| `IconButton` | Nút hình 48 px | có hoặc không hiện nhãn; `news`: dấu ✓ ở góc | thường, rê chuột, nhấn, focus, tắt |
| `Icon` | Lưới 24, nét 2,4 đầu tròn | `className` để đổi cỡ; lớp `draw` để vẽ dần từng nét | – |
| `Frac`, `MathText` | Phân số trong chữ | chồng, một dòng | – |
| `NoteBadge` | Mức Bơ nhớ | chưa học, đang mờ, đã hiểu | – |
| `StaticBar` | Thanh phân số để nhìn | `tone` | – |

### Ghép
| Component | Để làm gì | Gồm | Ghi chú |
|---|---|---|---|
| `Bo` | Nhân vật, SVG vẽ riêng | – | 9 biểu cảm: idle, listening, thinking, talking, confused, happy, proud, detective, sleepy. `still` để đứng yên. Mỗi biểu cảm có cử động riêng, xem §10 |
| `PttButton` | Giữ để nói, Ø 88 px | `Icon` | 7 trạng thái: ready, opening, recording, too_short, waiting, bo_speaking, disabled |
| `FractionBar` | Bé chia, tô và cắt đôi từng miếng | `IconButton`, `Frac`, `Button` | 1 đến 12 phần, mỗi ô ≥ 28 px. Chia lại thì vẽ mới, không chuyển màu dần |
| `Bars` | Các thanh dài bằng nhau để so | `Frac`, `StaticBar` | Một hai độ dài khác nhau thì có vạch đứt gióng mép phần tô |
| `LessonBar` | Tiến trình là phân số `n/5` | `Frac` | Không đếm lượt, không phần trăm |
| `TruthCard` + `CardActions` | Điều đúng, soạn theo sách giáo khoa | `Frac`, `StaticBar`, `Button` | Nút ở chân màn |
| `GuidePanel` | Bí kíp mật, chữ khóa viết bằng mực tàng hình | `MathText`, `Bars`, `Button` | Chạm vết mực mới hiện chữ; đủ chữ mới có hình và ví dụ. Có `mark` để trình đọc màn hình đọc được |
| `RuleBuilder` | Lắp thẻ chữ vào khung câu | `Choose`, `Button` | Chạm là đủ, kéo chỉ là cách thêm. Không báo lắp sai |
| `WorkPanel` | Vở bài tập của Bơ, khoanh bước hỏng | `MathText`, `Icon` | Vòng khoanh tím, không đỏ, không gạch |
| `BrainFlash` | "Vừa vào não Bơ": điều vừa dạy biến thành phép tính nào | `NoteBadge`, `Bars` | Chỉ hiện khi một phần vừa đổi |
| `ExamResult`, `LevelBadge`, `Party` | Bơ thi đỗ hay cần thi lại; cấp của Bơ | `Button` | Cấp là thanh chia phần, không phải điểm. `Party` là mưa vụn giấy, chỉ khi thi đỗ |
| `Radar`, `ClassRadar` | Chỗ hay nhầm, cho bố mẹ và cho giáo viên | `MathText`, `Card` | Bố mẹ thấy lời con; giáo viên chỉ thấy số đếm từ 3 em |
| `QuizSheet` + `JudgeButtons` | Bài làm của Bơ để bé chấm | `Bo`, `MathText`, `Button` | Các dòng là chữ trên giấy, không bấm được |
| `Notebook` | Não của Bơ | `NoteBadge`, `MathText` | Khóa khi thử thách và làm bài. Trên điện thoại, icon có dấu ✓ từ lúc Bơ hiểu thêm một phần tới khi bé mở ra xem |
| `Notice` | Thông báo tại chỗ | – | info, done, warn |
| `Sheet` | Hộp thoại | React Aria | Tải khi mở. Trên điện thoại có tay cầm, vuốt xuống quá 90 px là đóng; nút đóng và phím Esc vẫn dùng được |
| `Page`, `Card`, `Field` | Khung màn người lớn | `Bo` | `Page says`: dải vở ô ly có Bơ chào; `Card chosen`; `Field` có gợi ý và lỗi |
| `Dock`, `Empty` | Nút chính dính đáy, chỗ chưa có gì | `Bo` | `Dock` chỉ dính trên điện thoại |
| `Sure` | Việc không lấy lại được (rời lớp, xóa) | `Button` | Bấm lần một thì chữ trên nút đổi thành câu hỏi lại; bấm ra ngoài là thôi |
| `ChildClasses`, `Invitation` | Lớp của con và lời mời vào lớp ở trang gia đình | `Card`, `Field`, `Sheet` | Luôn hiện tên giáo viên và họ đang thấy gì của con |
| `PagePicker`, `SourcePages` | Chọn trang của tài liệu, xem ảnh trang gốc | `Field`, `Button` | Ảnh trang vuốt ngang trên điện thoại |
| `ReportProblem` | Giáo viên báo lỗi ở một phần, ở cả bài hoặc màn AI từ chối | `Field`, `Area` | Đóng thì chỉ là chữ gạch chân; mở ra là biểu mẫu ngắn ngay tại chỗ, không dùng hộp thoại. Gửi xong thì nói rõ bài chưa được sửa |
| `DraftPage`, `PartCard` | Giáo viên đọc, sửa, duyệt từng phần bài AI soạn | `Card`, `Field`, `Notice`, `Dock` | Lỗi nằm ngay trong phần có lỗi. Nút duyệt mờ tới khi hết lỗi và đã đánh dấu đọc đủ; bên cạnh ghi còn thiếu gì |
| `Steps`, `StepArt` | Năm phần của buổi học ở trang giới thiệu | – | Hình nói về việc bé làm, không vẽ nội dung của môn học |

### Khuôn màn
| Khuôn | Màn dùng | Cấu trúc |
|---|---|---|
| Màn học | `/learn` | Thanh trên, sân khấu cuộn được, chân màn cố định |
| Trang vở | `/pick`, `/done`, `/corner` | Bơ và bong bóng ở đầu, thẻ xếp dọc |
| Chọn người dùng | `/login` khi máy nhớ gia đình | Bơ và câu hỏi ở đầu, mỗi bé một nút lớn, "Phần của bố mẹ" ở dưới |
| Trang người lớn | `/family`, `/consent`, `/data`, `/report`, `/teacher`, `/teacher/class`, `/teacher/lessons`, đăng nhập | Một cột tối đa 672 px. Mỗi thẻ chỉ một nút tô màu cho việc hay làm nhất; việc ít làm (báo cáo, dữ liệu, sửa, xóa) là chữ gạch chân |
| Trang giới thiệu | `/` | Hai cột từ 1024 px, tối đa 1152 px |

Xem từng trạng thái trong Storybook: `npm run storybook` ở `web/`.

## 5. Layout

**Đơn vị gốc:** 4 px. Bước đang dùng: 2, 4, 8, **12**, **16**, 20, 24, 32, 40, 48, 56 px. Dùng nhiều nhất là 8, 12 và 16.

| Việc | Khoảng cách |
|---|---|
| Lề trang | 16 px ở mọi cỡ máy |
| Trong thẻ | 16 đến 20 px |
| Trong bong bóng | 20 px ngang, 12 px dọc |
| Giữa các nút xếp dọc | 12 đến 16 px |
| Giữa hai nút đối nghĩa | 16 px |
| Giữa các khối trang người lớn | 24 px |

**Cỡ chạm:** mọi nút phía bé ≥ 48 px, nút chính cao 56 px, nút nói Ø 88 px.

**Bề rộng tối đa:** hộp thoại 576, nội dung bài học và trang người lớn 672, chọn bài 768, trang giới thiệu 1152 px.

**Bo góc:**
| Giá trị | Token | Dành cho |
|---|---|---|
| 24 px | `rounded-card` | Thẻ và hộp thoại phía bé |
| 20 px | `rounded-bubble` | Bong bóng lời nói |
| 16 px | `rounded-panel` | Thẻ người lớn, nút hình |
| 12 px | `rounded-field` | Ô nhập, thông báo, thanh phân số để tô |
| 8 px | `rounded-bar` | Thanh phân số nhỏ, thanh tiến trình |
| 4 px | `rounded-tail` | Góc nhọn và đuôi của bong bóng |
| viên thuốc | `rounded-full` | Mọi nút có chữ, nhãn trạng thái |

## 6. Depth

Độ sâu đến từ **nét viền**, không từ bóng mờ.

| Tầng | Cách thể hiện | Dành cho |
|---|---|---|
| Phẳng | không bóng | Thẻ, bong bóng, thông báo |
| Bấm được | `shadow-press`: `0 5px 0 rgb(43 42 51 / 0.16)` | Nút và thẻ chọn bài. Nhấn thì lún 4 px và mất bóng |
| Nổi trên cùng | nền tối `ink` 45%, `z-40` | Hộp thoại |

| Viền | Nghĩa |
|---|---|
| 2 px `line` | Ngăn chia, không bấm được |
| 2 px `line-strong` | Bấm hoặc gõ được |
| 3 px `ink` | Vật chính của màn: thẻ bài, khung thử, thanh để tô |
| 3 px `truth-600` hoặc `detective-600` | Giọng khác Bơ |

Chỉ có hai tầng: `z-40` cho hộp thoại, `z-10` cho thanh trên và nút dính đáy của trang người lớn trên điện thoại. Thứ khác nằm theo dòng chảy trang hoặc `sticky`.

## 7. Do's and Don'ts

### Nên
- Để Bơ là người sai. Bé luôn là người dạy và người kiểm tra.
- Ghép màu với hình và chữ ở mọi trạng thái: ○ Chưa học, ◐ Đang mờ, ● Bơ đã hiểu.
- Giữ một hành động chính mỗi màn, đặt ở chân màn, luôn trong tầm nhìn.
- Đặt "Bơ làm đúng" và "Bơ làm sai" cạnh nhau, cách 16 px, khác cả màu lẫn hình.
- Nói lý do khi chưa đi tiếp được, và đưa người dùng tới chỗ còn thiếu.
- Vẽ phân số bằng thanh chia đều; mọi phần rộng đúng bằng nhau.

### Không
- Không màu đỏ, dấu ✗, chữ "sai rồi" hay âm báo sai ở phía bé.
- Không viết kết quả thành phân số lớn hay phần trăm: bé sẽ đọc thành điểm.
- Không để Thẻ Sự Thật trông như lời Bơ: không bong bóng, không màu xanh lá.
- Không cho câu sai của Bơ hiện trước khi Bơ nói tới, và không kết thúc câu sai mà thiếu Thẻ Sự Thật.
- Không làm dòng A, B, C của bài quiz giống nút.
- Không thêm bóng mờ, gradient trang trí hay ảnh chụp.
- Không dùng `bo-500` cho chữ, nút hay viền: chỉ đạt 2,63:1 trên nền.

## 8. Responsive

**Cách làm:** thiết kế cho điện thoại dọc 360 px trước. Ba điều kiện cuối dựa vào **chiều cao**, vì màn thấp mới là chỗ Bơ dễ bị đẩy khỏi tầm nhìn.

| Điều kiện | Tên | Thay đổi |
|---|---|---|
| ≥ 640 px | `sm` | Nút đôi lên 20 px, thẻ bài thành ba cột |
| ≥ 768 px | `md` | Lời Bơ lên 24 px, hộp thoại ra giữa màn |
| ≥ 1024 px | `lg` | Não của Bơ thành cột phải 40% lúc dạy; ẩn lúc thử thách và làm bài |
| Cao ≤ 720 px | trong `LearnScreen` | Bơ thu nhỏ, đứng cạnh bong bóng và dính mép trên |
| Cao ≤ 480 px, rộng ≥ 576 px | `flat` | Điện thoại xoay ngang: trái là Bơ và thẻ, phải là chỗ trả lời |
| Cao ≤ 480 px, rộng < 576 px | `typing` | Bàn phím đang mở: ẩn tiến trình và nút đổi cách trả lời |

| Phần | Điện thoại | Máy rộng |
|---|---|---|
| Não của Bơ, Bí kíp, Lắp thẻ | Tờ giấy kéo từ đáy | Não của Bơ là cột bên phải; hai phần kia là hộp thoại giữa màn |
| Hộp thoại | Dính đáy, bo hai góc trên, có tay cầm để vuốt đóng | Giữa màn, bo bốn góc |
| Thanh trên của trang người lớn | Dính mép trên | Theo dòng chảy trang |
| Nút chính ở `/consent` | Dính đáy, luôn trong tầm nhìn | Cuối biểu mẫu |
| Thẻ ở `/pick` | Hình bên trái, tên và nhãn bên phải | Ba cột, hình ở trên |
| Bảng dữ liệu ở `/privacy` | Mỗi dòng thành một khối | Bảng ba cột |

## 9. Agent Prompt Guide

**Khi sinh giao diện cho dự án này, phải:**
- Dùng token của `web/design/tokens.css`. Mã màu viết tay bị ESLint chặn.
- Đặt chữ hiển thị trong `web/copy/`. Chữ tiếng Việt viết thẳng trong component bị ESLint chặn.
- Dùng component ở mục 4 trước khi nghĩ tới cái mới. Đổi dáng nút bằng `tone` và `size`, không ghi đè class.
- Đưa mọi chuỗi có thể chứa `a/b` qua `<MathText>`.
- Đọc `CLAUDE.md` trước khi đụng tới Thẻ Sự Thật, quiz hay báo cáo.

**Bất biến:**
- Chữ phía bé ≥ 18 px, vùng chạm ≥ 48 px, tương phản chữ ≥ 4,5:1.
- Chàm chỉ thuộc về sách và hệ thống, tím chỉ thuộc về thám tử và Góc AI, xanh lá thuộc về Bơ và hành động chính.
- `correct_option_id` chỉ hiện sau khi câu đã khép; giao diện không tự suy ra đáp án.
- JS của `/learn` và `/pick` ≤ 200 KB gzip, hiện đã sát trần.
- Đổi màn của bé thì chạy `npx playwright test` và **nhìn** ảnh mới trước khi cập nhật ảnh chuẩn.

**Đã chốt (24/12/2026):** năm mức bo góc có token, các lớp `rounded-xl`, `rounded-2xl`… không còn tác dụng; chữ người lớn 17 px; mọi thứ bị tắt mờ 60%; chữ đậm nhất là nét 700; hiệu ứng rê chuột chỉ có trên máy có chuột.

## 10. Motion

Chỉ dùng CSS, nằm ở `web/design/motion.css`: `/learn` và `/pick` đã sát trần JS.

### Bơ
| Biểu cảm | Cử động |
|---|---|
| mọi biểu cảm | Nhún khi đổi biểu cảm và khi được chạm; thở 3,6 giây × 8 rồi đứng yên |
| happy | Nhảy hai lần, vẫy hai tay, tia vui bật ra |
| talking, listening | Vẫy một tay vài nhịp |
| thinking | Bong bóng nghĩ phồng lần lượt, lặp tới khi có câu trả lời |
| confused | Dấu hỏi lắc bốn nhịp |
| proud | Ưỡn người một lần |
| detective | Kính lúp quét ba lượt |
| sleepy | Chữ Z bay lên ba lần |

### Các mảnh
| Token, lớp | Thông số | Khi nào |
|---|---|---|
| `say`, `say-kid` | 0,26 đến 0,28 giây | Lời Bơ và lời bé hiện ra |
| `invite`, `ptt-ready` | sáng viền × 3 | Vừa mở được bài thi; nút nói đang rảnh |
| `spotlight` | 0,8 giây | Vào chế độ thám tử, vùng tím loang từ chỗ Bơ đứng |
| `lay` | 0,42 giây | Thẻ Sự Thật được đặt xuống bàn, không nhún nhảy |
| `draw`, `ink-in`, `pop` | 0,3 đến 0,45 giây | Nét khoanh và dấu tích; chữ từ mực tàng hình; mảnh vừa chọn |
| `pour`, `seg` | 0,26 giây mỗi ô; 0,6 giây | Thanh chia phần đầy dần; tiến trình tô thêm một phần |
| `party`, `stamp` | khoảng 2,5 giây, một lần | Bơ thi đỗ |
| `sheet-in` | 0,3 giây | Hộp thoại trượt lên |
| `animate-blink` | 9 giây × 3 | Bơ chớp mắt, nhịp không đều |
| `animate-rise` | 0,28 giây, `cubic-bezier(0.2, 0.8, 0.3, 1)` | Kết quả thi và các khung mới đi lên |
| `animate-nudge` | 0,3 giây × 1 | Giữ nút nói quá ngắn |
| `animate-spin-slow` | 1,4 giây, lặp | Đang chờ; hạt của Bơ xoay chậm 5 giây khi nghĩ |
| đổi màu | 0,5 giây | Vào chế độ thám tử |
| nhấn nút | 0,15 giây | Nút lún xuống |

- Chuyển động báo trạng thái, không trang trí. Chỉ `spin-slow` và bong bóng nghĩ của Bơ được lặp mãi, và chỉ trong lúc chờ.
- Cả buổi học có một cao trào: lúc Bơ thi đỗ. Chưa đỗ thì không có vụn giấy, cũng không có gì buồn.
- Hình lúc đứng yên luôn là hình cuối cùng, nên tắt chuyển động không làm mất nội dung.
- Chuyển động không bao giờ chặn nút bấm.
- Miệng Bơ mở theo âm lượng thật của tiếng đang phát.
- `prefers-reduced-motion`: mọi chuyển động về gần 0 giây, không chờ, chạy một lần.

## 11. Voice & Tone

**Giọng với bé:** tò mò, biết ơn, ngắn gọn. Câu kết bằng "nha", "nhé", "đó". Không đoán giới tính của bé.
**Giọng với bố mẹ:** rõ, trung tính, không hứa thay con. Luôn nói đây là tín hiệu luyện tập, không phải điểm số.

| Dùng | Tránh |
|---|---|
| Bơ (tự xưng) | mình là AI, trợ lý, chatbot |
| bạn nhỏ, hoặc biệt danh | em, cháu, học sinh (khi nói với bé) |
| con (khi nói với bố mẹ) | trẻ, người dùng |
| Chưa học, Đang mờ, Bơ đã hiểu | yếu, kém, đạt, thành thạo |
| Bơ làm đúng 2 trong 3 câu | 2/3, 67%, điểm |
| Bơ cần thi lại | Bơ trượt, bạn nhỏ làm sai |
| Thẻ Sự Thật, Não của Bơ, Bí kíp, Góc AI hôm nay | đáp án, lịch sử chat, mẹo |
| tô hình | widget, tương tác |

- **Nút:** động từ trước, nói đúng việc sẽ xảy ra: "Cho Bơ xem hình", "Gửi lại".
- **Lỗi phía bé:** giọng Bơ, không mã lỗi, có lối đi tiếp: "Ơ, mạng chập chờn rồi. Lời bạn nhỏ vẫn còn đây, mình gửi lại nha!"
- Viết hoa chữ đầu câu, không viết hoa cả cụm.
- Từ bị test chặn trong `web/copy/`: điểm kém, yếu, kém cỏi, thành thạo, thất bại, sai rồi, xếp hạng, dốt.
