"use client";

import { useEffect, useRef, useState } from "react";
import { vi } from "@/copy/vi";
import { stopSpeaking } from "@/lib/audio";
import { MAX_MS, MIN_MS, startRecording, type Clip, type Recording } from "@/lib/recorder";
import { Icon } from "../ui/Icon";
import { cx } from "../ui/ui";

const GUARD_MS = 300; // Bơ vừa bị ngắt lời: chờ đuôi tiếng ở loa tắt hẳn rồi mới mở micro (§11.6.2)
export type PttState = "ready" | "opening" | "recording" | "too_short" | "waiting" | "bo_speaking" | "disabled";

/** Phần hình của nút, tách riêng để xem đủ 6 trạng thái trong Storybook. */
export function PttFace({ state, level = 0, progress = 0 }: { state: PttState; level?: number; progress?: number }) {
  const recording = state === "recording";
  return (
    <span className="flex flex-col items-center gap-2">
      <span className="relative grid size-ptt place-items-center">
        {recording && <span aria-hidden className="absolute inset-0 rounded-full bg-bo-600/25" style={{ transform: `scale(${1.1 + level * 0.45})` }} />}
        <svg viewBox="0 0 100 100" aria-hidden className={cx("absolute -inset-2 -rotate-90", state === "waiting" && "animate-spin-slow")}>
          {(recording || state === "waiting") && (
            <circle cx="50" cy="50" r="47" fill="none" stroke="var(--color-seed-600)" strokeWidth="5" strokeLinecap="round" pathLength="100" strokeDasharray={`${recording ? progress * 100 : 25} 100`} />
          )}
        </svg>
        <span
          className={cx(
            "grid size-ptt place-items-center rounded-full text-white transition-transform",
            state === "disabled" ? "bg-todo" : "bg-bo-600 shadow-press",
            (recording || state === "opening") && "scale-110",
            state === "waiting" && "opacity-60",
            state === "too_short" && "animate-nudge",
            state === "ready" && "ptt-ready",
          )}
        >
          <Icon name={state === "disabled" ? "lock" : "mic"} className="size-10" />
        </span>
      </span>
      <span className="font-display text-xl font-bold leading-tight">{vi.ptt[state]}</span>
    </span>
  );
}

export function PttButton({ waiting, speaking, disabled, onClip, onActive, onDenied }: {
  waiting: boolean; speaking: boolean; disabled?: boolean;
  onClip: (clip: Clip) => void; onActive: (active: boolean) => void; onDenied: () => void;
}) {
  const [phase, setPhase] = useState<"off" | "opening" | "on" | "short">("off");
  const [meter, setMeter] = useState({ level: 0, progress: 0 });
  const held = useRef(false);
  const presses = useRef(0);
  const recording = useRef<Recording | null>(null);
  const since = useRef(0);

  useEffect(() => () => { held.current = false; recording.current?.cancel(); }, []);
  const letGo = useRef(release);
  useEffect(() => { letGo.current = release; });
  useEffect(() => {
    if (phase !== "on") return;
    const timer = setInterval(() => {
      const elapsed = performance.now() - since.current;
      setMeter({ level: recording.current?.level() ?? 0, progress: Math.min(1, elapsed / MAX_MS) });
      if (elapsed >= MAX_MS) void letGo.current();
    }, 50);
    return () => clearInterval(timer);
  }, [phase]);
  useEffect(() => {
    if (phase !== "short") return;
    const timer = setTimeout(() => setPhase("off"), 1800);
    return () => clearTimeout(timer);
  }, [phase]);

  async function press() {
    if (waiting || disabled || held.current) return;
    held.current = true;
    const mine = ++presses.current;
    stopSpeaking();
    setMeter({ level: 0, progress: 0 });
    setPhase("opening");
    onActive(true);
    try {
      if (speaking) await new Promise((r) => setTimeout(r, GUARD_MS));
      if (!held.current || mine !== presses.current) return;
      const started = await startRecording();
      // Bé đã thả tay (hoặc thả rồi bấm lại) trong lúc máy còn mở micro
      if (!held.current || mine !== presses.current) return started.cancel();
      recording.current = started;
      since.current = performance.now(); // micro mở xong mới tính giờ và mới báo Bơ đang nghe, để bé không mất chữ đầu
      setPhase("on");
    } catch {
      if (mine !== presses.current) return;
      held.current = false;
      setPhase("off");
      onActive(false);
      onDenied();
    }
  }

  async function release() {
    if (!held.current) return;
    held.current = false;
    onActive(false);
    const current = recording.current;
    recording.current = null;
    if (!current || performance.now() - since.current < MIN_MS) {
      current?.cancel();
      setPhase("short");
      return;
    }
    const clip = await current.stop();
    if (clip.durationMs < MIN_MS) return setPhase("short");
    setPhase("off");
    onClip(clip);
  }

  const state: PttState = disabled ? "disabled" : waiting ? "waiting" : phase === "on" ? "recording" : phase === "opening" ? "opening" : phase === "short" ? "too_short" : speaking ? "bo_speaking" : "ready";
  return (
    <button
      type="button"
      disabled={disabled}
      className="touch-none select-none rounded-card px-4 py-2 [-webkit-touch-callout:none]"
      onPointerDown={(e) => { if (e.button === 0) { e.currentTarget.setPointerCapture(e.pointerId); void press(); } }}
      onPointerUp={() => void release()}
      onPointerCancel={() => void release()}
      onContextMenu={(e) => e.preventDefault()}
      onKeyDown={(e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); void press(); } }}
      onKeyUp={(e) => { if (e.key === " " || e.key === "Enter") void release(); }}
      onBlur={() => void release()}
    >
      <PttFace state={state} {...meter} />
    </button>
  );
}
