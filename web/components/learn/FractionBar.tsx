"use client";

import { useState } from "react";
import { vi } from "@/copy/vi";
import { Button, cx, Frac, IconButton } from "../ui/ui";

/** Thanh phân số chỉ để nhìn. */
export function StaticBar({ n, d, tone = "bg-truth-600" }: { n: number; d: number; tone?: string }) {
  return (
    <div role="img" aria-label={vi.widget.shaded(n, d)} className="flex h-9 w-full overflow-hidden rounded-lg border-2 border-ink">
      {Array.from({ length: d }, (_, i) => (
        <span key={i} className={cx("flex-1", i > 0 && "border-l-2 border-ink", i < n ? tone : "bg-white")} />
      ))}
    </div>
  );
}

/** Thanh phân số bé tự chia và tô (§11.6.5). */
export function FractionBar({ parts: initial, lockParts, busy, onSend }: { parts: number; lockParts?: boolean; busy?: boolean; onSend: (w: { parts: number; shaded: number }) => void }) {
  const [parts, setParts] = useState(initial);
  const [on, setOn] = useState<ReadonlySet<number>>(new Set());
  const shaded = [...on].filter((i) => i < parts).length;
  const t = vi.widget;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        {lockParts ? (
          <span className="font-semibold">{t.tapToShade}</span>
        ) : (
          <div role="group" aria-label={t.parts} className="flex items-center gap-1">
            <IconButton name="minus" label={t.less} isDisabled={parts <= 1} onPress={() => setParts(parts - 1)} className="border-2 border-line-strong bg-paper" />
            <span className="min-w-24 text-center font-semibold leading-tight">{parts} phần</span>
            <IconButton name="plus" label={t.more} isDisabled={parts >= 12} onPress={() => setParts(parts + 1)} className="border-2 border-line-strong bg-paper" />
          </div>
        )}
        <span aria-live="polite" className="text-3xl text-bo-600">
          <Frac n={shaded} d={parts} />
        </span>
      </div>
      <div className="flex h-16 overflow-hidden rounded-xl border-[3px] border-ink">
        {Array.from({ length: parts }, (_, i) => (
          <button
            type="button"
            key={i}
            aria-pressed={on.has(i)}
            aria-label={t.cell(i + 1, on.has(i))}
            onClick={() => setOn((s) => { const next = new Set(s); if (!next.delete(i)) next.add(i); return next; })}
            className={cx("min-w-0 flex-1 -outline-offset-4 transition-colors", i > 0 && "border-l-[3px] border-ink", on.has(i) ? "bg-bo-600" : "bg-white")}
          />
        ))}
      </div>
      <Button icon="send" isDisabled={busy} onPress={() => onSend({ parts, shaded })} wide>
        {t.send}
      </Button>
    </div>
  );
}
