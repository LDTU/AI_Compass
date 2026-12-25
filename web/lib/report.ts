import type { Report } from "./schemas";

export type Change = { since: string; clearer: string[]; slipped: string[] };

/**
 * Khác gì lần trước con dạy cùng bài. `list` xếp buổi mới trước, như server trả. Buổi đầu hoặc không đổi gì thì null.
 * Chỉ nêu tên phần, không ra số: đây là trí nhớ cộng dồn của Bơ, con bấm “Bảo Bơ quên” cũng làm lùi.
 */
export function changeSince(list: Report[], shown: Report): Change | null {
  const now = shown.content;
  const before = list.slice(list.indexOf(shown) + 1).find((r) => r.content?.concept.code === now?.concept.code);
  if (!now || !before?.content) return null;
  const wasClear = new Map(before.content.practice_signal.units.map((u) => [u.title, u.display === "bo_da_hieu"]));
  const moved = (from: boolean) =>
    now.practice_signal.units.filter((u) => wasClear.get(u.title) === from && (u.display === "bo_da_hieu") !== from).map((u) => u.title);
  const [clearer, slipped] = [moved(false), moved(true)];
  return clearer.length || slipped.length ? { since: before.studied_at, clearer, slipped } : null;
}
