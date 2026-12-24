import { vi } from "@/copy/vi";
import type { Phase } from "@/lib/schemas";
import { cx, Frac } from "../ui/ui";
import { EQUAL } from "./FractionBar";

const PHASES = ["WARMUP", "TEACHING", "CHALLENGE", "QUIZ", "SUMMARY"] as const;

/** Tiến trình buổi học chính là một phân số: đã đi mấy phần trong 5 phần bằng nhau. Không đếm lượt. */
export function LessonBar({ state, className }: { state: Phase; className?: string }) {
  const at = PHASES.indexOf(state as (typeof PHASES)[number]);
  if (at < 0) return null;
  const name = vi.phase[PHASES[at]!];
  return (
    <div className={cx("flex items-center gap-3 px-4 pb-2", className)} role="group" aria-label={vi.lessonBar(name, at + 1)}>
      <div aria-hidden className={cx(EQUAL, "h-3.5 flex-1 gap-0.5 rounded-bar border-2")}>
        {PHASES.map((p, i) => (
          <span key={p} className={cx("transition-colors duration-500", i <= at ? "bg-seed-600" : "bg-white")} />
        ))}
      </div>
      <span aria-hidden className="flex items-center gap-1 font-display text-lg font-bold leading-none">
        <Frac n={at + 1} d={5} /> {name}
      </span>
    </div>
  );
}
