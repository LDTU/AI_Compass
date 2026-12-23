"use client";

import { vi } from "@/copy/vi";
import type { QuizItemData } from "@/lib/schemas";
import { Bo } from "../bo/Bo";
import { Icon } from "../ui/Icon";
import { Button, cx, MathText } from "../ui/ui";

/** Tờ bài của Bơ. Đáp án đúng chỉ hiện khi server đã gửi `correct_option_id`. */
export function QuizSheet({ item, total }: { item: QuizItemData; total: number }) {
  const t = vi.quiz;
  const unknown = item.verify_mode === "teach_now";
  return (
    <section aria-label={t.of(item.position, total)} className="flex flex-col gap-3 text-kid">
      <p className="flex flex-wrap justify-between gap-2 font-semibold text-ink-soft">
        <span>{t.of(item.position, total)}</span>
        {item.is_review && <span>{t.review}</span>}
      </p>
      <h2 className="font-body text-2xl font-bold leading-snug">
        <MathText>{item.question_text}</MathText>
      </h2>
      <ul className="grid gap-2 sm:grid-cols-2">
        {item.options.map((o) => {
          const chosen = !unknown && o.id === item.bo_answer.option_id;
          const right = o.id === item.correct_option_id;
          return (
            <li key={o.id} className={cx("flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1 rounded-2xl border-2 bg-white px-3 py-2", right ? "border-done bg-done-bg" : chosen ? "border-ink bg-bo-100" : "border-line")}>
              <span className="font-display text-lg font-bold text-ink-soft">{o.id}</span>
              <span className="max-w-[calc(100%-2rem)] grow text-xl font-bold"><MathText>{o.text}</MathText></span>
              {chosen && (
                <span className="flex items-center gap-1 text-base font-bold">
                  <Bo mood="proud" still className="h-9" /> {t.boChose}
                </span>
              )}
              {right && (
                <span className="flex items-center gap-1 text-base font-bold text-done">
                  <Icon name="check" className="size-5" /> {t.right}
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function JudgeButtons({ item, busy, onJudge }: { item: QuizItemData; busy: boolean; onJudge: (signal: "correct" | "wrong" | "skipped") => void }) {
  const t = vi.quiz;
  if (item.verify_mode === "teach_now")
    return (
      <Button wide isDisabled={busy} onPress={() => onJudge("skipped")}>
        {t.teachNow}
      </Button>
    );
  return (
    <div className="flex flex-col items-center gap-1">
      <div className="grid w-full grid-cols-2 gap-4">
        <Button icon="check" className="!px-2 max-sm:text-lg" isDisabled={busy} onPress={() => onJudge("correct")}>{t.boRight}</Button>
        <Button icon="search" tone="detective" className="!px-2 max-sm:text-lg" isDisabled={busy} onPress={() => onJudge("wrong")}>{t.boWrong}</Button>
      </div>
      <Button tone="quiet" isDisabled={busy} onPress={() => onJudge("skipped")}>{t.unsure}</Button>
    </div>
  );
}
