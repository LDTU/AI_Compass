/** Dữ liệu của màn soạn bài từ tài liệu (§13.14). Tách khỏi `schemas.ts` để màn học của bé không phải tải. */
import * as z from "zod/mini";

export const STATUSES = ["generating", "failed", "refused", "audit_failed", "pending_review", "approved", "published", "withdrawn"] as const;
export type DraftStatus = (typeof STATUSES)[number];

const documentRow = z.object({
  document_id: z.string(), file_name: z.string(), grade: z.number(), page_count: z.number(), expires_at: z.string(),
});
export type DocumentRow = z.infer<typeof documentRow>;

export const documentInfo = z.extend(documentRow, {
  lessons: z.array(z.object({ title: z.string(), from: z.number(), to: z.number() })),
  scanned_pages: z.array(z.number()),
  ai_mock: z.boolean(),
});
export type DocumentInfo = z.infer<typeof documentInfo>;

const draftRow = z.object({
  draft_id: z.string(), document_id: z.nullable(z.string()), status: z.enum(STATUSES), title: z.nullable(z.string()),
  source_label: z.string(), page_from: z.number(), page_to: z.number(), updated_at: z.string(),
});
export type DraftRow = z.infer<typeof draftRow>;

const part = z.object({
  page: z.nullish(z.number()), title: z.string(), goal: z.string(), question: z.string(), hint: z.string(), at_home: z.string(), rule: z.string(),
  secret_words: z.array(z.string()), example: z.string(), trap: z.nullable(z.string()),
  mistake: z.object({ says: z.string(), try_it: z.string(), right: z.string(), wrong: z.string() }),
  lie: z.object({ says: z.string(), problem: z.string(), right: z.nullish(z.string()), steps: z.array(z.string()), wrong_step: z.number() }),
  quiz: z.array(z.object({ text: z.string(), solve: z.nullish(z.string()), correct: z.string(), wrong: z.string() })),
  builder: z.nullable(z.object({
    frame: z.string(), slots: z.array(z.array(z.string())), right: z.array(z.number()), mistake: z.array(z.number()),
    right_sum: z.nullable(z.string()), mistake_sum: z.nullable(z.string()),
  })),
});
export type Part = z.infer<typeof part>;

const lesson = z.object({ title: z.string(), opening: z.string(), parts: z.array(part) });
export type Lesson = z.infer<typeof lesson>;

export const draftInfo = z.extend(draftRow, {
  draft: z.nullable(lesson),
  findings: z.array(z.object({ rule: z.string(), part: z.nullable(z.number()), message: z.string(), blocking: z.boolean() })),
  review: z.nullable(z.array(z.object({ part: z.number(), field: z.string(), message: z.string() }))),
  refusal: z.nullable(z.object({ code: z.enum(["not_math", "above_primary", "no_lesson"]), note: z.nullable(z.string()) })),
  mock: z.boolean(),
  concept_code: z.nullish(z.string()),
});
export type DraftInfo = z.infer<typeof draftInfo>;
export type Finding = DraftInfo["findings"][number];
export type Note = NonNullable<DraftInfo["review"]>[number];
export const REPORT_KINDS = ["wrong_math", "unclear", "off_page", "false_alarm", "too_hard", "other"] as const;
export type ReportKind = (typeof REPORT_KINDS)[number];

export const shelf = z.object({ documents: z.array(documentRow), drafts: z.array(draftRow), ai_mock: z.boolean() });

export const MAX_MB = 40;
export const MAX_PAGES = 12;

/** Vì sao khoảng trang này chưa soạn được, hoặc null. */
export function pageProblem(from: number, to: number, count: number): "outside" | "limit" | null {
  if (![from, to].every(Number.isInteger) || from > to || to - from >= MAX_PAGES) return "limit";
  return from < 1 || to > count ? "outside" : null;
}

/** Ô nhập của một phần: đường dẫn trong dữ liệu, độ dài tối đa (khớp `api/app/authoring/draft.py`). */
export const PART_FIELDS = {
  knowledge: [["title", 160], ["rule", 300], ["example", 300], ["trap", 200], ["secret_words", 330], ["goal", 240], ["question", 160], ["hint", 200], ["at_home", 200]],
  wrongs: [["mistake.says", 200], ["mistake.try_it", 220], ["mistake.right", 100], ["mistake.wrong", 100], ["lie.problem", 120], ["lie.right", 120], ["lie.steps", 610], ["lie.says", 200], ["lie.wrong_step", 1]],
} as const;
export type PartField = (typeof PART_FIELDS)["knowledge" | "wrongs"][number][0];

type Tree = Record<string, unknown>;
/** Giá trị trong ô nhập: danh sách thì mỗi dòng một mục. */
export function readField(p: Part, path: PartField): string {
  const value = path.split(".").reduce<unknown>((node, key) => (node as Tree)[key], p);
  return Array.isArray(value) ? value.join("\n") : value == null ? "" : String(value);
}

const OPTIONAL: string[] = ["trap", "lie.right"];
const linesOf = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);

export function writeField(p: Part, path: PartField, text: string): Part {
  const next = structuredClone(p);
  const keys = path.split(".");
  const last = keys.pop()!;
  const node = keys.reduce<Tree>((n, key) => n[key] as Tree, next);
  node[last] = path === "secret_words" || path === "lie.steps" ? linesOf(text) : path === "lie.wrong_step" ? Number(text) : OPTIONAL.includes(path) ? text.trim() || null : text;
  return next;
}

export const QUIZ_FIELDS = [["text", 200, 2], ["solve", 160, 1], ["correct", 120, 1], ["wrong", 120, 1]] as const;

/** Ô nào chưa gửi được, để báo ngay cạnh ô đó thay vì đợi server từ chối. */
export function partProblems(p: Part): Partial<Record<string, "empty" | "count" | "step">> {
  const out: Partial<Record<string, "empty" | "count" | "step">> = {};
  for (const [path] of [...PART_FIELDS.knowledge, ...PART_FIELDS.wrongs]) {
    if (![...OPTIONAL, "secret_words"].includes(path) && !readField(p, path).trim()) out[path] = "empty";
  }
  const { steps, wrong_step } = p.lie;
  if (steps.length < 2 || steps.length > 5) out["lie.steps"] = "count";
  if (!Number.isInteger(wrong_step) || wrong_step < 1 || wrong_step > steps.length) out["lie.wrong_step"] = "step";
  p.quiz.forEach((q, i) => (["text", "correct", "wrong"] as const).forEach((k) => { if (!q[k].trim()) out[`quiz.${i}.${k}`] = "empty"; }));
  return out;
}

/** Câu quy tắc với các thẻ đã đặt vào chỗ trống. */
export const placed = (b: NonNullable<Part["builder"]>, pick: number[]) =>
  b.frame.replace(/\{(\d)\}/g, (_, n: string) => b.slots[Number(n) - 1]?.[pick[Number(n) - 1]! - 1] ?? "…");
