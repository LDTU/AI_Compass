"use client";

import { cx } from "../ui/ui";

/** Hàng nút chọn một. Có đúng một lựa chọn thì chỉ hiện tên. */
export function Choose({ label, options, value, onChange }: { label: string; options: { id: string; text: string }[]; value: string; onChange: (id: string) => void }) {
  if (options.length < 2) return <h3 className="text-xl">{options[0]?.text}</h3>;
  return (
    <div role="group" aria-label={label} className="flex flex-col gap-2">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={o.id === value}
          onClick={() => onChange(o.id)}
          className={cx("min-h-touch rounded-panel border-2 px-4 py-2 text-left text-kid font-bold leading-tight", o.id === value ? "border-truth-600 bg-truth-50 text-truth-700" : "border-line-strong bg-white")}
        >
          {o.text}
        </button>
      ))}
    </div>
  );
}
