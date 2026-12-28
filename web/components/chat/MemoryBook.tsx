"use client";

import { useState } from "react";
import { chat } from "@/copy/chat";
import { dayOf, forget, type Memory, type MemoryNote } from "@/lib/chat";
import { Button, cx, MathText } from "../ui/ui";

const t = chat.memory;
const LOOK = {
  nho_ro: { bar: "bg-bo-600", track: "bg-bo-100", tag: "bg-done-bg text-done" },
  mang_mang: { bar: "bg-fuzzy", track: "bg-fuzzy-bg", tag: "bg-fuzzy-bg text-fuzzy" },
  quen: { bar: "bg-todo", track: "bg-line", tag: "bg-todo-bg text-todo" },
} as const;

/** Vở của Bơ: thuộc bao nhiêu, điều nào lâu chưa ôn. Điều sắp quên đứng trước. Nội dung gấp lại để bé tự nhớ trước đã. */
export function MemoryBook({ memory, busy, onQuiz }: { memory: Memory; busy: boolean; onQuiz: (note: MemoryNote) => void }) {
  if (!memory.total) return <p className="text-kid">{t.emptyBody}</p>;
  return (
    <div className="flex flex-col gap-4 text-kid">
      <div>
        <p className="font-display text-2xl font-bold leading-tight">{t.score(memory.sure, memory.total)}</p>
        <p>{t.longest(memory.longest_days)}</p>
      </div>
      <p className="text-ink-soft">{t.lead}</p>
      <ul className="flex flex-col divide-y-2 divide-dashed divide-line">
        {memory.notes.map((n) => <Entry key={n.id} note={n} busy={busy} onQuiz={() => onQuiz(n)} />)}
      </ul>
    </div>
  );
}

function Entry({ note: n, busy, onQuiz }: { note: MemoryNote; busy: boolean; onQuiz: () => void }) {
  const look = LOOK[n.level];
  const [sure, setSure] = useState(false);
  return (
    <li className="flex flex-col gap-2 py-4 first:pt-0">
      <div className="flex items-start justify-between gap-3">
        <h3 className="min-w-0 flex-1 text-xl leading-tight break-words"><MathText>{n.topic}</MathText></h3>
        <Button tone="paper" size="sm" aria-label={t.quizOf(n.topic)} className="shrink-0" isDisabled={busy} onPress={onQuiz}>{t.quiz}</Button>
      </div>
      <div className="flex items-center gap-3">
        <div role="meter" aria-label={t.strength(n.topic)} aria-valuemin={0} aria-valuemax={100} aria-valuenow={n.strength} aria-valuetext={t.level[n.level]} className={cx("h-3 flex-1 overflow-hidden rounded-full", look.track)}>
          <div className={cx("h-full rounded-full", look.bar)} style={{ width: `${n.strength}%` }} />
        </div>
        <span className={cx("shrink-0 rounded-full px-3 py-0.5 font-bold", look.tag)}>{t.level[n.level]}</span>
      </div>
      <p className="flex flex-wrap justify-between gap-x-4 text-ink-soft">
        <span>{t.days(n.days)}</span>
        <span>{t.learnedOn(dayOf(n.learned_on), n.source === "lesson")}</span>
      </p>
      <details>
        <summary className="min-h-touch cursor-pointer content-center font-semibold underline underline-offset-4">{t.peek}</summary>
        <p className="break-words"><MathText>{n.content}</MathText></p>
        <div className="flex flex-wrap items-center justify-between gap-x-4">
          {n.status === "unverified" && <span className="text-ink-soft">{t.unchecked}</span>}
          {n.source === "chat" && <Button tone="quiet" size="flush" onPress={() => (sure ? void forget(n.id) : setSure(true))}>{sure ? chat.forgetSure : chat.forget}</Button>}
        </div>
      </details>
    </li>
  );
}
