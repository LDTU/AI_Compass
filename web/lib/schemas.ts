/** Hình dạng dữ liệu API (kế hoạch §13). Zod chặn sớm khi backend và web lệch nhau.
 * Dùng bản `mini` để /learn không vượt ngân sách JS; form của phụ huynh mới cần Zod đầy đủ. */
import * as z from "zod/mini";

const fractionWidget = z.object({ parts: z.number(), target_shaded: z.optional(z.number()) });

export const noteDisplay = z.enum(["chua_hoc", "dang_mo", "bo_da_hieu"]);
export type NoteDisplay = z.infer<typeof noteDisplay>;

export const note = z.object({
  ku_code: z.string(),
  title: z.string(),
  display: noteDisplay,
  quote: z.nullable(z.string()),
  hint_text: z.string(),
  /** Phép tính Bơ làm ra nếu theo đúng điều đang nhớ */
  applied: z.nullable(z.string()),
  has_guide: z.boolean(),
});
export type Note = z.infer<typeof note>;

export const spoken = z.object({ text: z.string(), audio_ref: z.nullish(z.string()) });
export type Spoken = z.infer<typeof spoken>;

export const truthCard = z.object({
  card_code: z.string(),
  rule_text: z.string(),
  example_text: z.string(),
  common_trap: z.nullish(z.string()),
  source_ref: z.string(),
  audio_ref: z.string(),
  reinforce_widget: z.nullable(fractionWidget),
});
export type TruthCardData = z.infer<typeof truthCard>;

const builder = z.object({
  ku_code: z.string(),
  title: z.string(),
  frame: z.string(),
  slots: z.array(z.object({ id: z.string(), options: z.array(z.object({ id: z.string(), text: z.string() })) })),
});
export type Builder = z.infer<typeof builder>;

/** Câu Bơ nói sai. `work` là bài Bơ làm trong vở; bước sai chỉ có sau khi bé đã khoanh trúng. */
const fakeFact = z.extend(spoken, {
  work: z.nullable(z.object({ problem: z.string(), steps: z.array(z.string()) })),
  marked_step: z.nullable(z.number()),
});
export type FakeFact = z.infer<typeof fakeFact>;

/** Phần đổi theo từng bước, có trong mọi câu trả lời của phần Dạy Bơ và Bắt lỗi. */
const live = {
  fake_fact: z.nullable(fakeFact),
  can_skip_reinforce: z.boolean(),
  can_start_exam: z.boolean(),
  choices: z.nullable(z.array(z.object({ id: z.enum(["a", "b"]), text: z.string() }))),
};

export const quizItem = z.object({
  item_id: z.string(),
  position: z.number(),
  is_review: z.boolean(),
  is_retake: z.boolean(),
  question_text: z.string(),
  options: z.array(z.object({ id: z.string(), text: z.string() })),
  bo_answer: z.object({ option_id: z.string(), explanation: z.string() }),
  verify_mode: z.enum(["judge", "teach_now"]),
  signal: z.nullable(z.enum(["correct", "wrong", "skipped"])),
  resolved: z.boolean(),
  correct_option_id: z.nullable(z.string()),
});
export type QuizItemData = z.infer<typeof quizItem>;
const quiz = z.object({ items: z.array(quizItem) });

const exam = z.object({ passed: z.boolean(), can_retake: z.boolean(), bo_level: z.number(), level_up: z.boolean() });
export type Exam = z.infer<typeof exam>;

const radarSpot = z.object({
  title: z.string(),
  heard: z.nullable(z.string()),
  quote: z.nullable(z.string()),
  by_tiles: z.boolean(),
  truth: z.nullable(z.string()),
  fixed: z.boolean(),
  learn_together: z.boolean(),
});
export type RadarSpot = z.infer<typeof radarSpot>;

export const summary = z.object({
  text: z.string(),
  closing: spoken,
  notebook: z.array(note),
  ai_lesson: z.nullable(z.extend(spoken, { code: z.string() })),
  quiz: z.object({ bo_correct: z.number(), total: z.number() }),
  exam,
  stars: z.optional(z.nullable(z.number())),
  /** Chỉ phiên trình diễn mới có */
  demo_radar: z.nullable(z.array(radarSpot)),
});
export type Summary = z.infer<typeof summary>;

export const phase = z.enum(["WARMUP", "TEACHING", "CHALLENGE", "QUIZ", "SUMMARY", "PAUSED", "SAFETY_PAUSED", "ABORTED"]);
export type Phase = z.infer<typeof phase>;

export const session = z.object({
  session_id: z.string(),
  resumed: z.boolean(),
  is_demo: z.boolean(),
  nickname: z.string(),
  state: phase,
  phase_step: z.string(),
  input_mode: z.enum(["voice_ptt", "text", "widget"]),
  concept: z.object({ code: z.string(), name: z.string(), draws: z.boolean() }),
  is_first_challenge: z.boolean(),
  notebook: z.array(note),
  opening: z.extend(spoken, { widget_suggest: z.nullable(fractionWidget) }),
  bo_lines: z.array(spoken),
  builders: z.array(builder),
  ...live,
  truth_card: z.nullable(truthCard),
  quiz: z.nullable(quiz),
  summary: z.nullable(summary),
  warnings: z.array(z.string()),
});
export type Session = z.infer<typeof session>;

export const doneEvent = z.object({
  state: phase,
  phase_step: z.string(),
  action: z.string(),
  notebook: z.array(note),
  ui_hint: z.nullable(z.string()),
  ...live,
  more_cards: z.array(truthCard),
  quiz: z.nullable(quiz),
});
export type DoneEvent = z.infer<typeof doneEvent>;

export const quizOpened = z.object({ state: phase, phase_step: z.string(), items: z.array(quizItem), bo_reply: z.optional(spoken) });

export const verified = z.object({
  next: z.string(),
  truth_card: z.nullable(truthCard),
  bo_reply: spoken,
  state: phase,
  phase_step: z.string(),
  item: quizItem,
});

export const eventResult = z.object({
  next_action: z.string(),
  bo_reply: z.nullable(spoken),
  truth_card: z.nullable(truthCard),
  state: phase,
  phase_step: z.string(),
  quiz: z.optional(quiz),
});

/** Nút bấm của phần Dạy Bơ */
export const taught = z.object({
  state: phase, phase_step: z.string(), bo_lines: z.array(spoken), notebook: z.array(note), truth_card: z.nullable(truthCard), ...live,
});

export const ended = z.object({
  state: phase,
  truth_card: z.nullable(truthCard),
  more_cards: z.array(truthCard),
  summary: z.nullable(summary),
  report: z.nullable(z.object({ report_id: z.string(), status: z.string() })),
});

export const forgotten = z.object({ bo_reply: spoken, notebook: z.array(note) });

// ---------- Tài khoản ----------

export const scope = z.enum(["app_use", "voice_stt", "teacher_csv_share"]);
export type Scope = z.infer<typeof scope>;

export const auth = z.object({
  access_token: z.string(),
  expires_in: z.number(),
  role: z.enum(["parent", "teacher", "student", "admin"]),
  /** `wears`: đồ Bơ đang mặc, chỉ hồ sơ bé mới có */
  profile: z.object({ user_id: z.string(), nickname: z.string(), wears: z.optional(z.array(z.string())) }),
  consents_active: z.optional(z.array(z.string())),
});
export type Auth = z.infer<typeof auth>;

export const child = z.object({
  student_id: z.string(),
  nickname: z.string(),
  birth_year: z.nullable(z.number()),
  relationship: z.enum(["mother", "father", "guardian", "other"]),
  has_pin: z.boolean(),
  has_real_name: z.boolean(),
  consents_active: z.array(z.string()),
  classes: z.array(z.object({ class_id: z.string(), name: z.string(), invite_code: z.string(), teacher_name: z.string(), recipient_name: z.string(), shared: z.boolean() })),
  deletion_due_at: z.nullish(z.string()),
  safety_notice: z.nullish(z.object({ text: z.string(), helpline: z.string() })), // con nói điều đáng lo lúc trò chuyện với Bơ
});
export type Child = z.infer<typeof child>;

export const consentList = z.object({
  policy_version: z.string(),
  consents: z.array(
    z.object({
      id: z.string(),
      scope: z.string(),
      recipient_name: z.nullable(z.string()),
      policy_version: z.string(),
      parent_consent_at: z.string(),
      child_assent_at: z.nullable(z.string()),
    }),
  ),
  deletion_due_at: z.nullable(z.string()),
});

export const schoolClass = z.object({
  class_id: z.string(),
  name: z.string(),
  grade: z.number(),
  invite_code: z.string(),
  assigned_concept_code: z.nullable(z.string()),
  student_count: z.number(),
});
export type SchoolClass = z.infer<typeof schoolClass>;

export const topics = z.object({
  topics: z.array(
    z.object({
      code: z.string(),
      name: z.string(),
      is_draft: z.boolean(),
      from_teacher: z.boolean(),
      concepts: z.array(
        z.object({ code: z.string(), name: z.string(), order: z.number(), available: z.boolean(), practice_level: z.optional(noteDisplay), passed: z.optional(z.boolean()) }),
      ),
    }),
  ),
  bo_level: z.nullish(z.number()), // chỉ tài khoản bé
  assigned: z.array(z.string()), // bài các lớp của bé đang giao
});

export const report = z.object({
  report_id: z.string(),
  status: z.string(),
  studied_at: z.string(),
  voice_note_available: z.boolean(),
  disclaimer: z.string(),
  content: z.nullable(
    z.object({
      nickname: z.string(),
      concept: z.object({ code: z.string(), name: z.string() }),
      duration_minutes: z.number(),
      completed: z.boolean(),
      practice_signal: z.object({ level: noteDisplay, units: z.array(z.object({ title: z.string(), display: noteDisplay })) }),
      strengths: z.array(z.string()),
      needs_practice: z.array(z.string()),
      // Báo cáo viết trước report-v3 không có hai mục này
      mix_ups: z.nullish(z.array(z.object({ title: z.string(), heard: z.nullable(z.string()), truth: z.nullable(z.string()) }))),
      fixed_in_session: z.nullish(z.array(z.string())),
      radar: z.nullish(z.array(radarSpot)), // từ report-v4; lời cũ quá hạn thì đã xóa
      ai_check_skill: z.object({
        challenge: z.string(),
        quiz_verification: z.object({ accurate: z.number(), total: z.number() }),
      }),
      evidence_notes: z.array(z.string()),
      uncertainty_note: z.string(),
      suggested_next: z.string(),
      ai_lesson: z.nullable(z.object({ text: z.string() })),
      safety_notice: z.nullable(z.object({ text: z.string(), helpline: z.string() })),
    }),
  ),
});
export type Report = z.infer<typeof report>;
