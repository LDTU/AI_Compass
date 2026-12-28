import { useSyncExternalStore } from "react";

const KEY = "hta.class";
const listeners = new Set<() => void>();

/** Link mời vào lớp (§3.3.3): chỉ mang mã lớp, không mang dữ liệu của ai. */
export const inviteLink = (origin: string, code: string) => `${origin}/?lop=${code}`;

/** Mã lớp trong phần `?…` của địa chỉ. Không có hoặc không đúng dạng thì null. */
export const classIn = (search: string): string | null =>
  /^[A-Z0-9]{6,10}$/.exec((new URLSearchParams(search).get("lop") ?? "").toUpperCase())?.[0] ?? null;

function save(code: string | null): void {
  try {
    if (code) localStorage.setItem(KEY, code);
    else localStorage.removeItem(KEY);
  } catch {
    // storage bị chặn: phụ huynh gõ mã bằng tay, mã có sẵn trong tin nhắn
  }
  listeners.forEach((listener) => listener());
}

/** Nhớ trên máy tới lúc con vào lớp: giữa chừng phụ huynh còn phải tạo tài khoản và thêm hồ sơ con. */
export function rememberInvite(search: string): void {
  const code = classIn(search);
  if (code) save(code);
}
export const forgetInvite = () => save(null);

function saved(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}
const listen = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};
export const useInvite = () => useSyncExternalStore(listen, saved, () => null);
