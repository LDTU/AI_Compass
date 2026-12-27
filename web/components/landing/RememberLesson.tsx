"use client";

import { useEffect } from "react";
import { rememberLesson } from "@/lib/assigned";

/** Phụ huynh mở link giao bài `/?bai=<mã bài>`. */
export function RememberLesson() {
  useEffect(() => rememberLesson(location.search), []);
  return null;
}
