/** Góc của Bơ: đọc, đổi đồ, mặc đồ. Tách khỏi `schemas.ts` vì /learn không cần (trần JS). */
import * as z from "zod/mini";
import { get, patch, post } from "./api";
import { getAuth, KEY } from "./auth";

const schema = z.object({
  level: z.number(),
  stars: z.number(),
  knowledge: z.object({ total: z.number(), sure: z.number(), fuzzy: z.number(), forgotten: z.number(), told: z.number() }),
  lessons: z.array(z.object({ code: z.string(), name: z.string(), learned: z.number(), total: z.number(), passed: z.boolean() })),
  counts: z.object({ passed: z.number(), caught: z.number(), sessions: z.number(), reviews: z.number() }),
  items: z.array(z.object({ code: z.string(), slot: z.string(), price: z.number(), owned: z.boolean(), worn: z.boolean() })),
  earning: z.object({ learned: z.number(), kept: z.number(), caught: z.number(), passed: z.number() }),
});
export type Corner = z.infer<typeof schema>;
export type Item = Corner["items"][number];

export const wornIn = (corner: Corner) => corner.items.filter((i) => i.worn).map((i) => i.code);

/** Ghi đồ đang mặc vào hồ sơ đang mở để Bơ ở màn khác mặc y vậy, không phải hỏi máy chủ. */
function keep(corner: Corner): Corner {
  const me = getAuth();
  if (!me) return corner;
  me.profile.wears = wornIn(corner);
  try {
    for (const box of [sessionStorage, localStorage]) {
      const saved = JSON.parse(box.getItem(KEY) ?? "null");
      if (saved?.profile.user_id === me.profile.user_id) box.setItem(KEY, JSON.stringify({ ...saved, profile: me.profile }));
    }
  } catch {
    // vẫn đúng trong tab này
  }
  return corner;
}

export const look = () => get(schema, "/bo").then(keep);
export const buy = (item: string) => post(schema, "/bo/items", { item }).then(keep);
export const wear = (item: string, worn: boolean) => patch(schema, `/bo/items/${item}`, { worn }).then(keep);
