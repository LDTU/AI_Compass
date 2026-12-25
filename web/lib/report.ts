import type { NoteDisplay, Report } from "./schemas";

export type Change = { since: string; clearer: string[]; slipped: string[] };

/**
 * Khác gì lần trước con dạy cùng bài. `list` xếp buổi mới trước, như server trả. Buổi đầu hoặc không đổi gì thì null.
 * Chỉ nêu tên phần, không ra số: đây là trí nhớ cộng dồn của Bơ. Phần về “chưa học” là do con bấm “Bảo Bơ quên”, không phải dạy kém đi.
 */
export function changeSince(list: Report[], shown: Report): Change | null {
  const now = shown.content;
  const before = list.slice(list.indexOf(shown) + 1).find((r) => r.content?.concept.code === now?.concept.code);
  if (!now || !before?.content) return null;
  const wasClear = new Map(before.content.practice_signal.units.map((u) => [u.title, u.display === "bo_da_hieu"]));
  const moved = (clear: boolean, display: NoteDisplay) =>
    now.practice_signal.units.filter((u) => wasClear.get(u.title) === clear && u.display === display).map((u) => u.title);
  const [clearer, slipped] = [moved(false, "bo_da_hieu"), moved(true, "dang_mo")];
  return clearer.length || slipped.length ? { since: before.studied_at, clearer, slipped } : null;
}
