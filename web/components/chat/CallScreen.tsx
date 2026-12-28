"use client";

import { useEffect, useRef, useState } from "react";
import { chat } from "@/copy/chat";
import { vi } from "@/copy/vi";
import { setMuted, stopSpeaking, useTalk } from "@/lib/audio";
import { sayToBo, useChat } from "@/lib/chat";
import { hearOnce } from "@/lib/hands-free";
import { CardPage } from "../learn/TruthCard";
import { Icon } from "../ui/Icon";
import { Button, cx, focusHere, IconButton, MathText, Notice } from "../ui/ui";
import { ChatBo } from "./ChatBo";

const t = chat.call;

/** Gọi cho Bơ: micro tự mở khi Bơ nói xong, tự gửi khi bé nói xong. Mọi câu vẫn hiện chữ. */
export function CallScreen({ onHangUp, onDenied }: { onHangUp: () => void; onDenied: () => void }) {
  const { messages, busy, closed, problem } = useChat();
  const talking = useTalk((s) => s.talking);
  const muted = useTalk((s) => s.muted);
  const [resting, setResting] = useState(false);
  const [meter, setMeter] = useState({ level: 0, heard: false });
  const [read, setRead] = useState<string[]>(() => messages.map((m) => m.id)); // thẻ đã xem, gồm mọi thẻ có trước cuộc gọi

  const turn = messages.slice(messages.findLastIndex((m) => m.speaker === "kid"));
  const card = turn.find((m) => m.card && !read.includes(m.id));
  const showCard = !!card && !talking; // Bơ nói xong câu dẫn rồi thẻ mới lên
  const open = !busy && !talking && !card && !resting && !closed && !problem;

  const denied = useRef(onDenied);
  useEffect(() => { denied.current = onDenied; });
  useEffect(() => {
    if (!open) return;
    const stop = hearOnce({
      onLevel: (level, heard) => setMeter({ level, heard }),
      onClip: (clip) => void sayToBo({ clip }),
      onNobody: () => setResting(true),
      onDenied: () => denied.current(),
    });
    return () => { stop(); setMeter({ level: 0, heard: false }); };
  }, [open]);

  if (showCard) return <CardPage card={card.card!} onAck={() => setRead([...read, card.id])} />;
  const fresh = turn.filter((m) => m.speaker === "bo" && !read.includes(m.id));
  const kid = turn[0]?.speaker === "kid" && !read.includes(turn[0].id) ? turn[0].text : null;
  const status = busy ? t.thinking : talking ? t.talking : resting ? t.paused : meter.heard ? t.hearing : t.listening;
  return (
    <main className="paper-grid flex h-dvh flex-col items-center text-kid">
      <header className="flex w-full items-center justify-between px-2 pt-[max(.25rem,env(safe-area-inset-top))]">
        <span className="min-w-touch" />
        <h1 ref={focusHere} tabIndex={-1} className="text-xl outline-none">{chat.title}</h1>
        <IconButton name={muted ? "mute" : "sound"} label={muted ? vi.learn.unmute : vi.learn.mute} onPress={() => setMuted(!muted)} />
      </header>
      <div className="flex min-h-0 w-full max-w-xl flex-1 flex-col items-center gap-4 overflow-y-auto px-4 py-2">
        <button type="button" disabled={!talking} onClick={stopSpeaking} aria-label={t.interrupt} className="relative mt-auto grid shrink-0 place-items-center rounded-card">
          {open && <span aria-hidden className="absolute size-52 rounded-full bg-bo-600/20 transition-transform" style={{ transform: `scale(${1 + meter.level * 0.5})` }} />}
          <ChatBo listening={open} className="relative h-[34dvh] min-h-40 max-h-80" />
        </button>
        <p role="status" className="flex items-center gap-2 font-display text-xl font-bold">
          <Icon name={busy ? "notebook" : talking ? "sound" : "mic"} className={cx("size-6", resting && "opacity-50")} /> {status}
        </p>
        {talking && <p aria-hidden className="-mt-3 text-ink-soft">{t.interrupt}</p>}
        <div aria-live="polite" className="mb-auto flex w-full flex-col gap-3">
          {kid && <p className="text-center text-ink-soft">{t.heard} “<MathText inline>{kid}</MathText>”</p>}
          <div className="rounded-bubble bg-bo-100 px-5 py-3 text-bubble font-semibold">
            {fresh.length ? fresh.map((m) => <p key={m.id}><MathText inline>{m.text ?? ""}</MathText></p>) : t.ready}
          </div>
        </div>
      </div>
      <footer className="flex w-full max-w-xl flex-col gap-3 px-4 pt-2 pb-[max(1rem,env(safe-area-inset-bottom))]">
        {problem && <Notice tone="warn">{problem.text ?? vi.problem.offline} {problem.retry && <Button tone="quiet" size="flush" onPress={problem.retry}>{vi.problem.retry}</Button>}</Notice>}
        {closed && !talking && <Notice>{chat.limit}</Notice>}
        <div className="flex gap-3">
          {resting && <Button wide icon="mic" onPress={() => setResting(false)}>{t.resume}</Button>}
          <Button tone="paper" wide icon="hangup" onPress={onHangUp}>{t.end}</Button>
        </div>
      </footer>
    </main>
  );
}
