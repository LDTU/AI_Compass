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

export const quizItem = z.object({
  item_id: z.string(),
  position: z.number(),
  is_review: z.boolean(),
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

export const summary = z.object({
  text: z.string(),
  closing: spoken,
  notebook: z.array(note),
  ai_lesson: z.nullable(z.extend(spoken, { code: z.string() })),
  quiz: z.object({ bo_correct: z.number(), total: z.number() }),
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
  concept: z.object({ code: z.string(), name: z.string() }),
  is_first_challenge: z.boolean(),
  notebook: z.array(note),
  opening: z.extend(spoken, { widget_suggest: z.nullable(fractionWidget) }),
  bo_lines: z.array(spoken),
  fake_fact: z.nullable(spoken),
  truth_card: z.nullable(truthCard),
  can_skip_reinforce: z.boolean(),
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
  fake_fact: z.nullable(spoken),
  can_skip_reinforce: z.boolean(),
  quiz: z.nullable(quiz),
});
export type DoneEvent = z.infer<typeof doneEvent>;

export const quizOpened = z.object({ state: phase, phase_step: z.string(), items: z.array(quizItem) });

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

export const ended = z.object({
  state: phase,
  truth_card: z.nullable(truthCard),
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
  role: z.enum(["parent", "teacher", "student"]),
  profile: z.object({ user_id: z.string(), nickname: z.string() }),
  consents_active: z.optional(z.array(z.string())),
});
export type Auth = z.infer<typeof auth>;

export const child = z.object({
  student_id: z.string(),
  nickname: z.string(),
  birth_year: z.nullable(z.number()),
  has_pin: z.boolean(),
  consents_active: z.array(z.string()),
  classes: z.array(z.object({ name: z.string(), invite_code: z.string() })),
  deletion_due_at: z.nullish(z.string()),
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
  student_count: z.number(),
});

export const topics = z.object({
  topics: z.array(
    z.object({
      code: z.string(),
      name: z.string(),
      is_draft: z.boolean(),
      concepts: z.array(
        z.object({ code: z.string(), name: z.string(), order: z.number(), available: z.boolean(), practice_level: z.optional(noteDisplay) }),
      ),
    }),
  ),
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
