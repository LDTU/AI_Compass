/** Số liệu chi phí cho quản trị viên (kế hoạch §11.10.6). */
import * as z from "zod/mini";

const sums = { calls: z.number(), tokens_in: z.number(), tokens_out: z.number(), errors: z.number(), latency_ms: z.nullable(z.number()), cost_vnd: z.number() };
export const limits = z.object({ chat_enabled: z.boolean(), chat_daily_turns: z.number(), family_monthly_cap_vnd: z.number(), system_monthly_cap_vnd: z.number() });
export type Limits = z.infer<typeof limits>;
export const savedLimits = z.object({ limits });

export const costs = z.object({
  today_vnd: z.number(),
  month_vnd: z.number(),
  range: z.object(sums),
  by_day: z.array(z.object({ date: z.string(), costs: z.record(z.string(), z.number()), tokens: z.number() })),
  by_model: z.array(z.object({ component: z.string(), model_or_provider: z.string(), ...sums })),
  families: z.array(z.object({ code: z.string(), calls: z.number(), cost_vnd: z.number() })),
  activity: z.object({ children_today: z.number(), messages_today: z.number(), voice_today: z.number(), notes: z.number() }),
  limits,
  has_key: z.boolean(),
  openrouter: z.nullable(z.object({ usage: z.number(), limit: z.nullable(z.number()), limit_remaining: z.nullable(z.number()) })),
});
export type Costs = z.infer<typeof costs>;

/** Thứ tự cố định: màu đi theo việc, không theo hạng. */
export const GROUPS = [
  { id: "chat", parts: ["bo_chat"], color: "bg-bo-600" },
  { id: "lesson", parts: ["analyzer", "bo_speaker", "quiz_phrasing"], color: "bg-detective-600" },
  { id: "authoring", parts: ["content_authoring"], color: "bg-chart-3" },
  { id: "voice", parts: ["stt", "tts"], color: "bg-truth-600" },
] as const;

export const split = (costs: Record<string, number>) => GROUPS.map((g) => ({ ...g, vnd: g.parts.reduce((sum, p) => sum + (costs[p] ?? 0), 0) }));

/** Vạch trên cùng của trục: số tròn gần nhất không nhỏ hơn cột cao nhất. */
export function niceTop(max: number): number {
  if (max <= 0) return 1;
  const unit = 10 ** Math.floor(Math.log10(max));
  return [1, 2, 4, 5, 10].map((k) => k * unit).find((top) => top >= max)!;
}
