import type { Spoken } from "./schemas";

type Talk = { talking: boolean; current: string | null };

/**
 * Những câu đang nằm trong bong bóng của Bơ. Bơ nói nhiều câu thì bong bóng chạy theo câu đang được đọc,
 * để bé nhìn đúng câu mình nghe và Bơ không bị đẩy khỏi màn.
 *
 * `claim` là câu Bơ nói sai: chỉ hiện khi Bơ nói tới nó, sau lời báo "tới giờ làm thám tử". Hiện sớm hơn thì
 * nó nằm ngay cạnh "Bơ ghi y lời bạn nhỏ", bé tưởng mình đã dạy sai. Từ lúc đó nó đứng yên ở đầu bong bóng.
 */
export function bubble(lines: Spoken[], { talking, current }: Talk, claim: Spoken | null, onlyLast: boolean): Spoken[] {
  const at = lines.findIndex((l) => l.text === current);
  if (claim) {
    const i = at >= 0 ? at : talking ? 0 : lines.length - 1;
    const now = lines[i];
    if (!now || now.text === claim.text) return [claim];
    return lines.slice(i).some((l) => l.text === claim.text) ? [now] : [claim, now];
  }
  if (lines.length > 2 && at >= 0) return lines.slice(Math.max(0, at - 1), at + 1);
  if (lines.length > 2 && talking) return lines.slice(0, 1);
  return lines.slice(onlyLast && at < 0 ? -1 : -2);
}
