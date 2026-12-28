# Học Trò AI

Bé 9–11 tuổi hiểu Toán sâu hơn bằng cách **dạy lại cho Bơ**, một học trò AI hình quả bơ. Bơ chỉ làm bài theo đúng những gì bé dạy: dạy sai thì Bơ thi sai, rồi bé tự sửa. MVP là Toán lớp 4, chủ đề Phân số, 3 khái niệm; trong repo có thêm 3 bài để chạy thử (quy đồng mẫu số, phép cộng, phép trừ). Giáo viên tải PDF lên để có [bài khác](#thêm-bài-từ-giáo-trình-pdf), mọi chủ đề Toán lớp 1–5.

Nguồn sự thật của dự án: [docs/HOC-TRO-AI-PROJECT-v2.3.md](docs/HOC-TRO-AI-PROJECT-v2.3.md).

> **Chưa được dùng với trẻ thật.** Nội dung bài học là bản nháp chưa có giáo viên duyệt. Bộ phân loại lời nói (Analyzer) đã qua cổng chính xác nhưng mới đo bằng câu tự soạn, trên câu lạ còn sai khoảng 1 trong 5 kết luận ([số đo](docs/reviews/v2.3-changes.md#10-analyzer-qua-cổng-23122026)). Phần nghe giọng nói mới thử bằng giọng máy, chưa đo trên giọng trẻ em. Các việc phải xong trước nằm ở [cuối trang](#trước-khi-có-trẻ-thật).

## Dùng thử trên trình duyệt, không cài gì

1. Mở [trang tạo Codespace cho branch demo](https://codespaces.new/LDTU/AI_Compass/tree/demo), bấm **Create codespace**. Muốn Bơ dùng AI thật thì dán key Agnes vào ô `LLM_API_KEY`; bỏ trống thì Bơ chạy giả lập.
2. Vào tab **PORTS**, bấm cổng 3000. Lần đầu trang hiện tiến độ khoảng 5–10 phút rồi tự vào ứng dụng; hỏng thì hiện lỗi ngay trên trang.
   Codespace tạo trước đó: mở **Terminal**, chạy `git pull && bash .devcontainer/start.sh`.
3. Tạo tài khoản phụ huynh với email bất kỳ, thêm hồ sơ con, đồng ý, rồi vào học.

Chỉ bạn vào được địa chỉ này; đừng chuyển cổng sang Public. Dùng xong thì dừng hoặc xóa ở <https://github.com/codespaces> để khỏi tốn giờ miễn phí. Đừng nhập thông tin trẻ thật.

## Chạy thử bằng Docker

```bash
python3 scripts/gen_env.py
```

```bash
docker compose up --build
```

Mở <http://localhost:3000>, tạo tài khoản phụ huynh, thêm hồ sơ con, đồng ý, rồi đưa máy cho con. Mặc định chạy với LLM giả lập: không cần khóa API, không tốn tiền, nhưng Bơ nhận ra ít cách diễn đạt.

**Nói với Bơ:** đồng ý mục "Nói chuyện bằng giọng" (cả bố mẹ và con), vào học rồi giữ nút micro. Tiếng nói được đổi thành chữ ngay trên máy chủ, không gửi đi đâu và không lưu. Bơ cũng nói bằng tiếng, tổng hợp ngay trên máy chủ. Máy có GPU NVIDIA thì bật giọng riêng của Bơ bằng hai dòng `COMPOSE_PROFILES`, `BO_VOICE_URL` trong `.env` (image khoảng 8 GB); không bật thì những câu Bơ tự nghĩ ra dùng giọng Piper. Mở bằng điện thoại thì trang phải là `https`, trình duyệt mới cho dùng micro (Codespaces có sẵn).

**Giáo viên:** chọn vai Giáo viên khi tạo tài khoản (ai cũng tự chọn được, ứng dụng không xác minh), tạo lớp rồi gửi link mời cho gia đình. Phụ huynh mở link hoặc bấm **Vào lớp bằng mã** ở trang gia đình. Vào lớp chỉ cho giáo viên thấy biệt danh của bé; tiến độ học cần bố mẹ và bé đồng ý riêng.

## Góc của Bơ

Ở màn chọn bài, bé bấm **Góc của Bơ** để xem cấp của Bơ, tổng số điều Bơ đã học, và đổi sao lấy đồ cho Bơ mặc. Sao chỉ có khi học thật: Bơ hiểu đúng phần mới, bé bắt được lỗi và nói vì sao, Bơ thi đỗ, hoặc ôn lại hôm khác ([luật đầy đủ](docs/HOC-TRO-AI-PROJECT-v2.3.md), mục 11.4.9). Thêm món mới: khai mã và giá ở `api/app/engine/rewards.py`, vẽ ở `web/public/bo.svg`, đặt tên ở `web/copy/corner.ts`.

## Trò chuyện với Bơ và trang chi phí

Ở màn chọn bài, bé bấm **Trò chuyện với Bơ** để đố bài cũ, kể thêm điều mới, nhắn tin hoặc gọi. Bơ quên dần khi lâu không ôn, và chỉ chịu nhận sai khi bé nói được sai ở đâu ([cách hoạt động](docs/HOC-TRO-AI-PROJECT-v2.3.md), mục 11.10). Không có khóa thì Bơ trả lời bằng câu giả lập; dùng model thật thì lấy khóa ở [OpenRouter](https://openrouter.ai/keys) và đặt trong `.env`:

```bash
OPENROUTER_KEY=<key>
CHAT_MODEL=deepseek/deepseek-v4.1-flash-1214
```

Đo ngày 28/12/2026: khoảng 1,4–2đ một lượt, Bơ đáp sau 1–2 giây. Đổi model thì sửa cả `CHAT_PRICE_*`. Nên đặt thêm hạn mức ngay trên trang khóa của OpenRouter.

**Quản trị viên** xem token, chi phí, đổi mức trần và quản lý tài khoản giáo viên, gia đình (xem, tìm, khóa) ở `/admin`. Trang đăng ký không tạo được tài khoản này; tạo bằng lệnh (hỏi mật khẩu lúc chạy, chạy lại để đổi mật khẩu; thêm `--mat-khau-ngan` nếu muốn mật khẩu dưới 12 ký tự):

```bash
docker compose run --rm migrate python ../scripts/create_admin.py <tên đăng nhập>
```

## Dùng LLM thật

Phần này là Bơ **trong buổi học** và việc **soạn bài từ PDF**. Để `mock` thì tài liệu nào tải lên cũng ra cùng một bài mẫu. Đã có `OPENROUTER_KEY` thì chỉ cần:

```bash
LLM_PROVIDER=openrouter
```

Mọi việc dùng chung `CHAT_MODEL` và giá trần `CHAT_PRICE_*`; muốn việc nào dùng model khác thì đặt `LLM_ANALYZER_MODEL`, `LLM_SPEAKER_MODEL`, `LLM_AUTHORING_MODEL`, `LLM_REVIEW_MODEL` theo dạng `hãng/model`. Đo DeepSeek flash ngày 28/12/2026: chấm lời bé đúng 93–100% trên ba bộ câu, trả lời trong khoảng 1 giây; soạn được 16/20 trang Toán mẫu, từ chối đúng 5/5 trang không phải Toán tiểu học.

Dùng Claude thì:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Đặt `LLM_PROVIDER=anthropic` trong `.env`. Chạy trong Docker thì container không thấy phiên đăng nhập trên máy, nên cần `ANTHROPIC_API_KEY`.

Dùng API kiểu OpenAI (Agnes AI…) thì đặt trong `.env`:

```bash
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://apihub.agnes-ai.com/v1
LLM_API_KEY=<key>
LLM_ANALYZER_MODEL=agnes-3.0-flash
LLM_SPEAKER_MODEL=agnes-3.0-flash
```

Đổi model thì phải đo lại bằng `evals.run --live` (lệnh ở bảng dưới), và đặt `LLM_PRICE_IN_USD_PER_MTOK`, `LLM_PRICE_OUT_USD_PER_MTOK` đúng giá của model đó, nếu không cầu dao chi phí tính sai.

Mỗi buổi học bị chặn ở 3.000đ (`SESSION_COST_CAP_VND`); chạm trần thì Bơ chuyển sang câu soạn sẵn, buổi học vẫn đi hết.

## Thêm bài từ giáo trình PDF

**Giáo viên, trên trang web.** Đăng nhập tài khoản giáo viên → **Soạn bài từ tài liệu của bạn** → tải PDF → chọn trang (tối đa 12) → AI soạn nháp, vài phút → đọc và sửa từng phần → **Duyệt, đưa vào lớp của tôi**. Bài hiện ở máy học sinh trong các lớp của giáo viên đó sau vài giây; file YAML nằm trong `content/tai-len/`, và tải về được từ màn duyệt.

**Đội nội dung, thêm vào thư viện chung.** Chạy trong `api`; bỏ `--pages` để xem danh sách bài tìm thấy trong file:

```bash
uv run --env-file ../.env python ../scripts/import_pdf.py giao-trinh.pdf --grade 3 --series khac --pages 60-63 --name thu-chu-vi
```

Lệnh ghi `content/thu-chu-vi/` với `teacher_approved: false`. In phiếu duyệt bằng `export_review_sheet.py --topic thu-chu-vi`.

- Cần LLM thật. Với LLM giả lập, mọi file đều ra cùng một bài mẫu về chu vi, chỉ để xem các bước; màn hình có ghi rõ.
- Trang không phải Toán lớp 1–5 thì AI từ chối và nói lý do.
- Một AI thứ hai đọc soát và đánh dấu chỗ nghi sai (`LLM_REVIEW_MODEL`). Nó chỉ cảnh báo, và có thể bỏ sót.
- Máy kiểm được phép tính (số tự nhiên, thập phân, số đo, phân số) và chặn khi sai. Hình học, lời văn và quy tắc bằng chữ thì **máy không kiểm được**, giáo viên phải đọc.
- Trang chụp, hoặc trang gõ bằng phông cũ (.VnTime, VNI), thì cần model đọc được ảnh.
- Chỉ tải tài liệu mình được phép dùng: nội dung trang được gửi tới nhà cung cấp AI. File gốc tự xóa sau 30 ngày.
- Không chạy bằng Docker thì mở thêm một cửa sổ cho tiến trình đưa bài vào lớp: `uv run --env-file ../.env python ../scripts/publish_lessons.py --watch` (trong `api`).

**Lỗi giáo viên báo.** Mỗi phần của bài có nút **Báo lỗi**. Đội xem các lỗi chưa xử lý, gom theo loại (trong `api`, thêm `--done <mã>` để đánh dấu đã sửa):

```bash
uv run --env-file ../.env python ../scripts/lesson_reports.py
```

## Phát triển

Cần Python 3.12 với [uv](https://docs.astral.sh/uv/), Node 22, PostgreSQL 16 có [pgvector](https://github.com/pgvector/pgvector) (image trong `docker-compose.yml` đã kèm).

```bash
docker compose up -d db migrate
```

```bash
python3 scripts/fetch_voice_models.py   # model nghe, nói tiếng Việt và embedding, 700 MB, một lần. Không tải thì đặt VOICE_PROVIDER=mock, trí nhớ của Bơ tìm theo từ trùng
```

```bash
cd api && uv sync && PYTHONPATH=.. uv run uvicorn app.main:create_app --factory --reload
```

```bash
cd web && npm install && npm run dev
```

| Kiểm tra | Lệnh (chạy trong thư mục) |
|---|---|
| Test backend | `api`: `uv run pytest -q`. Phần cần DB chỉ chạy khi có `TEST_DATABASE_ADMIN_URL=postgresql://postgres:<mật khẩu>@localhost:5432/postgres` |
| Kiểm toán nội dung | `api`: `PYTHONPATH=.:.. uv run python -m content.audit` |
| Eval 50 + Red-team 20 | `api`: `uv run python -m evals.run`. Gọi LLM thật: `uv run --env-file ../.env python -m evals.run --live --runs 3`, thêm `--rpm 18` nếu tài khoản bị giới hạn tần suất (Agnes miễn phí: 20 lời gọi/phút), `--pair` để gộp 2 câu như lúc chạy thật, `--cases analyzer_holdout.yaml` để đo trên câu lạ |
| Đo phần soạn bài (25 trang mẫu) | `api`: `uv run --env-file ../.env python -m evals.author --live --rpm 18`, khoảng 10 phút với Agnes miễn phí. Chạy lại khi đổi lời dặn AI hoặc đổi model; bỏ `--live` để chấm lại kết quả đã ghi, `--show l3-chia-co-du` để đọc nguyên bài |
| Plan khớp code | `api`: `uv run python ../scripts/check_plan_sync.py` |
| Test giao diện | `web`: `npm test`, `npm run lint`, `npm run typecheck` |
| Trọn luồng trên trình duyệt | `web`: `NEXT_PUBLIC_DEMO_MODE=true NEXT_PUBLIC_API_URL=http://localhost:8765/v1 npm run build` rồi `npx playwright test`. Cũng cần `TEST_DATABASE_ADMIN_URL` |
| Xem từng thành phần giao diện | `web`: `npm run storybook` |

## Có gì ở đâu

| Thư mục | Nội dung |
|---|---|
| `api/app/engine` | Luật của buổi học, thuần Python: trạng thái, kiểm toán học, chọn đáp án của Bơ, lọc an toàn, trò chuyện và mức độ thuộc bài |
| `api/app/services` | Nối engine với PostgreSQL; `routers` là lớp HTTP/SSE |
| `content` | Bài học và câu thoại soạn sẵn (YAML) cùng bộ kiểm toán |
| `web` | Ứng dụng cho bé, phụ huynh, giáo viên, quản trị viên (Next.js xuất tĩnh, PWA) |
| `scripts` | Nạp nội dung, dựng audio, xuất CSV, xóa dữ liệu, hàng đợi an toàn, tạo quản trị viên, đo giọng nói |
| `docs` | Plan, [sơ đồ trạng thái](docs/state-machine.md), [runbook demo](docs/runbook-demo.md), [sự cố dữ liệu](docs/incident-runbook.md), [an toàn trẻ em](docs/safeguarding-runbook.md), [DPIA](docs/privacy-dpia.md) |

## Việc chạy hằng ngày khi vận hành

Chạy trong `api`, dùng `DATABASE_OWNER_URL` trong `.env`:

```bash
uv run --env-file ../.env python ../scripts/list_safety_queue.py
```

```bash
uv run --env-file ../.env python ../scripts/process_deletions.py --apply
```

```bash
uv run --env-file ../.env python ../scripts/purge_old_text.py --apply
```

## Trước khi có trẻ thật

- [ ] Giáo viên duyệt nội dung 6 bài và 162 câu soạn sẵn, đối chiếu số trang với sách giấy (số trang đang lấy từ trang giải bài tập; Bài 55 chưa có). Từ `api`, chạy `uv run python ../scripts/export_review_sheet.py` để có phiếu duyệt (một file HTML, tick trên máy hoặc in A4). Nhận lại phiếu thì sửa theo ghi chú, đổi `teacher_approved: true`, tăng `content_version`, rồi đặt `SEED_ARGS=--approver <login giáo viên>` trong `.env`.
- [ ] `evals.run --live --runs 3` đạt precision ≥ 90%, độ phủ ≥ 70% với model sẽ dùng. Hiện `agnes-3.0-flash` đạt 98% và 98% trên golden_50, nhưng chỉ 78–83% trên bộ câu lạ `analyzer_holdout.yaml` ([số đo](docs/reviews/v2.3-changes.md#10-analyzer-qua-cổng-23122026)). Cần đo lại bằng lời trẻ thật.
- [ ] Trước khi cho giáo viên ngoài đội tải tài liệu: chốt điều khoản với nhà cung cấp AI về tài liệu có bản quyền, và cho vài giáo viên soạn thử bằng giáo trình thật.
- [ ] Chỉ định người phụ trách an toàn trẻ em và điền vào [safeguarding-runbook](docs/safeguarding-runbook.md).
- [ ] Hoàn tất [DPIA](docs/privacy-dpia.md), rà bản gốc các văn bản pháp luật ở plan §15.1 cùng cố vấn.
- [ ] Đo phần nghe trên 30–50 câu của trẻ thật: `uv run python ../scripts/voice_spike_eval.py --provider local --samples <thư mục>` (ngưỡng 85% cụm phân số).
- [ ] Nghe thử giọng Bơ và Thẻ Sự Thật cùng vài bé rồi chốt. Đổi cao độ, tốc độ trong `api/app/voice/speaker.py` thì chạy `docker run --rm --gpus all -p 127.0.0.1:8001:8001 hoctroai-voice` (dựng image bằng `docker compose --profile gpu build voice`), rồi `uv run python ../scripts/build_stock_tts.py --provider local --bo-voice-url http://127.0.0.1:8001`; đổi model hay cách đọc thì tăng cả `VERSION`.
- [ ] `APP_ENV=prod`, `ALLOW_DRAFT_CONTENT=false`. Ở chế độ này server từ chối khởi động nếu còn bật nội dung nháp hoặc LLM giả lập, và `seed_content.py` không nhận bản nháp.
- [ ] Đặt proxy TLS trước cổng 3000 và để nó gửi `X-Forwarded-For`; không mở thẳng cổng 3000 hay 8000 ra Internet.
- [ ] Hẹn giờ sao lưu cơ sở dữ liệu và **thử khôi phục một lần** ([cách làm](docs/incident-runbook.md#sao-lưu-và-khôi-phục)).

## Ghi công

Bơ nghe bằng model Zipformer [`zzasdf/viet_iter3_pseudo_label`](https://huggingface.co/zzasdf/viet_iter3_pseudo_label) (Apache-2.0), chạy bằng [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache-2.0). Bơ nói bằng [VieNeu-TTS v3 Turbo](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo) của Phạm Nguyễn Ngọc Bảo (Apache-2.0), giọng Trúc Ly, kèm [MOSS-Audio-Tokenizer-Nano](https://huggingface.co/OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano) (Apache-2.0). Thẻ Sự Thật và giọng dự phòng của Bơ dùng [Piper](https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN/vais1000/medium) `vi_VN-vais1000-medium`, học từ bộ tiếng nói VAIS-1000 (CC BY 4.0) trên nền Hi-Fi TTS (CC BY 4.0). Các giọng đều đã đổi cao độ và tốc độ.
