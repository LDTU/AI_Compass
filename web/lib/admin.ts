/** Số liệu chi phí cho quản trị viên (kế hoạch §11.10.6). */
import * as z from "zod/mini";

const sums = { calls: z.number(), tokens_in: z.number(), tokens_out: z.number(), errors: z.number(), latency_ms: z.nullable(z.number()), cost_vnd: z.number() };
export const limits = z.object({ chat_enabled: z.boolean(), chat_daily_turns: z.number(), family_monthly_cap_vnd: z.number(), system_monthly_cap_vnd: z.number() });
export type Limits = z.infer<typeof limits>;
export const savedLimits = z.object({ limits });

export const costs = z.object({
  today_vnd: z.number(),
  month_vnd: z.number(),
  last_month_vnd: z.number(),
  forecast_vnd: z.nullable(z.number()),
  total_vnd: z.number(),
  units: z.object({ chat: z.number(), lesson: z.number(), authoring: z.number() }),
  range: z.object(sums),
  by_day: z.array(z.object({ date: z.string(), costs: z.record(z.string(), z.number()), tokens: z.number() })),
  by_model: z.array(z.object({ component: z.string(), model_or_provider: z.string(), ...sums })),
  families: z.array(z.object({ code: z.string(), calls: z.number(), cost_vnd: z.number() })),
  activity: z.object({ children_today: z.number(), messages_today: z.number(), voice_today: z.number(), notes: z.number() }),
  limits,
  has_key: z.boolean(),
  lesson_mock: z.boolean(),
  usd_vnd: z.number(),
});
export type Costs = z.infer<typeof costs>;

/** Thứ tự cố định: màu đi theo việc, không theo hạng. */
export const GROUPS = [
  { id: "chat", parts: ["bo_chat"], color: "bg-bo-600" },
  { id: "lesson", parts: ["analyzer", "bo_speaker", "quiz_phrasing"], color: "bg-detective-600" },
  { id: "authoring", parts: ["content_authoring", "content_review"], color: "bg-chart-3" },
  { id: "voice", parts: ["stt", "tts"], color: "bg-truth-600" },
] as const;

export const split = (costs: Record<string, number>) => GROUPS.map((g) => ({ ...g, vnd: g.parts.reduce((sum, p) => sum + (costs[p] ?? 0), 0) }));

/** Tiền của từng việc trong khoảng đang xem; `units` là số buổi học, lượt trò chuyện, bài đã soạn. */
export function byWork({ by_model, units }: Pick<Costs, "by_model" | "units">) {
  const total = by_model.reduce((sum, m) => sum + m.cost_vnd, 0);
  return GROUPS.map((g) => {
    const rows = by_model.filter((m) => (g.parts as readonly string[]).includes(m.component));
    const vnd = rows.reduce((sum, m) => sum + m.cost_vnd, 0);
    const times = g.id === "voice" ? 0 : units[g.id];
    return { id: g.id, color: g.color, calls: rows.reduce((sum, m) => sum + m.calls, 0), vnd, share: total ? vnd / total : 0, times, each: times ? vnd / times : null };
  }).filter((g) => g.calls > 0);
}

/** Vạch trên cùng của trục: số tròn gần nhất không nhỏ hơn cột cao nhất. */
export function niceTop(max: number): number {
  if (max <= 0) return 1;
  const unit = 10 ** Math.floor(Math.log10(max));
  return [1, 2, 4, 5, 10].map((k) => k * unit).find((top) => top >= max)!;
}

const account = { user_id: z.string(), name: z.string(), contact: z.string(), joined_at: z.string(), locked: z.boolean() };
const teacher = z.object({ ...account, classes: z.array(z.object({ name: z.string(), grade: z.number(), students: z.number() })), lessons: z.record(z.string(), z.number()) });
const child = z.object({ sessions: z.number(), last_at: z.nullable(z.string()), classes: z.array(z.string()), agreed: z.boolean(), deletion_due_at: z.nullable(z.string()) });
const parent = z.object({ ...account, code: z.string(), month_vnd: z.number(), children: z.array(child) });
export const teachers = z.object({ total: z.number(), people: z.array(teacher) });
export const parents = z.object({ total: z.number(), people: z.array(parent) });
export const lockState = z.object({ locked: z.boolean() });
export type Teacher = z.infer<typeof teacher>;
export type Parent = z.infer<typeof parent>;
export type Child = z.infer<typeof child>;

/** Bài còn phải làm gì đó mới tới được lớp; bài đã thu hồi hoặc AI từ chối thì không kể. */
const UNFINISHED = ["generating", "failed", "audit_failed", "pending_review", "approved"];
export const lessonCounts = (lessons: Teacher["lessons"]) => ({
  live: lessons.published ?? 0,
  waiting: UNFINISHED.reduce((sum, status) => sum + (lessons[status] ?? 0), 0),
});
