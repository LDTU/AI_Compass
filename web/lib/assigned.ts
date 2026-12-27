import { useSyncExternalStore } from "react";

const KEY = "hta.lesson";
const never = () => () => {};

/** Link giáo viên giao bài (§3.3.3): chỉ mang mã bài, không mang dữ liệu của ai. */
export const lessonLink = (origin: string, code: string) => `${origin}/${code && `?bai=${code}`}`;

/** Mã bài trong phần `?…` của địa chỉ. Không có hoặc không đúng dạng thì null. */
export const lessonIn = (search: string): string | null =>
  /^[a-z0-9-]{1,60}$/.exec(new URLSearchParams(search).get("bai") ?? "")?.[0] ?? null;

/** Nhớ trên máy tới khi mở link của bài khác: từ lúc bấm link tới lúc con chọn bài còn phải tạo tài khoản và đồng ý. */
export function rememberLesson(search: string): void {
  const code = lessonIn(search);
  try {
    if (code) localStorage.setItem(KEY, code);
  } catch {
    // storage bị chặn: màn chọn bài vẫn như thường, tên bài đã có trong tin nhắn
  }
}

function saved(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}
export const useAssigned = () => useSyncExternalStore(never, saved, () => null);

/** Tách bài được giao khỏi các bài còn lại. Mã không có trong danh sách thì không tách gì. */
export const splitAssigned = <T extends { code: string }>(lessons: T[], code: string | null) => ({
  assigned: lessons.filter((l) => l.code === code),
  others: lessons.filter((l) => l.code !== code),
});
