"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { vi } from "@/copy/vi";
import { DEMO } from "@/lib/api";
import { useTalk } from "@/lib/audio";
import { inAppBrowser } from "@/lib/browser";
import { checkMic, micDenied, useMic } from "@/lib/mic";
import { canRecord, startRecording } from "@/lib/recorder";
import { sendTurn, useLearn } from "@/lib/learn-store";
import { Button, cx, IconButton, Notice, Sheet } from "../ui/ui";
import { FractionBar } from "./FractionBar";
import { PttButton } from "./PttButton";

type Mode = "voice" | "text" | "widget";
const IDLE_MS = 35_000;
const FillKey = dynamic(() => import("./DemoKeys").then((m) => m.FillKey), { ssr: false });

/**
 * `claimed`: Bơ đã nói tới câu cần bắt lỗi chưa, có rồi mới mời bé chọn đúng hay sai.
 * `tools`, `exam`: Bí kíp, Lắp thẻ và nút cho Bơ đi thi; nhường chỗ khi bé đang mở thanh phân số.
 * `held`: bé đang đọc Bí kíp hay lắp thẻ, không tính là im lặng.
 */
export function TalkControls({ onAttend, claimed, held, tools, exam }: { onAttend: (on: boolean) => void; claimed: boolean; held: boolean; tools: ReactNode; exam: ReactNode }) {
  const { session, busy, hint, lastCard, problem } = useLearn();
  const draws = session?.concept.draws ?? true; // bài ngoài phân số thì không có gì để tô
  const cardWidget = lastCard?.reinforce_widget;
  const talking = useTalk((s) => s.talking);
  const step = session?.phase_step ?? "";
  // Có vở để khoanh thì vở là chính: ô nói thu gọn cho vở có chỗ, khoanh trúng rồi mới mời tô hình
  const work = step === "CHALLENGE_ACTIVE" && !!session?.fake_fact?.work;
  const marking = work && !session?.fake_fact?.marked_step;
  const voiceAllowed = session?.input_mode === "voice_ptt";
  const mic = useMic();
  const voiceOk = voiceAllowed && mic.status !== "off";
  const [picked, setPicked] = useState<Mode | null>(null);
  const [text, setText] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const waiting = busy === "turn";

  // Gợi ý của server đổi cách trả lời mặc định; bé bấm chọn thì theo bé cho tới lượt sau
  const suggested: Mode = hint === "suggest_widget" || (step === "REINFORCE" && cardWidget) ? "widget" : hint === "suggest_typing" || !voiceOk ? "text" : "voice";
  const mode = picked ?? suggested;

  useIdleNudge(!held && !busy && !talking && !problem && text === "", () => void sendTurn({ kind: "silence" }));

  useEffect(() => {
    if (voiceAllowed) void checkMic();
  }, [voiceAllowed]);

  function go(turn: Parameters<typeof sendTurn>[0]) {
    setPicked(null);
    onAttend(false);
    void sendTurn(turn);
  }
  function submit() {
    const value = text.trim();
    if (!value || busy) return;
    setText("");
    go({ kind: "utterance", text: value });
  }
  function start(opening: string) {
    if (mic.status === "ask") useMic.setState({ status: "off" }); // Alt+1 lúc máy còn đang hỏi micro: gõ chữ luôn
    setPicked("text");
    setText(opening);
    requestAnimationFrame(() => input.current?.focus());
  }

  const t = vi.learn;
  const placeholder = step === "QUIZ_REPAIR" ? t.typeRepair : step === "REINFORCE" ? t.typeReinforce : step === "CHALLENGE_ACTIVE" ? t.typeChallenge : t.typeHere;
  const others = (["voice", "text", "widget"] as const).filter((m) => m !== mode && (m !== "voice" || voiceOk) && !((marking || !draws) && m === "widget"));
  const switcher = {
    voice: { icon: "mic", label: t.openVoice },
    text: { icon: "keyboard", label: t.openKeyboard },
    widget: { icon: "bar", label: t.openWidget },
  } as const;
  const switches = others.map((m) => (
    <IconButton key={m} name={switcher[m].icon} label={switcher[m].label} showLabel onPress={() => setPicked(m)} className="min-w-16 px-1" />
  ));

  return (
    <div className="flex flex-col gap-3">
      {DEMO && session?.is_demo && <FillKey step={step} fill={start} />}
      {voiceAllowed && mic.denied && <Notice>{vi.mic.denied}</Notice>}
      {step === "CHALLENGE_ACTIVE" && !work && mode !== "widget" && text === "" && (
        <div className={cx("flex flex-wrap justify-center gap-3", !claimed && "invisible")}>
          <Button tone="paper" size="sm" onPress={() => start(t.startRight)}>{t.sayRight}</Button>
          <Button tone="paper" size="sm" onPress={() => start(t.startWrong)}>{t.sayWrong}</Button>
        </div>
      )}
      {mode === "text" && (
        <form className="group flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); submit(); }}>
          {(step !== "CHALLENGE_ACTIVE" || text !== "") && <Symbols fractions={draws} input={input} onType={setText} />}
          <textarea
            ref={input}
            value={text}
            rows={text.length > 32 ? 2 : 1}
            maxLength={500}
            enterKeyHint="send"
            aria-label={placeholder}
            placeholder={placeholder}
            onFocus={() => onAttend(true)}
            onBlur={() => onAttend(false)}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }}
            className="min-h-14 min-w-0 flex-1 resize-none rounded-card border-2 border-line-strong bg-white px-4 py-3 text-kid placeholder:text-ink-soft"
          />
          <Button type="submit" size="icon" icon="send" aria-label={t.send} isDisabled={!!busy || !text.trim()} />
        </form>
      )}
      {mode === "widget" && (
        <FractionBar
          key={`${step}-${cardWidget?.parts}`}
          parts={(step === "REINFORCE" || step === "QUIZ_REPAIR") && cardWidget ? cardWidget.parts : (session?.opening.widget_suggest?.parts ?? 4)}
          target={step === "REINFORCE" ? cardWidget?.target_shaded : undefined}
          lockParts={step === "REINFORCE" && !!cardWidget}
          busy={!!busy}
          onSend={(widget) => go({ kind: "widget", widget })}
        />
      )}
      {mode !== "widget" && exam}
      {mode === "voice" && tools && <div className="flex justify-center gap-6">{tools}</div>}
      {mode === "voice" ? (
        <div className="grid grid-cols-[1fr_auto_1fr] items-end">
          <div className="justify-self-start">{switches[0]}</div>
          <PttButton
            waiting={waiting}
            speaking={talking}
            onActive={onAttend}
            onClip={(clip) => go({ kind: "audio", clip })}
            onDenied={micDenied}
          />
          <div className="justify-self-end">{switches[1]}</div>
        </div>
      ) : (
        <div className="flex justify-center gap-6 typing:hidden empty:hidden">{mode === "text" && tools}{switches}</div>
      )}
      <MicSheet open={voiceAllowed && mic.status === "ask"} onClose={(ok) => useMic.setState({ status: ok ? "ok" : "off" })} onDenied={micDenied} />
    </div>
  );
}

const SIGNS = [">", "<", "=", "+", "−"];

/** Bàn phím điện thoại giấu ký hiệu toán ở trang khác. Chỉ hiện lúc bé đang gõ; là chữ để ghép câu, không gợi ý bé nên nói gì. */
function Symbols({ fractions, input, onType }: { fractions: boolean; input: RefObject<HTMLTextAreaElement | null>; onType: (text: string) => void }) {
  function put(piece: string) {
    const box = input.current!;
    let [from, to] = [box.selectionStart, box.selectionEnd];
    const slash = piece === "/";
    if (slash) while (box.value[from - 1] === " ") from--;
    else while (box.value[to] === " ") to++;
    const added = slash ? piece : `${from && box.value[from - 1] !== " " ? " " : ""}${piece} `;
    if (box.value.length - (to - from) + added.length > box.maxLength) return;
    box.setRangeText(added, from, to, "end"); // sửa thẳng trong ô: con trỏ đứng đúng chỗ ngay, gõ tiếp nhanh không bị nhảy
    onType(box.value);
    box.focus();
  }
  return (
    <div role="group" aria-label={vi.learn.symbols} className="hidden w-full gap-1.5 overflow-x-auto p-0.5 group-focus-within:flex">
      {(fractions ? ["/", ...SIGNS, ...vi.learn.terms] : [...SIGNS, ...vi.learn.wholeTerms]).map((piece) => (
        // Giữ con trỏ ở ô gõ, không thì bàn phím ảo cụp xuống rồi bật lên sau mỗi lần chạm
        <button key={piece} type="button" onPointerDown={(e) => e.preventDefault()} onClick={() => put(piece)} className="min-h-touch min-w-touch shrink-0 rounded-field border-2 border-line-strong bg-paper px-2 text-kid font-bold active:bg-line">
          {piece}
        </button>
      ))}
    </div>
  );
}

function MicSheet({ open, onClose, onDenied }: { open: boolean; onClose: (ok: boolean) => void; onDenied: () => void }) {
  const app = open ? inAppBrowser() : null;
  const blocked = app || (open && !canRecord());
  return (
    <Sheet open={open} title={app ? vi.inApp.title : vi.mic.title} dismissable={false}>
      {blocked ? (
        <>
          {app && <p className="text-kid">{vi.inApp.body(app)}</p>}
          {app && (
            <ol className="flex list-decimal flex-col gap-1 pl-6 text-kid">
              {vi.inApp.steps.map((s) => <li key={s}>{s}</li>)}
            </ol>
          )}
          <Button icon="keyboard" onPress={() => onClose(false)}>{vi.inApp.type}</Button>
        </>
      ) : (
        <>
          <p className="text-kid">{vi.mic.body}</p>
          <Button icon="mic" onPress={() => startRecording().then((r) => { r.cancel(); onClose(true); }, onDenied)}>{vi.mic.allow}</Button>
          <Button tone="quiet" onPress={() => onClose(false)}>{vi.mic.type}</Button>
        </>
      )}
    </Sheet>
  );
}

/** Bé im lặng lâu thì báo server một lượt `silence`; server quyết định gợi ý hay tạm dừng (§11.1). */
function useIdleNudge(active: boolean, nudge: () => void) {
  const latest = useRef(nudge);
  useEffect(() => { latest.current = nudge; });
  useEffect(() => {
    if (!active) return;
    let timer: ReturnType<typeof setTimeout>;
    const restart = () => {
      clearTimeout(timer);
      timer = setTimeout(() => (document.hidden ? restart() : latest.current()), IDLE_MS);
    };
    restart();
    const events = ["pointerdown", "keydown"] as const;
    events.forEach((e) => addEventListener(e, restart));
    return () => {
      clearTimeout(timer);
      events.forEach((e) => removeEventListener(e, restart));
    };
  }, [active]);
}
