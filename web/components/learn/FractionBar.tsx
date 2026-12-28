"use client";

import { useState } from "react";
import { shared } from "@/copy/shared";
import { vi } from "@/copy/vi";
import { Button, cx, Frac, IconButton, MathText } from "../ui/ui";

/** Vạch chia là khe hở của lưới, không phải viền của ô: nhờ vậy mọi phần rộng đúng bằng nhau. */
export const EQUAL = "grid auto-cols-fr grid-flow-col overflow-hidden border-ink bg-ink";

/** Thanh phân số chỉ để nhìn. */
export function StaticBar({ n, d, tone = "bg-truth-600", label = shared.shaded(n, d) }: { n: number; d: number; tone?: string; label?: string }) {
  return (
    <div role="img" aria-label={label} className={cx(EQUAL, "pour h-9 w-full gap-0.5 rounded-bar border-2")}>
      {Array.from({ length: d }, (_, i) => (
        <span key={i} className={i < n ? tone : "bg-white"} />
      ))}
    </div>
  );
}

/** Các thanh dài bằng nhau, xếp thẳng hàng để so. Một hai độ dài khác nhau thì gióng mép phần tô qua mọi thanh. */
export function Bars({ list }: { list: [number, number][] }) {
  const ends = [...new Set(list.map(([n, d]) => n / d))].filter((x) => x > 0 && x < 1);
  return (
    <div className="relative flex flex-col gap-2">
      {list.map(([n, d]) => (
        <div key={`${n}/${d}`} className="grid grid-cols-[2.5rem_1fr] items-center gap-3 text-xl">
          <Frac n={n} d={d} />
          <StaticBar n={n} d={d} />
        </div>
      ))}
      {list.length > 1 && ends.length < 3 && (
        <div aria-hidden className="pointer-events-none absolute -inset-y-1 right-0 left-[3.25rem]">
          {ends.map((x) => <span key={x} className="absolute inset-y-0 -ml-px border-l-2 border-dashed border-seed-600" style={{ left: `${x * 100}%` }} />)}
        </div>
      )}
    </div>
  );
}

/** Thanh phân số bé tự chia và tô (§11.6.5). */
export function FractionBar({ parts: initial, target, lockParts, busy, onSend }: { parts: number; target?: number; lockParts?: boolean; busy?: boolean; onSend: (w: { parts: number; shaded: number }) => void }) {
  const [parts, setParts] = useState(initial);
  const [on, setOn] = useState<ReadonlySet<number>>(new Set());
  const shaded = [...on].filter((i) => i < parts).length;
  const t = vi.widget;
  /** Mỗi miếng thành hai miếng, phần đã tô vẫn là phần đã tô: bé thấy lượng bánh không đổi dù phân số đổi. */
  function cut() {
    setOn(new Set([...on].filter((i) => i < parts).flatMap((i) => [2 * i, 2 * i + 1])));
    setParts(parts * 2);
  }
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        {lockParts ? (
          <span className="font-semibold">{target ? <MathText>{t.shadeTarget(target, parts)}</MathText> : t.tapToShade}</span>
        ) : (
          <div role="group" aria-label={t.parts} className="flex items-center gap-1">
            <IconButton name="minus" label={t.less} isDisabled={parts <= 1} onPress={() => setParts(parts - 1)} className="border-2 border-line-strong bg-paper" />
            <span className="min-w-16 text-center font-semibold leading-tight">{t.count(parts)}</span>
            <IconButton name="plus" label={t.more} isDisabled={parts >= 12} onPress={() => setParts(parts + 1)} className="border-2 border-line-strong bg-paper" />
            <Button tone="paper" size="sm" aria-label={t.cutLabel} isDisabled={parts > 6} onPress={cut} className="ml-1 px-3 whitespace-nowrap">{t.cut}</Button>
          </div>
        )}
        <span aria-live="polite" className="text-2xl text-bo-600">
          <Frac n={shaded} d={parts} />
        </span>
      </div>
      {/* 11–12 phần trên máy 360 px: lấn ra lề để mỗi ô vẫn ≥ 28 px (§11.6.5) */}
      <div className={cx(EQUAL, "h-16 gap-[3px] rounded-field border-[3px]", parts > 10 && "-mx-2")}>
        {Array.from({ length: parts }, (_, i) => (
          <button
            type="button"
            key={`${parts}-${i}`} // chia lại thì vẽ mới, không chuyển màu dần: cắt đôi mà màu chạy thì trông như lượng bánh đổi
            aria-pressed={on.has(i)}
            aria-label={t.cell(i + 1, on.has(i))}
            onClick={() => setOn((s) => { const next = new Set(s); if (!next.delete(i)) next.add(i); return next; })}
            className={cx("-outline-offset-4 transition-colors", on.has(i) ? "bg-bo-600" : "bg-white")}
          />
        ))}
      </div>
      <Button icon="send" isDisabled={busy} onPress={() => onSend({ parts, shaded })} wide>
        {t.send}
      </Button>
    </div>
  );
}
