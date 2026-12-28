"use client";

import { useEffect } from "react";
import { landing as t } from "@/copy/site";
import { rememberInvite, useInvite } from "@/lib/invite";

/** Phụ huynh mở link mời `/?lop=<mã lớp>`: máy nhớ mã, tới trang gia đình thì con vào lớp bằng một nút. */
export function Invited() {
  const code = useInvite();
  useEffect(() => rememberInvite(location.search), []);
  if (!code) return null;
  return <p role="status" className="rounded-field border-l-4 border-truth-600 bg-truth-50 px-4 py-3">{t.invited(code)}</p>;
}
