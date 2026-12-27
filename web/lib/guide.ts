/** Bí kíp mực tàng hình (§11.5.6). Tách khỏi `schemas.ts` vì chỉ tải khi bé mở Bí kíp. */
import * as z from "zod/mini";
import { post } from "./api";

const guide = z.object({
  ku_code: z.string(),
  title: z.string(),
  rule_text: z.string(),
  secret_words: z.array(z.string()),
  example_text: z.string(),
  source_ref: z.string(),
  audio_ref: z.string(),
});
export type Guide = z.infer<typeof guide>;

export const loadGuide = (session: string, ku: string) => post(guide, `/sessions/${session}/guide/${ku}`);

/** Cắt câu tại các chữ mực tàng hình: phần tử lẻ là chữ ẩn. */
export function inked(text: string, words: string[]): string[] {
  const out: string[] = [];
  let from = 0;
  for (const [at, word] of words.map((w) => [text.indexOf(w), w] as const).filter(([at]) => at >= 0).sort((a, b) => a[0] - b[0])) {
    if (at < from) continue;
    out.push(text.slice(from, at), word);
    from = at + word.length;
  }
  return [...out, text.slice(from)];
}
