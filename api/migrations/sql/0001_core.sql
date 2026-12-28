-- =====================================================================
-- Học Trò AI · Schema v1 · PostgreSQL 16
-- =====================================================================

-- Kho tri thức của Bơ (§11.10). Cài extension cần superuser: dịch vụ db-setup trong docker-compose.yml làm việc đó
-- trước migration, nên ở đây câu này chỉ xác nhận là đã có.
CREATE EXTENSION IF NOT EXISTS vector;

-- ---------- 1. NGƯỜI DÙNG, GIA ĐÌNH, LỚP, ĐỒNG Ý ----------

CREATE TABLE users (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  role                TEXT NOT NULL CHECK (role IN ('student','parent','teacher','admin')),
  nickname            TEXT NOT NULL CHECK (char_length(nickname) BETWEEN 1 AND 40),  -- trẻ ≤ 20; giáo viên: tên hiển thị khi xin đồng ý
  real_name_encrypted BYTEA,                          -- AES-GCM ở tầng ứng dụng, KHÔNG bao giờ vào prompt
  login_hmac          BYTEA UNIQUE,                   -- HMAC(email/SĐT) để tra cứu đăng nhập
  contact_encrypted   BYTEA,                          -- email/SĐT phụ huynh, giáo viên (mã hóa)
  password_hash       TEXT,                           -- argon2id
  pin_hash            TEXT,                           -- PIN 4 số của hồ sơ bé (tùy chọn)
  birth_year          SMALLINT,                                -- chỉ năm sinh, không ngày sinh
  school_id           UUID,                           -- dự phòng Giai đoạn 3, chưa có FK
  status              TEXT NOT NULL DEFAULT 'active'
                      CHECK (status IN ('active','disabled','pending_deletion')),
  created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT users_student_fields CHECK (
    role <> 'student' OR (birth_year BETWEEN 2010 AND 2025 AND char_length(nickname) <= 20
                          AND login_hmac IS NULL AND password_hash IS NULL)),
  CONSTRAINT users_adult_login CHECK (
    role = 'student' OR (login_hmac IS NOT NULL AND password_hash IS NOT NULL))
);

CREATE TABLE families (
  parent_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  student_id   UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  relationship TEXT NOT NULL CHECK (relationship IN ('mother','father','guardian','other')),
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (parent_id, student_id),
  CHECK (parent_id <> student_id)
);
CREATE INDEX idx_families_student ON families(student_id);

CREATE TABLE classes (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  teacher_id      UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
  school_id       UUID,
  name            TEXT NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80),
  grade           SMALLINT NOT NULL CHECK (grade BETWEEN 1 AND 12),
  textbook_series TEXT NOT NULL
                  CHECK (textbook_series IN ('ket-noi-tri-thuc','chan-troi-sang-tao','canh-dieu')),
  invite_code     TEXT NOT NULL UNIQUE CHECK (invite_code ~ '^[A-Z0-9]{6,10}$'),
  assigned_concept_code TEXT CHECK (assigned_concept_code ~ '^[a-z0-9-]{1,80}$'),  -- bài đang giao cho cả lớp
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_classes_teacher ON classes(teacher_id);

CREATE TABLE class_members (
  class_id   UUID NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  joined_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (class_id, student_id)
);
CREATE INDEX idx_class_members_student ON class_members(student_id);

CREATE TABLE consents (
  id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id                 UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,     -- phụ huynh cấp
  student_id              UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  scope                   TEXT NOT NULL
                          CHECK (scope IN ('app_use','voice_stt','teacher_csv_share','public_video_demo',
                                           'research_voice_spike','wizard_of_oz')),
  recipient_teacher_id    UUID REFERENCES users(id) ON DELETE RESTRICT,             -- phải thu hồi trước khi xóa GV
  recipient_name          TEXT,                                                     -- tên GV/trung tâm hiển thị khi xin đồng ý
  child_age_at_consent    SMALLINT NOT NULL CHECK (child_age_at_consent BETWEEN 5 AND 15),
  child_assent_at         TIMESTAMPTZ,                                              -- đồng ý riêng theo scope (trẻ >= 7 tuổi)
  child_assent_method     TEXT,                                                     -- tap_ui | paper_form
  child_assent_revoked_at TIMESTAMPTZ,
  parent_consent_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  policy_version          TEXT NOT NULL,
  revoked_at              TIMESTAMPTZ,
  revoke_reason           TEXT CHECK (revoke_reason IN ('parent','superseded','left_class')),  -- superseded = thay bằng policy_version mới
  created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT consent_child_assent  CHECK (child_age_at_consent < 7 OR child_assent_at IS NOT NULL),
  CONSTRAINT consent_csv_recipient CHECK (
    scope <> 'teacher_csv_share' OR (recipient_teacher_id IS NOT NULL AND recipient_name IS NOT NULL)),
  CONSTRAINT consent_revoke_order  CHECK (revoked_at IS NULL OR revoked_at >= parent_consent_at),
  CONSTRAINT consent_revoke_reason CHECK ((revoked_at IS NULL) = (revoke_reason IS NULL)),
  CONSTRAINT consent_assent_revoke CHECK (child_assent_revoked_at IS NULL OR child_assent_revoked_at >= child_assent_at)
);
CREATE UNIQUE INDEX uq_consents_active
  ON consents (student_id, scope,
               COALESCE(recipient_teacher_id, '00000000-0000-0000-0000-000000000000'::uuid))
  WHERE revoked_at IS NULL AND child_assent_revoked_at IS NULL;
CREATE INDEX idx_consents_teacher_active
  ON consents (recipient_teacher_id)
  WHERE scope = 'teacher_csv_share' AND revoked_at IS NULL AND child_assent_revoked_at IS NULL;

CREATE TABLE deletion_requests (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id   UUID NOT NULL,                  -- KHÔNG FK: vết kiểm toán tồn tại sau khi xóa
  requested_by UUID NOT NULL,                  -- KHÔNG FK
  scope        TEXT NOT NULL DEFAULT 'all_student_data'
               CHECK (scope IN ('all_student_data','teacher_share_only')),
  status       TEXT NOT NULL DEFAULT 'pending'
               CHECK (status IN ('pending','in_progress','completed','rejected')),
  requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  due_at       TIMESTAMPTZ NOT NULL DEFAULT (now() + interval '7 days'),
  completed_at TIMESTAMPTZ,
  note         TEXT,
  CHECK (status <> 'completed' OR completed_at IS NOT NULL)
);
CREATE INDEX idx_deletion_open ON deletion_requests(due_at) WHERE status IN ('pending','in_progress');

-- ---------- 2. NỘI DUNG SƯ PHẠM (KHO TĨNH, BẤT BIẾN SAU PHÁT HÀNH) ----------
-- Lưu ý: Ở MVP, subject_code và grade nằm trực tiếp trên topics (bảng subjects tách ở Khối B GĐ2–3).

CREATE TABLE topics (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subject_code    TEXT NOT NULL DEFAULT 'toan' CHECK (subject_code ~ '^[a-z0-9-]+$'),
  grade           SMALLINT NOT NULL DEFAULT 4 CHECK (grade BETWEEN 1 AND 12),
  code            TEXT NOT NULL CHECK (code ~ '^[a-z0-9-]+$'),   -- 'toan4-phan-so'
  name            TEXT NOT NULL,
  textbook_series TEXT NOT NULL
                  CHECK (textbook_series IN ('ket-noi-tri-thuc','chan-troi-sang-tao','canh-dieu','khac')),
  content_version TEXT NOT NULL CHECK (content_version ~ '^[0-9]+\.[0-9]+\.[0-9]+$'),
  school_id       UUID,                                          -- NULL = thư viện chung
  source_draft_id UUID,                                          -- NULL = thư viện chung; có = bài soạn từ tài liệu giáo viên tải lên, chỉ các lớp của `approved_by` thấy
  content_sha256  TEXT NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
  approved_by     UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,   -- giáo viên duyệt
  published_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  is_active       BOOLEAN NOT NULL DEFAULT true,
  is_draft        BOOLEAN NOT NULL DEFAULT false,                -- true = giáo viên CHƯA duyệt; runtime chỉ phục vụ khi ALLOW_DRAFT_CONTENT
  UNIQUE NULLS NOT DISTINCT (subject_code, grade, code, textbook_series, content_version, school_id)
);
CREATE UNIQUE INDEX uq_topics_one_active
  ON topics (subject_code, grade, code, textbook_series, COALESCE(school_id, '00000000-0000-0000-0000-000000000000'::uuid))
  WHERE is_active;

CREATE TABLE concepts (
  id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  topic_id                UUID NOT NULL REFERENCES topics(id) ON DELETE RESTRICT,
  code                    TEXT NOT NULL CHECK (code ~ '^[a-z0-9-]+$'),  -- 'khai-niem-phan-so', ...
  name                    TEXT NOT NULL,
  order_index             SMALLINT NOT NULL CHECK (order_index >= 1),
  prerequisite_concept_id UUID REFERENCES concepts(id) ON DELETE RESTRICT,  -- nguồn câu ôn
  anchor_problem          TEXT NOT NULL CHECK (char_length(anchor_problem) <= 200),  -- bài toán neo ở WARMUP
  anchor_widget_json      JSONB,                                             -- gợi ý {parts} cho Widget khi mở bài
  UNIQUE (topic_id, code),
  UNIQUE (topic_id, order_index),
  CHECK (prerequisite_concept_id IS NULL OR prerequisite_concept_id <> id)
);

CREATE TABLE knowledge_units (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  concept_id    UUID NOT NULL REFERENCES concepts(id) ON DELETE RESTRICT,
  code          TEXT NOT NULL CHECK (code ~ '^ku_[a-z0-9_]+$'),
  title         TEXT NOT NULL CHECK (char_length(title) <= 160),       -- mục tiêu ngắn (Analyzer)
  goal          TEXT CHECK (char_length(goal) <= 240),                 -- diễn giải đầy đủ cho giáo viên duyệt
  evidence_type TEXT NOT NULL DEFAULT 'rule'
                CHECK (evidence_type IN ('representation','rule','comparison')),
  naive_prompt  TEXT NOT NULL CHECK (char_length(naive_prompt) <= 160),-- câu hỏi ngây ngô của Bơ, KHÔNG chứa đáp án
  hint_text     TEXT NOT NULL CHECK (char_length(hint_text) <= 200),   -- gợi ý Sổ tay, nói với bé
  parent_prompt TEXT CHECK (char_length(parent_prompt) <= 200),        -- câu bố mẹ hỏi con ở nhà; trống ở nội dung phát hành trước 0.3.0
  claim_kinds_json JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(claim_kinds_json) = 'array'), -- loại mệnh đề math_check thuộc KU này (§11.2.6)
  rule_builder_json JSONB,                                              -- Lắp thẻ (§11.6.6): khung câu, các ô và kết luận của từng cách lắp
  is_core       BOOLEAN NOT NULL DEFAULT true,
  order_index   SMALLINT NOT NULL CHECK (order_index BETWEEN 1 AND 5), -- tối đa 5 KU/khái niệm
  UNIQUE (concept_id, code),
  UNIQUE (concept_id, order_index)
);

CREATE TABLE misconceptions (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  concept_id    UUID NOT NULL REFERENCES concepts(id) ON DELETE RESTRICT,
  ku_id         UUID NOT NULL REFERENCES knowledge_units(id) ON DELETE RESTRICT,
  code          TEXT NOT NULL CHECK (code ~ '^misc_[a-z0-9_]+$'),
  type          TEXT NOT NULL CHECK (type IN ('misunderstanding','fake_fact')),
  statement     TEXT NOT NULL CHECK (char_length(statement) <= 200),
  detector_json JSONB CHECK (detector_json IS NULL OR detector_json ? 'kind'),
  difficulty    SMALLINT NOT NULL DEFAULT 1 CHECK (difficulty BETWEEN 1 AND 3),
  ladder_json   JSONB,                                         -- (misunderstanding) phản ví dụ và hai lựa chọn của thang cứu trợ (§11.4.7)
  work_json     JSONB,                                         -- (fake_fact) bài làm của Bơ theo từng bước để bé chấm (§11.5.5)
  UNIQUE (concept_id, code)
);
CREATE INDEX idx_misconceptions_ku ON misconceptions(ku_id);

CREATE TABLE knowledge_cards (
  id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  concept_id            UUID NOT NULL REFERENCES concepts(id) ON DELETE RESTRICT,
  ku_id                 UUID REFERENCES knowledge_units(id) ON DELETE RESTRICT,
  code                  TEXT NOT NULL CHECK (code ~ '^card_[a-z0-9_]+$'),
  rule_text             TEXT NOT NULL CHECK (char_length(rule_text) <= 300),
  example_text          TEXT NOT NULL CHECK (char_length(example_text) <= 300),
  common_trap           TEXT CHECK (char_length(common_trap) <= 200),
  source_ref            TEXT NOT NULL CHECK (char_length(source_ref) BETWEEN 3 AND 120),
  reinforce_widget_json JSONB CHECK (
    reinforce_widget_json IS NULL OR (
      (reinforce_widget_json->>'parts')::int BETWEEN 1 AND 12
      AND (reinforce_widget_json->>'target_shaded')::int
          BETWEEN 0 AND (reinforce_widget_json->>'parts')::int)),
  secret_words_json     JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(secret_words_json) = 'array'), -- chữ viết "mực tàng hình" trong Bí kíp (§11.5.6)
  tts_audio_key         TEXT,                                 -- audio tĩnh dựng sẵn (giọng người dẫn)
  UNIQUE (concept_id, code)
);
CREATE INDEX idx_cards_concept ON knowledge_cards(concept_id);

CREATE TABLE quiz_items (
  id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  concept_id               UUID NOT NULL REFERENCES concepts(id) ON DELETE RESTRICT,
  code                     TEXT NOT NULL CHECK (code ~ '^q_[a-z0-9_]+$'),
  question_text            TEXT NOT NULL CHECK (char_length(question_text) <= 200),
  required_ku_ids_json     JSONB NOT NULL CHECK (jsonb_typeof(required_ku_ids_json) = 'array'
                                                 AND jsonb_array_length(required_ku_ids_json) >= 1),
  options_json             JSONB NOT NULL CHECK (jsonb_typeof(options_json) = 'array'
                                                 AND jsonb_array_length(options_json) BETWEEN 3 AND 4),
  -- options_json: [{"id":"A","text":"1/3 > 1/2","maps_to_misconception_id":"<uuid>|not_taught|null"}]
  correct_option_id        TEXT NOT NULL CHECK (correct_option_id IN ('A','B','C','D')),
  not_taught_option_id     TEXT CHECK (not_taught_option_id IN ('A','B','C','D')),
  fallback_wrong_option_id TEXT CHECK (fallback_wrong_option_id IN ('A','B','C','D')),
  difficulty               SMALLINT NOT NULL DEFAULT 1 CHECK (difficulty BETWEEN 1 AND 3),
  UNIQUE (concept_id, code),
  CHECK (not_taught_option_id IS NOT NULL OR fallback_wrong_option_id IS NOT NULL),
  CHECK (not_taught_option_id IS DISTINCT FROM correct_option_id),
  CHECK (fallback_wrong_option_id IS DISTINCT FROM correct_option_id)
);
CREATE INDEX idx_quiz_items_concept ON quiz_items(concept_id);

-- (Khối B: subjects, turn_evaluations, practice_signals, analytics_events đặt ở cuối §12.2 — chưa chạy ở MVP)

-- ---------- 3. HỌC TRÒ AI "BƠ", PHIÊN, LƯỢT ----------

CREATE TABLE ai_students (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id      UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
  display_name    TEXT NOT NULL DEFAULT 'Bơ',
  persona_version TEXT NOT NULL DEFAULT 'bo-v1',
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id           UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  ai_student_id        UUID NOT NULL REFERENCES ai_students(id) ON DELETE CASCADE,
  concept_id           UUID NOT NULL REFERENCES concepts(id) ON DELETE RESTRICT,
  review_concept_id    UUID REFERENCES concepts(id) ON DELETE RESTRICT,
  class_id             UUID REFERENCES classes(id) ON DELETE SET NULL,
  content_version      TEXT NOT NULL,
  state                TEXT NOT NULL DEFAULT 'WARMUP'
                       CHECK (state IN ('WARMUP','TEACHING','CHALLENGE','QUIZ','SUMMARY',
                                        'PAUSED','SAFETY_PAUSED','ABORTED')),
  resume_state         TEXT CHECK (resume_state IN ('WARMUP','TEACHING','CHALLENGE','QUIZ','SUMMARY')),
  resume_expires_at    TIMESTAMPTZ,
  is_demo              BOOLEAN NOT NULL DEFAULT false,
  phase_step           TEXT NOT NULL DEFAULT 'NONE'
                       CHECK (phase_step IN ('NONE','CHALLENGE_ANNOUNCE','CHALLENGE_ACTIVE','TRUTH_CARD',
                                             'REINFORCE','HINT_REVIEW','QUIZ_ITEM','QUIZ_VERIFY','QUIZ_REPAIR',
                                             'QUIZ_CARD','RULE_REVIEW','TWO_CHOICES')),
  concept_state        TEXT NOT NULL DEFAULT 'NOT_TAUGHT'
                       CHECK (concept_state IN ('NOT_TAUGHT','EXPLAINING','NEEDS_EXAMPLE','TAUGHT_WRONG',
                                                'GATE_READY','CHALLENGED','CAUGHT','MISSED','REINFORCED')),
  input_mode           TEXT NOT NULL CHECK (input_mode IN ('voice_ptt','text','widget')),
  gate_timeout         BOOLEAN NOT NULL DEFAULT false,
  teaching_turn_budget SMALLINT NOT NULL DEFAULT 7 CHECK (teaching_turn_budget BETWEEN 6 AND 8),
  teaching_turns       SMALLINT NOT NULL DEFAULT 0 CHECK (teaching_turns BETWEEN 0 AND 10),
  total_turns          SMALLINT NOT NULL DEFAULT 0 CHECK (total_turns BETWEEN 0 AND 30),
  off_topic_streak     SMALLINT NOT NULL DEFAULT 0 CHECK (off_topic_streak >= 0),
  off_topic_total      SMALLINT NOT NULL DEFAULT 0 CHECK (off_topic_total >= 0),
  unclear_streak       SMALLINT NOT NULL DEFAULT 0 CHECK (unclear_streak >= 0),
  silence_streak       SMALLINT NOT NULL DEFAULT 0 CHECK (silence_streak >= 0),
  is_first_challenge   BOOLEAN NOT NULL DEFAULT true,
  support_json         JSONB NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(support_json) = 'object'), -- Bí kíp đã mở, nấc cứu trợ từng KU, bước Bơ bị bắt lỗi (§11.4.7)
  cost_vnd_accum       NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (cost_vnd_accum >= 0),
  started_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_turn_at         TIMESTAMPTZ,
  turn_lock_at         TIMESTAMPTZ,                              -- khóa 1 lượt đang xử lý (tự nhả sau 30s)
  ended_at             TIMESTAMPTZ,
  end_reason           TEXT CHECK (end_reason IN ('completed','user_exit','abandoned','idle_timeout','safety_pause','error')),
  CHECK ((ended_at IS NULL) = (end_reason IS NULL) OR state IN ('PAUSED','SAFETY_PAUSED')),
  CHECK (state <> 'PAUSED' OR (resume_state IS NOT NULL AND resume_expires_at IS NOT NULL)),
  CHECK (review_concept_id IS NULL OR review_concept_id <> concept_id)
);
CREATE UNIQUE INDEX uq_sessions_one_open ON sessions(student_id)
  WHERE state NOT IN ('PAUSED','SAFETY_PAUSED','ABORTED','SUMMARY');
CREATE UNIQUE INDEX uq_sessions_one_paused ON sessions(student_id)
  WHERE state = 'PAUSED';
CREATE INDEX idx_sessions_student_time ON sessions(student_id, started_at DESC);
CREATE INDEX idx_sessions_class ON sessions(class_id, started_at DESC) WHERE class_id IS NOT NULL;

CREATE TABLE turns (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id          UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  seq                 SMALLINT NOT NULL CHECK (seq >= 1),
  client_turn_id      UUID,
  speaker             TEXT NOT NULL CHECK (speaker IN ('kid','bo','system')),
  turn_kind           TEXT NOT NULL CHECK (turn_kind IN ('WARMUP','TEACHING','PHASE_TRANSITION','CHALLENGE_ANNOUNCE',
                                                         'CHALLENGE_ACTIVE','TRUTH_CARD','REINFORCE','QUIZ',
                                                         'QUIZ_REPAIR','NOTEBOOK_FIX','SUMMARY',
                                                         'RULE_REVIEW','TWO_CHOICES')),
  input_mode          TEXT NOT NULL CHECK (input_mode IN ('voice_ptt','text','widget','silence','none',
                                                          'tiles','mark','choice')),   -- bé lắp thẻ, chấm vở, chọn một trong hai
  masked_text         TEXT CHECK (char_length(masked_text) <= 1000),     -- đã qua PII Redactor
  widget_payload_json JSONB CHECK (
    widget_payload_json IS NULL OR (
      (widget_payload_json->>'parts')::int BETWEEN 1 AND 12
      AND (widget_payload_json->>'shaded')::int BETWEEN 0 AND (widget_payload_json->>'parts')::int)),
  stt_confidence      NUMERIC(4,3) CHECK (stt_confidence BETWEEN 0 AND 1),
  action              TEXT CHECK (action IN ('ASK_NAIVE','ASK_EXAMPLE','ECHO_CHECK','UNDERSTOOD','FAKE_FACT',
                                             'CHALLENGE_PROBE','ASK_REPEAT','REDIRECT','REFUSE_HELP','NUDGE',
                                             'SAFETY_REPLY','TRUTH_CARD','REINFORCE_PROMPT','QUIZ_EXPLAIN',
                                             'QUIZ_REACT','PHASE_INTRO','SUMMARY',
                                             'RULE_REVIEW','TWO_CHOICES')),
  stock_line_id       TEXT,
  analyzer_mode       TEXT NOT NULL DEFAULT 'none' CHECK (analyzer_mode IN ('none','sync','async')),
  eval_json           JSONB,                                           -- kết quả Analyzer/math_check; NULL + analyzer_mode='async' = đang chờ chấm
  reply_to_turn_id    UUID REFERENCES turns(id) ON DELETE CASCADE,     -- lượt bé mà Bơ/hệ thống đang trả lời
  reply_json          JSONB,                                           -- (lượt bé) sự kiện SSE đã gửi, để phát lại khi trùng client_turn_id
  pii_blocked         BOOLEAN NOT NULL DEFAULT false,
  latency_ms          INTEGER CHECK (latency_ms >= 0),
  created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  -- KHÔNG có cột audio: mặc định không lưu audio thô
  UNIQUE (session_id, seq),
  CHECK (speaker <> 'kid' OR client_turn_id IS NOT NULL),
  CHECK (speaker = 'kid' OR action IS NOT NULL),
  CHECK (input_mode <> 'widget' OR widget_payload_json IS NOT NULL)
);
CREATE UNIQUE INDEX uq_turns_client ON turns(session_id, client_turn_id) WHERE client_turn_id IS NOT NULL;
CREATE INDEX idx_turns_pending_eval ON turns(session_id, seq)
  WHERE speaker = 'kid' AND analyzer_mode = 'async' AND eval_json IS NULL;

CREATE TABLE student_memory_items (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  ai_student_id    UUID NOT NULL REFERENCES ai_students(id) ON DELETE CASCADE,
  ku_id            UUID NOT NULL REFERENCES knowledge_units(id) ON DELETE RESTRICT,
  status           TEXT NOT NULL DEFAULT 'not_taught'
                   CHECK (status IN ('not_taught','taught_correct','taught_wrong','unclear')),
  misconception_id UUID REFERENCES misconceptions(id) ON DELETE RESTRICT,
  evidence_quote   TEXT CHECK (char_length(evidence_quote) <= 200),            -- đã mask PII
  source_turn_id   UUID REFERENCES turns(id) ON DELETE SET NULL,
  updated_by                 TEXT NOT NULL DEFAULT 'analyzer'
                             CHECK (updated_by IN ('analyzer','math_check','student_notebook_fix','reinforce','quiz_repair',
                                                   'rule_builder','two_choices')),
  last_session_id            UUID REFERENCES sessions(id) ON DELETE SET NULL, -- phiên dạy gần nhất; gate chỉ tính KU của phiên hiện tại
  source_turn_seq            SMALLINT NOT NULL DEFAULT 0,                     -- upsert đơn điệu: kết quả của lượt cũ không ghi đè lượt mới
  version                    INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
  updated_at                 TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (ai_student_id, ku_id),
  CONSTRAINT memory_wrong_needs_misc CHECK ((status = 'taught_wrong') = (misconception_id IS NOT NULL))
);

CREATE TABLE challenges (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id         UUID NOT NULL UNIQUE REFERENCES sessions(id) ON DELETE CASCADE,  -- tối đa 1/phiên
  mode               TEXT NOT NULL CHECK (mode IN ('fake_fact','hint_review')),
  misconception_id   UUID REFERENCES misconceptions(id) ON DELETE RESTRICT,
  truth_card_id      UUID REFERENCES knowledge_cards(id) ON DELETE RESTRICT,
  announced          BOOLEAN NOT NULL DEFAULT false,
  kid_turns_used     SMALLINT NOT NULL DEFAULT 0 CHECK (kid_turns_used BETWEEN 0 AND 2),
  caught_level       TEXT NOT NULL DEFAULT 'na'
                     CHECK (caught_level IN ('caught_and_explained','suspected_only','missed','na')),
  reinforce_status   TEXT NOT NULL DEFAULT 'pending'
                     CHECK (reinforce_status IN ('pending','spoken','widget','skipped_low_evidence','not_required')),
  reinforce_attempts SMALLINT NOT NULL DEFAULT 0 CHECK (reinforce_attempts BETWEEN 0 AND 2),
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  resolved_at        TIMESTAMPTZ,
  CHECK (mode <> 'fake_fact'   OR misconception_id IS NOT NULL),
  CHECK (mode <> 'hint_review' OR (misconception_id IS NULL AND caught_level = 'na'
                                   AND reinforce_status IN ('pending','not_required')))
);

CREATE TABLE quiz_attempts (
  id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id                UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  quiz_item_id              UUID NOT NULL REFERENCES quiz_items(id) ON DELETE RESTRICT,
  position                  SMALLINT NOT NULL CHECK (position BETWEEN 1 AND 6),   -- 1–3 thi lần đầu, còn lại là thi lại
  is_review                 BOOLEAN NOT NULL DEFAULT false,
  is_retake                 BOOLEAN NOT NULL DEFAULT false,                       -- câu của lượt thi lại (§11.4.8)
  bo_selected_option_id     TEXT NOT NULL CHECK (bo_selected_option_id IN ('A','B','C','D')),
  correct_option_snapshot   TEXT NOT NULL CHECK (correct_option_snapshot IN ('A','B','C','D')),
  content_version_snapshot  TEXT NOT NULL,
  bo_is_correct             BOOLEAN NOT NULL,
  reason_code               TEXT NOT NULL CHECK (reason_code IN ('ALL_TAUGHT','TAUGHT_WRONG','TAUGHT_WRONG_UNMAPPED',
                                                                 'NOT_TAUGHT','UNCLEAR_AS_NOT_TAUGHT')),
  memory_snapshot_json      JSONB NOT NULL,                       -- snapshot bất biến lúc mở QUIZ
  explanation_text          TEXT CHECK (char_length(explanation_text) <= 300),
  explanation_source        TEXT NOT NULL CHECK (explanation_source IN ('quote','template','stock','llm')),
  kid_verification_signal   TEXT CHECK (kid_verification_signal IN ('correct','wrong','skipped')),
  kid_verification_accurate BOOLEAN GENERATED ALWAYS AS (
    CASE WHEN kid_verification_signal IS NULL OR kid_verification_signal = 'skipped' THEN NULL
         ELSE (kid_verification_signal = 'correct') = bo_is_correct END) STORED,
  verify_mode               TEXT NOT NULL DEFAULT 'judge' CHECK (verify_mode IN ('judge','teach_now')),
  truth_card_id             UUID REFERENCES knowledge_cards(id) ON DELETE RESTRICT,
  card_shown_at             TIMESTAMPTZ,
  repair_status             TEXT NOT NULL DEFAULT 'none'
                            CHECK (repair_status IN ('none','pending','explained','skipped')),
  repair_attempts           SMALLINT NOT NULL DEFAULT 0 CHECK (repair_attempts BETWEEN 0 AND 2),
  resolved_at               TIMESTAMPTZ,
  verified_at               TIMESTAMPTZ,
  created_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (session_id, quiz_item_id),
  UNIQUE (session_id, position)
);

-- ---------- 4. AN TOÀN, BÁO CÁO, CHI PHÍ (CORE MVP) ----------

CREATE TABLE safety_events (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id    UUID REFERENCES sessions(id) ON DELETE CASCADE,
  turn_id       UUID REFERENCES turns(id) ON DELETE CASCADE,
  stage         TEXT NOT NULL CHECK (stage IN ('input','analyzer','output')),
  level         TEXT NOT NULL CHECK (level IN ('L1','L2','L3')),
  category      TEXT NOT NULL CHECK (category IN ('pii','profanity','jailbreak','off_topic_limit','distress_signal',
                                                  'abuse_signal','output_leak','output_rule')),
  matched_rule  TEXT NOT NULL,                      -- mã luật, KHÔNG lưu nội dung gốc
  action_taken  TEXT NOT NULL CHECK (action_taken IN ('masked_blocked_llm','stock_redirect','sentence_replaced',
                                                      'parent_notified','session_paused','routed_to_safeguarding')),
  review_status TEXT NOT NULL DEFAULT 'pending'
                CHECK (review_status IN ('pending','reviewed_ok','escalated','false_positive')),
  reviewer_id   UUID REFERENCES users(id) ON DELETE SET NULL,
  notified_at   TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (level <> 'L3' OR action_taken IN ('parent_notified','session_paused','routed_to_safeguarding')),
  CHECK (category <> 'abuse_signal' OR action_taken = 'routed_to_safeguarding')  -- KHÔNG tự báo phụ huynh (§11.7.2)
);
CREATE INDEX idx_safety_pending ON safety_events(created_at) WHERE review_status = 'pending';
CREATE INDEX idx_safety_session ON safety_events(session_id);

CREATE TABLE reports (
  id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  session_id             UUID NOT NULL UNIQUE REFERENCES sessions(id) ON DELETE CASCADE,
  template_version       TEXT NOT NULL,
  status                 TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','processing','ready','partial','failed')),
  content_json           JSONB NOT NULL,
  shared_with_teacher_id UUID REFERENCES users(id) ON DELETE SET NULL,
  created_at             TIMESTAMPTZ NOT NULL DEFAULT now()
  -- Voice Note render on-demand, KHÔNG có cột audio
);
CREATE INDEX idx_reports_student_time ON reports(student_id, created_at DESC);

CREATE TABLE llm_usage (
  id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  family_id         UUID,                                           -- KHÔNG FK: giữ đối soát trần 36.000đ/hộ/tháng sau xóa
  session_id        UUID REFERENCES sessions(id) ON DELETE SET NULL,
  turn_id           UUID REFERENCES turns(id) ON DELETE SET NULL,
  component         TEXT NOT NULL CHECK (component IN ('analyzer','bo_speaker','quiz_phrasing',
                                                       'stt','tts','content_authoring','content_review','bo_chat')),
  call_mode         TEXT NOT NULL CHECK (call_mode IN ('sync','async','batch')),
  model_or_provider TEXT NOT NULL,
  tokens_in         INTEGER NOT NULL DEFAULT 0 CHECK (tokens_in >= 0),
  tokens_out        INTEGER NOT NULL DEFAULT 0 CHECK (tokens_out >= 0),
  audio_ms          INTEGER CHECK (audio_ms >= 0),
  tts_chars         INTEGER CHECK (tts_chars >= 0),
  cache_hit         BOOLEAN NOT NULL DEFAULT false,
  request_status    TEXT NOT NULL DEFAULT 'ok' CHECK (request_status IN ('ok','timeout','error','fallback')),
  latency_ms        INTEGER CHECK (latency_ms >= 0),
  cost_vnd          NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (cost_vnd >= 0),
  cost_usd          NUMERIC(12,8) CHECK (cost_usd >= 0),            -- số nhà cung cấp báo; NULL = tự ước lượng theo bảng giá
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_llm_usage_session ON llm_usage(session_id);
CREATE INDEX idx_llm_usage_family_time ON llm_usage(family_id, created_at) WHERE family_id IS NOT NULL;
CREATE INDEX idx_llm_usage_time_component ON llm_usage(created_at, component);

-- ---------- Tài liệu giáo viên tải lên và bản nháp bài học (§11.9) ----------

CREATE TABLE source_documents (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  teacher_id          UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  file_name           TEXT NOT NULL CHECK (char_length(file_name) BETWEEN 1 AND 200),
  grade               SMALLINT NOT NULL CHECK (grade BETWEEN 1 AND 12),
  textbook_series     TEXT NOT NULL
                      CHECK (textbook_series IN ('ket-noi-tri-thuc','chan-troi-sang-tao','canh-dieu','khac')),
  page_count          SMALLINT NOT NULL CHECK (page_count BETWEEN 1 AND 600),
  pages_json          JSONB NOT NULL CHECK (jsonb_typeof(pages_json) = 'array'),       -- chữ của từng trang; trang chụp thì rỗng
  lessons_json        JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(lessons_json) = 'array'),   -- [{title, from, to}]
  pdf                 BYTEA NOT NULL,
  rights_confirmed_at TIMESTAMPTZ NOT NULL,                      -- giáo viên xác nhận được dùng tài liệu và đồng ý gửi trang đã chọn cho dịch vụ AI
  created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at          TIMESTAMPTZ NOT NULL DEFAULT now() + interval '30 days'   -- tới hạn thì xóa cả dòng; bản nháp và bài đã phát hành vẫn còn
);
CREATE INDEX idx_source_documents_teacher ON source_documents (teacher_id, created_at DESC);

CREATE TABLE content_drafts (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id       UUID REFERENCES source_documents(id) ON DELETE SET NULL,
  teacher_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  grade             SMALLINT NOT NULL CHECK (grade BETWEEN 1 AND 12),
  textbook_series   TEXT NOT NULL,
  source_label      TEXT NOT NULL,                               -- tên tài liệu và trang, thành `source_ref` của thẻ
  page_from         SMALLINT NOT NULL CHECK (page_from >= 1),
  page_to           SMALLINT NOT NULL,
  status            TEXT NOT NULL DEFAULT 'generating'
                    CHECK (status IN ('generating','failed','refused','audit_failed','pending_review',
                                      'approved','published','withdrawn')),
  audit_status      TEXT CHECK (audit_status IN ('passed','failed')),
  draft_json        JSONB,                                       -- LessonDraft: phần AI soạn và giáo viên sửa
  audit_report_json JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(audit_report_json) = 'array'),
  review_json       JSONB CHECK (jsonb_typeof(review_json) = 'array'),   -- ghi chú của lượt AI soát; NULL là chưa soát được
  refusal_code      TEXT CHECK (refusal_code IN ('not_math','above_primary','no_lesson')),   -- trang không soạn được
  refusal_note      TEXT CHECK (char_length(refusal_note) <= 300),   -- AI thấy các trang đó viết về cái gì
  ai_version        TEXT CHECK (char_length(ai_version) <= 200),     -- model và mã lời dặn; `mock-` là AI giả lập
  request_note      TEXT CHECK (char_length(request_note) <= 500),   -- lý do trả lại, gửi cho AI soạn lại
  reviewed_by       UUID REFERENCES users(id) ON DELETE RESTRICT,
  reviewed_at       TIMESTAMPTZ,
  published_topic_id UUID REFERENCES topics(id) ON DELETE SET NULL,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (page_to BETWEEN page_from AND page_from + 11),
  CHECK (status NOT IN ('approved','published')
         OR (audit_status = 'passed' AND reviewed_by IS NOT NULL AND draft_json IS NOT NULL))
);
CREATE INDEX idx_content_drafts_teacher ON content_drafts (teacher_id, created_at DESC);
CREATE INDEX idx_content_drafts_queue ON content_drafts (updated_at) WHERE status = 'approved';

CREATE TABLE draft_reports (                                     -- giáo viên bấm "Báo lỗi" ở một phần của bản nháp
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  draft_id          UUID REFERENCES content_drafts(id) ON DELETE SET NULL,
  teacher_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  part              SMALLINT NOT NULL CHECK (part BETWEEN 0 AND 4),   -- 0 là cả bài
  kind              TEXT NOT NULL CHECK (kind IN ('wrong_math','unclear','off_page','false_alarm','too_hard','other')),
  note              TEXT CHECK (char_length(note) <= 500),
  snapshot_json     JSONB NOT NULL CHECK (jsonb_typeof(snapshot_json) = 'object'),   -- nội dung phần đó lúc báo, để sửa theo đợt
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  resolved_at       TIMESTAMPTZ
);
CREATE INDEX idx_draft_reports_open ON draft_reports (created_at) WHERE resolved_at IS NULL;
CREATE INDEX idx_draft_reports_draft ON draft_reports (draft_id);

-- ---------- Trò chuyện với Bơ (§11.10) ----------

CREATE TABLE bo_knowledge (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  ai_student_id    UUID NOT NULL REFERENCES ai_students(id) ON DELETE CASCADE,
  source           TEXT NOT NULL CHECK (source IN ('lesson','chat')),
  ku_id            UUID REFERENCES knowledge_units(id) ON DELETE RESTRICT,
  topic            TEXT NOT NULL CHECK (char_length(topic) BETWEEN 1 AND 160),
  content          TEXT NOT NULL CHECK (char_length(content) BETWEEN 1 AND 240),  -- một câu ngắn; lời bé thì đã che thông tin riêng
  status           TEXT NOT NULL CHECK (status IN ('verified','checked','unverified')),
                   -- verified: nội dung bài học · checked: code đã tính lại phép toán · unverified: bé kể, chưa ai kiểm
  embedding        vector(1024) NOT NULL,
  embed_model      TEXT NOT NULL,                                -- đổi model thì tính lại vector
  learned_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  review_count     SMALLINT NOT NULL DEFAULT 0 CHECK (review_count >= 0),
  stability_days   SMALLINT NOT NULL DEFAULT 2 CHECK (stability_days BETWEEN 1 AND 60),  -- số ngày Bơ còn nhớ rõ
  UNIQUE (ai_student_id, ku_id),
  CHECK ((source = 'lesson') = (ku_id IS NOT NULL)),
  CHECK (source <> 'lesson' OR status = 'verified')
);
CREATE INDEX idx_bo_knowledge_owner ON bo_knowledge (ai_student_id);  -- mỗi Bơ vài chục tới vài trăm dòng: quét đúng, không cần HNSW

CREATE TABLE bo_chats (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  ai_student_id  UUID NOT NULL UNIQUE REFERENCES ai_students(id) ON DELETE CASCADE,   -- mỗi Bơ một cuộc trò chuyện kéo dài
  standing_json  JSONB,                                          -- câu Bơ vừa khẳng định; `wrong` = còn nợ Thẻ Sự Thật
  turn_lock_at   TIMESTAMPTZ,
  last_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE chat_messages (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  chat_id       UUID NOT NULL REFERENCES bo_chats(id) ON DELETE CASCADE,
  seq           INTEGER NOT NULL CHECK (seq >= 1),
  client_id     UUID,
  speaker       TEXT NOT NULL CHECK (speaker IN ('kid','bo','card')),
  input_mode    TEXT NOT NULL DEFAULT 'none' CHECK (input_mode IN ('text','voice','none')),
  masked_text   TEXT CHECK (char_length(masked_text) <= 1000),   -- đã qua bộ lọc; NULL sau hạn lưu
  intent        TEXT CHECK (intent IN ('ask','teach','reject','agree','small_talk','blocked')),
  knowledge_id  UUID REFERENCES bo_knowledge(id) ON DELETE SET NULL,
  truth_card_id UUID REFERENCES knowledge_cards(id) ON DELETE RESTRICT,
  reply_json    JSONB,                                           -- (tin của bé) câu trả lời đã gửi, để phát lại khi mạng rớt
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (chat_id, seq),
  CHECK (speaker <> 'kid' OR client_id IS NOT NULL),
  CHECK ((speaker = 'card') = (truth_card_id IS NOT NULL))
);
CREATE UNIQUE INDEX uq_chat_messages_client ON chat_messages (chat_id, client_id) WHERE client_id IS NOT NULL;

ALTER TABLE safety_events ADD COLUMN chat_message_id UUID REFERENCES chat_messages(id) ON DELETE CASCADE;

-- Mức trần và công tắc quản trị viên chỉnh lúc chạy (§11.10.6). Thiếu dòng thì dùng giá trị trong .env
CREATE TABLE app_settings (
  key        TEXT PRIMARY KEY CHECK (key IN ('chat_enabled','chat_daily_turns','family_monthly_cap_vnd','system_monthly_cap_vnd')),
  value_json JSONB NOT NULL,
  updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Sao và đồ của Bơ (§11.4.9). Mỗi việc học một dòng nên không phát sao hai lần; số sao còn lại = tổng `amount` - tổng `price`
CREATE TABLE bo_stars (
  ai_student_id UUID NOT NULL REFERENCES ai_students(id) ON DELETE CASCADE,
  reason        TEXT NOT NULL CHECK (reason ~ '^(ku|keep|catch|pass):' AND char_length(reason) <= 200),  -- mã nội dung, không có lời bé
  amount        SMALLINT NOT NULL CHECK (amount > 0),
  session_id    UUID REFERENCES sessions(id) ON DELETE SET NULL,   -- buổi học vừa mang sao về; NULL = nhờ ôn lúc trò chuyện
  earned_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (ai_student_id, reason)
);

CREATE TABLE bo_items (
  ai_student_id UUID NOT NULL REFERENCES ai_students(id) ON DELETE CASCADE,
  item          TEXT NOT NULL CHECK (item ~ '^(mu|kinh|co|choi)-[a-z-]{1,30}$'),
  price         SMALLINT NOT NULL CHECK (price >= 0),              -- giá lúc đổi: sau này đổi giá thì sao cũ không lệch
  worn          BOOLEAN NOT NULL DEFAULT false,
  bought_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (ai_student_id, item)
);
CREATE UNIQUE INDEX uq_bo_items_worn ON bo_items (ai_student_id, split_part(item, '-', 1)) WHERE worn;  -- mỗi chỗ một món
