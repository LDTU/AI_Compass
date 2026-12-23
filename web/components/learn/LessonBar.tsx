import { vi } from "@/copy/vi";
import type { Phase } from "@/lib/schemas";
import { cx, Frac } from "../ui/ui";

const PHASES = ["WARMUP", "TEACHING", "CHALLENGE", "QUIZ", "SUMMARY"] as const;

/** Tiến trình buổi học chính là một phân số: đã đi mấy phần trong 5 phần bằng nhau. Không đếm lượt. */
export function LessonBar({ state }: { state: Phase }) {
  const at = PHASES.indexOf(state as (typeof PHASES)[number]);
  if (at < 0) return null;
  const name = vi.phase[PHASES[at]!];
  return (
    <div className="flex items-center gap-3 px-4 pb-2" role="group" aria-label={`Buổi học: ${name}, phần ${at + 1} trong 5 phần`}>
      <div aria-hidden className="flex h-3.5 flex-1 overflow-hidden rounded-md border-2 border-ink">
        {PHASES.map((p, i) => (
          <span key={p} className={cx("flex-1 transition-colors duration-500", i > 0 && "border-l-2 border-ink", i <= at ? "bg-seed-600" : "bg-white")} />
        ))}
      </div>
      <span aria-hidden className="flex items-center gap-1 font-display text-lg font-bold leading-none">
        <Frac n={at + 1} d={5} /> {name}
      </span>
    </div>
  );
}
