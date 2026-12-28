/** Mỗi tab chỉ giữ một token. Chuyển sang hồ sơ bé thì token phụ huynh bị bỏ, nên bé không vào được trang của bố mẹ.
 * Người lớn chọn nhớ máy (`HOME`, xem device.ts) thì token được chép thêm vào localStorage để tab mới dùng tiếp. */
import { HOME } from "./device";
import { auth, type Auth } from "./schemas";

export const KEY = "hta.auth";
/** Buổi vừa học xong và bài đang mở: của riêng một hồ sơ, đổi người dùng thì bỏ. */
export const DONE = "hta.done";
export const OPEN = "hta.open";
let current: Auth | null | undefined;
const listeners = new Set<() => void>();

export function onAuthChange(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getAuth(): Auth | null {
  if (current === undefined) {
    current = null;
    try {
      const saved = JSON.parse(sessionStorage.getItem(KEY) ?? localStorage.getItem(KEY) ?? "null");
      if (saved && saved.expires_at > Date.now()) current = auth.parse(saved);
    } catch {
      // storage bị chặn hoặc dữ liệu cũ: coi như chưa đăng nhập
    }
  }
  return current;
}

export function setAuth(value: Auth | null): void {
  current = value;
  try {
    for (const box of [sessionStorage, localStorage]) {
      if (value && (box === sessionStorage || box.getItem(HOME))) box.setItem(KEY, JSON.stringify({ ...value, expires_at: Date.now() + value.expires_in * 1000 }));
      else box.removeItem(KEY);
    }
    for (const key of [DONE, OPEN]) sessionStorage.removeItem(key);
  } catch {
    // vẫn dùng được trong bộ nhớ
  }
  listeners.forEach((listener) => listener());
}
