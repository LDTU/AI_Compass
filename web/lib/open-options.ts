"use client";

import { useSyncExternalStore } from "react";
import { OPEN } from "./auth";
import type { OpenOptions } from "./learn-store";

const never = () => () => {};

/** Nhớ bài đang học để mở lại đúng phiên khi tải lại trang. */
export const rememberOpen = (options: OpenOptions) => sessionStorage.setItem(OPEN, JSON.stringify(options));

export function useRememberedOpen(): OpenOptions | null {
  const saved = useSyncExternalStore(never, () => sessionStorage.getItem(OPEN), () => null);
  return saved ? JSON.parse(saved) : null;
}
