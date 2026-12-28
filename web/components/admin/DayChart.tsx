"use client";

import { useState } from "react";
import { admin as t, count, money } from "@/copy/admin";
import { GROUPS, niceTop, split, type Costs } from "@/lib/admin";
import { shortDay } from "../parent/ui";
import { cx } from "../ui/ui";

/** Cột chồng theo ngày. Rê chuột hoặc chuyển phím tới một cột thì hiện đủ số của ngày đó; bảng bên dưới có mọi số. */
export function DayChart({ days }: { days: Costs["by_day"] }) {
  const [at, setAt] = useState<number | null>(null);
  const rows = days.map((d) => { const parts = split(d.costs); return { ...d, parts, sum: parts.reduce((s, p) => s + p.vnd, 0) }; });
  const used = GROUPS.filter((g) => rows.some((r) => r.parts.find((p) => p.id === g.id)!.vnd > 0));
  if (!used.length) return <p className="text-ink-soft">{t.byDayNone}</p>;
  const top = niceTop(Math.max(...rows.map((r) => r.sum)));
  const shown = at === null ? null : rows[at];
  const every = Math.ceil(rows.length / 6);
  return (
    <div className="flex flex-col gap-3">
      <ul className="flex flex-wrap gap-x-5 gap-y-1">
        {used.map((g) => <li key={g.id} className="flex items-center gap-2"><span aria-hidden className={cx("size-3 rounded-tail", g.color)} />{t.groups[g.id]}</li>)}
      </ul>
      <div className="grid grid-cols-[auto_1fr] gap-x-2">
        <div aria-hidden className="flex h-56 flex-col justify-between text-right text-sm text-ink-soft tabular-nums">
          {[top, top / 2, 0].map((v) => <span key={v} className="-my-2.5">{money(v)}</span>)}
        </div>
        <div className="relative h-56">
          {[0, 50, 100].map((y) => <span key={y} aria-hidden className={cx("absolute inset-x-0 h-px", y === 100 ? "bg-line-strong" : "bg-line")} style={{ top: `${y}%` }} />)}
          <ol className="absolute inset-0 flex">
            {rows.map((r, i) => (
              <li key={r.date} className="h-full min-w-0 flex-1">
                <button
                  type="button"
                  aria-label={`${shortDay(r.date)}: ${money(r.sum)}`}
                  onPointerEnter={() => setAt(i)}
                  onPointerLeave={() => setAt(null)}
                  onFocus={() => setAt(i)}
                  onBlur={() => setAt(null)}
                  onClick={() => setAt(i)}
                  className={cx("flex h-full w-full flex-col-reverse items-center gap-0.5", at === i && "bg-line/50")}
                >
                  {r.parts.filter((p) => p.vnd > 0).map((p, k, all) => (
                    <span key={p.id} className={cx("w-[70%] max-w-6 shrink-0", p.color, k === all.length - 1 && "rounded-t-tail")} style={{ height: `max(2px, calc(${(p.vnd / top) * 100}% - 2px))` }} />
                  ))}
                </button>
              </li>
            ))}
          </ol>
          {shown && (
            <div aria-hidden className={cx("pointer-events-none absolute top-0 z-10 w-60 rounded-field border-2 border-line-strong bg-white p-3 shadow-press", at! < rows.length / 2 ? "right-0" : "left-0")}>
              <p className="font-bold">{shortDay(shown.date)}: {money(shown.sum)}</p>
              {shown.parts.filter((p) => p.vnd > 0).map((p) => (
                <p key={p.id} className="flex items-center gap-2 text-base"><span className={cx("h-1 w-4 rounded-full", p.color)} /><strong>{money(p.vnd)}</strong><span className="text-ink-soft">{t.groups[p.id]}</span></p>
              ))}
              <p className="text-base text-ink-soft">{t.tokensOnDay(count(shown.tokens))}</p>
            </div>
          )}
        </div>
        <ol aria-hidden className="col-start-2 mt-1 flex text-sm text-ink-soft tabular-nums">
          {rows.map((r, i) => <li key={r.date} className="relative h-5 min-w-0 flex-1">{(rows.length - 1 - i) % every === 0 && <span className="absolute left-1/2 -translate-x-1/2 whitespace-nowrap">{shortDay(r.date)}</span>}</li>)}
        </ol>
      </div>
      <details>
        <summary className="min-h-touch cursor-pointer content-center font-semibold underline underline-offset-4">{t.asTable}</summary>
        <Table head={[t.date, ...used.map((g) => t.groups[g.id]), t.total]} rows={rows.filter((r) => r.sum > 0 || r.tokens > 0).reverse().map((r) => [shortDay(r.date), ...used.map((g) => money(r.parts.find((p) => p.id === g.id)!.vnd)), money(r.sum)])} />
      </details>
    </div>
  );
}

/** Cột đầu là chữ, các cột sau là số căn phải. */
export const Table = ({ head, rows, words = 1 }: { head: string[]; rows: (string | number)[][]; words?: number }) => (
  <div tabIndex={0} role="region" aria-label={head[0]} className="overflow-x-auto">
    <table className="w-full border-collapse text-base whitespace-nowrap">
      <thead>
        <tr className="border-b-2 border-line-strong">{head.map((h, i) => <th key={h} scope="col" className={cx("px-2 py-2 font-bold first:pl-0 last:pr-0", i < words ? "text-left" : "text-right")}>{h}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((r, k) => <tr key={k} className="border-b border-line last:border-0">{r.map((v, i) => <td key={i} className={cx("px-2 py-2 first:pl-0 last:pr-0", i < words ? "text-left" : "text-right tabular-nums")}>{v}</td>)}</tr>)}
      </tbody>
    </table>
  </div>
);
