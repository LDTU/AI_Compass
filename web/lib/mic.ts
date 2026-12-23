/** Quyết định dùng micro, hỏi một lần cho cả lần mở app. Từ chối rồi thì không hỏi lại. */
import { create } from "zustand";
import { inAppBrowser } from "./browser";
import { canRecord, micPermission } from "./recorder";

type Mic = { status: "unknown" | "ask" | "ok" | "off"; denied: boolean };
export const useMic = create<Mic>(() => ({ status: "unknown", denied: false }));

export async function checkMic(): Promise<void> {
  if (useMic.getState().status !== "unknown") return;
  const permission = inAppBrowser() || !canRecord() ? "prompt" : await micPermission();
  if (permission === "denied") micDenied();
  else useMic.setState({ status: permission === "granted" ? "ok" : "ask" });
}

export const micDenied = () => useMic.setState({ status: "off", denied: true });
