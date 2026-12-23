"use client";

import { useRouter } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { getAuth } from "./auth";
import type { Auth } from "./schemas";

const never = () => () => {};

/** Người đang đăng nhập đúng vai, hoặc null (và chuyển về trang đăng nhập). */
export function useRole(role: Auth["role"]): Auth | null {
  const router = useRouter();
  const auth = useSyncExternalStore(never, getAuth, () => null);
  const mine = auth?.role === role ? auth : null;
  useEffect(() => {
    if (getAuth()?.role !== role) router.replace("/login/");
  }, [role, router]);
  return mine;
}
