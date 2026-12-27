"use client";

/** Phím tắt sân khấu (§21). Chỉ tải ở phiên trình diễn. */
import { useEffect } from "react";
import { demoLines } from "@/copy/demo";
import { openSession, useLearn, type OpenOptions } from "@/lib/learn-store";
import { useRememberedOpen } from "@/lib/open-options";

/** So theo vị trí phím: trên Mac, Option+1 ra chữ "¡" chứ không ra "1". Đang gửi thì bỏ qua. */
function useAltKey(code: string, run: () => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey || e.code !== code) return;
      e.preventDefault();
      if (!e.repeat && !useLearn.getState().busy) run();
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  });
}

async function restart(options: OpenOptions): Promise<void> {
  useLearn.setState({ busy: "action", problem: null });
  await openSession(options).catch(() => useLearn.setState({ busy: null, problem: { message: "cantOpen", retry: () => restart(options) } }));
}

/** Alt+1: mic hỏng thì điền sẵn câu mẫu, người diễn xem lại rồi tự gửi. */
export function FillKey({ step, fill }: { step: string; fill: (line: string) => void }) {
  useAltKey("Digit1", () => fill(step === "CHALLENGE_ACTIVE" ? demoLines.catch : demoLines.teach));
  return null;
}

/** Alt+2: diễn lại từ đầu. Phiên mới mở đúng câu sai đó, nên Thẻ Sự Thật vẫn tới ở cuối lượt diễn. */
export function RestartKey() {
  const options = useRememberedOpen();
  useAltKey("Digit2", () => { if (options) void restart(options); });
  return null;
}
