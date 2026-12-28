import { cx } from "../ui/ui";

/** Ô nhập nhiều dòng, tự cao theo chữ. */
export function Area({ id, label, hint, error, value, max, rows, onChange }: { id: string; label: string; hint?: string; error?: string; value: string; max: number; rows: number; onChange: (value: string) => void }) {
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="font-bold">{label}</label>
      {hint && <p id={`${id}-hint`} className="text-ink-soft">{hint}</p>}
      <textarea id={id} rows={rows} maxLength={max} value={value} aria-invalid={!!error} aria-describedby={described} onChange={(e) => onChange(e.target.value)} className={cx("field-sizing-content w-full rounded-field border-2 bg-white px-3 py-2", error ? "border-fix-700" : "border-line-strong")} />
      {error && <p id={`${id}-error`} className="font-semibold text-fix-700">{error}</p>}
    </div>
  );
}
