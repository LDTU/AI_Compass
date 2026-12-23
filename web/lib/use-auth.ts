"use client";

import { useRouter } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { getAuth, onAuthChange } from "./auth";
import type { Auth } from "./schemas";

/** Người đang đăng nhập đúng vai, hoặc null (và chuyển về trang đăng nhập). */
export function useRole(role: Auth["role"]): Auth | null {
  const router = useRouter();
  const auth = useSyncExternalStore(onAuthChange, getAuth, () => null);
  const mine = auth?.role === role ? auth : null;
  useEffect(() => {
    const login = () => router.replace("/login/");
    if (getAuth()?.role !== role) login();
    // Token hết hạn hoặc bấm thoát. Đổi sang vai khác (đưa máy cho con) thì nơi gọi tự chuyển trang
    return onAuthChange(() => { if (!getAuth()) login(); });
  }, [role, router]);
  return mine;
}
