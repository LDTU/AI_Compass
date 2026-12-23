"use client";

import { useSyncExternalStore } from "react";
import type { OpenOptions } from "./learn-store";

const KEY = "hta.open";
const never = () => () => {};

/** Nhớ bài đang học để mở lại đúng phiên khi tải lại trang. */
export const rememberOpen = (options: OpenOptions) => sessionStorage.setItem(KEY, JSON.stringify(options));

export function useRememberedOpen(): OpenOptions | null {
  const saved = useSyncExternalStore(never, () => sessionStorage.getItem(KEY), () => null);
  return saved ? JSON.parse(saved) : null;
}
