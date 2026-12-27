"use client";

import { vi } from "@/copy/vi";
import type { Note, NoteDisplay } from "@/lib/schemas";
import { Icon } from "../ui/Icon";
import { Button, cx, MathText } from "../ui/ui";

const STYLE: Record<NoteDisplay, string> = {
  chua_hoc: "bg-todo-bg text-todo",
  dang_mo: "bg-fuzzy-bg text-fuzzy",
  bo_da_hieu: "bg-done-bg text-done",
};

/** Trạng thái luôn có hình + chữ + màu, không chỉ màu. */
export function NoteBadge({ display }: { display: NoteDisplay }) {
  return (
    <span className={cx("inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-kid font-bold leading-none", STYLE[display])}>
      <svg viewBox="0 0 16 16" aria-hidden className="size-4">
        <circle cx="8" cy="8" r="6.2" fill={display === "bo_da_hieu" ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2.4" />
        {display === "dang_mo" && <path d="M8 1.800a6.200 6.200 0 0 1 0 12.400Z" fill="currentColor" />}
      </svg>
      {vi.note[display]}
    </span>
  );
}

export function Notebook({ notes, fresh, onForget, hintsFirst }: { notes: Note[]; fresh?: string; onForget?: (ku: string) => void; hintsFirst?: boolean }) {
  const t = vi.notebook;
  return (
    <ul className="flex flex-col divide-y-2 divide-dashed divide-line">
      {notes.map((n) => (
        <li key={n.ku_code} className={cx("flex flex-col gap-2 py-4 text-kid first:pt-1", n.ku_code === fresh && "-mx-3 rounded-panel bg-bo-100 px-3 first:pt-4")}>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <h3 className="min-w-0 flex-1 basis-40 text-xl">{n.title}</h3>
            <NoteBadge display={n.display} />
          </div>
          {n.quote && (
            <p className="text-ink-soft">
              {t.quote} “<MathText>{n.quote}</MathText>”
            </p>
          )}
          {n.applied && <p className="font-bold">{t.applied} <MathText>{n.applied}</MathText></p>}
          {n.display !== "bo_da_hieu" && (hintsFirst || !n.quote) && (
            <p className="flex gap-2">
              <Icon name="bulb" className="mt-0.5 size-6 text-seed-600" />
              <span>
                <MathText>{n.hint_text}</MathText>
              </span>
            </p>
          )}
          {onForget && n.display !== "chua_hoc" && (
            <Button tone="quiet" size="flush" className="self-start" onPress={() => onForget(n.ku_code)}>
              {t.forget}
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
}
