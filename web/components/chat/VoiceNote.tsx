"use client";

import { useEffect, useRef, useState } from "react";
import { chat } from "@/copy/chat";
import { MAX_MS, MIN_MS, startRecording, type Clip, type Recording } from "@/lib/recorder";
import { Icon } from "../ui/Icon";
import { Button } from "../ui/ui";

const t = chat.voice;
const GUARD_MS = 300; // Bơ vừa bị ngắt lời: chờ đuôi tiếng ở loa tắt hẳn rồi mới mở micro (§11.6.2)

/** Thu một câu ngay trong ô nhắn tin: chạm micro để nói, chạm Gửi là xong. Đủ 15 giây thì tự gửi. */
export function VoiceNote({ onClip, onCancel, onDenied }: { onClip: (clip: Clip) => void; onCancel: () => void; onDenied: () => void }) {
  const [meter, setMeter] = useState<{ level: number; ms: number } | null>(null); // null: micro đang mở
  const recording = useRef<Recording | null>(null);
  const sent = useRef(false);
  const act = useRef({ onClip, onDenied });
  useEffect(() => { act.current = { onClip, onDenied }; });

  async function send() {
    const current = recording.current;
    if (!current || sent.current) return;
    sent.current = true;
    act.current.onClip(await current.stop());
  }
  const finish = useRef(send);
  useEffect(() => { finish.current = send; });

  useEffect(() => {
    let gone = false;
    let timer: ReturnType<typeof setInterval>;
    void (async () => {
      await new Promise((r) => setTimeout(r, GUARD_MS));
      if (gone) return;
      try {
        const started = await startRecording();
        if (gone) return started.cancel();
        recording.current = started;
        const since = performance.now();
        setMeter({ level: 0, ms: 0 });
        timer = setInterval(() => {
          const ms = performance.now() - since;
          setMeter({ level: started.level(), ms });
          if (ms >= MAX_MS - 200) void finish.current();
        }, 80);
      } catch {
        if (!gone) act.current.onDenied();
      }
    })();
    return () => {
      gone = true;
      clearInterval(timer);
      if (!sent.current) recording.current?.cancel();
      recording.current = null;
    };
  }, []);

  return (
    <div className="flex items-center gap-2">
      <Button tone="paper" size="sm" onPress={onCancel}>{t.cancel}</Button>
      <div className="relative flex min-h-14 min-w-0 flex-1 items-center gap-2 overflow-hidden rounded-card border-2 border-bo-600 bg-white px-4">
        <span aria-hidden className="absolute inset-y-0 left-0 bg-bo-100" style={{ width: `${Math.min(100, ((meter?.ms ?? 0) / MAX_MS) * 100)}%` }} />
        <span aria-hidden className="relative text-bo-600 transition-transform" style={{ transform: `scale(${1 + (meter?.level ?? 0) * 0.5})` }}><Icon name="mic" /></span>
        <p role="status" className="relative truncate font-bold">{meter ? t.listening : t.opening}</p>
      </div>
      <Button size="icon" icon="send" aria-label={t.send} isDisabled={!meter || meter.ms < MIN_MS} onPress={() => void send()} />
    </div>
  );
}
