"use client";

/** Các mảnh chỉ hiện ở vài bước của buổi học, tải riêng để màn học mở nhanh. */
import { tools } from "@/copy/tools";
import { vi } from "@/copy/vi";
import type { Exam, FakeFact, Note, Session, Summary } from "@/lib/schemas";
import { Icon } from "../ui/Icon";
import { cx, fractionsIn, MathText } from "../ui/ui";
import { Bars, StaticBar } from "./FractionBar";
import { NoteBadge } from "./Notebook";

/** Điều vừa vào não Bơ và phép tính Bơ làm theo điều đó: bé tự nhìn ra hậu quả, không ai phải nói bé dạy sai.
 * Lời dạy đã nằm trong bong bóng Bơ đọc lại, nên có phép tính thì chỉ hiện phép tính. */
export function BrainFlash({ note: n }: { note: Note }) {
  const sums = n.applied ? fractionsIn(n.applied) : [];
  return (
    <section aria-label={vi.notebook.fresh} className="flex animate-rise flex-col gap-2 rounded-card border-[3px] border-bo-600 bg-white px-4 py-3 text-kid">
      <p className="flex flex-wrap items-center justify-between gap-2 font-bold text-bo-600">{vi.notebook.fresh} <NoteBadge display={n.display} /></p>
      <h2 className="sr-only">{n.title}</h2>
      {n.quote && !n.applied && <p>“<MathText inline>{n.quote}</MathText>”</p>}
      {n.applied && (
        <>
          <p className="font-bold">{vi.notebook.applied} <MathText>{n.applied}</MathText></p>
          {sums.length > 1 && <Bars list={sums} />}
        </>
      )}
    </section>
  );
}

/** Vở bài tập của Bơ (§11.5.5). Bút chấm bài màu tím của thám tử, không đỏ. Khoanh nhầm thì chỉ Bơ nói tiếp, vở không ghi dấu gì. */
export function WorkPanel({ fact, busy, onMark }: { fact: FakeFact; busy: boolean; onMark: (step: number) => void }) {
  const [t, { work, marked_step: marked }] = [tools.work, fact];
  if (!work) return null;
  return (
    <section aria-label={t.title} className="paper-grid flex flex-col gap-2 rounded-card border-[3px] border-ink p-4 text-kid">
      <h2 className="text-xl">{t.title}</h2>
      <p className="text-xl font-bold"><MathText>{work.problem}</MathText></p>
      <ol className="flex flex-col gap-2">
        {work.steps.map((step, i) => {
          const found = marked === i + 1;
          return (
            <li key={i}>
              <button
                type="button"
                disabled={busy || marked !== null}
                aria-label={found ? `${t.circled}: ${step}` : t.step(i + 1, step)}
                onClick={() => onMark(i + 1)}
                className={cx("flex min-h-touch w-full items-center gap-3 rounded-full border-[3px] px-4 py-1.5 text-left font-semibold", found ? "pop pen-circle border-detective-600 bg-detective-50" : "border-line bg-white hover:not-disabled:border-detective-600")}
              >
                <span aria-hidden className="font-display text-xl font-bold text-ink-soft">{i + 1}</span>
                <span className="flex-1"><MathText>{step}</MathText></span>
                {found && <Icon name="search" className="draw size-6 text-detective-600" />}
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/** Nấc 3 của thang cứu trợ: hai cách làm cạnh nhau, không cách nào được gợi ý là đúng. */
export function ChoicePanel({ choices, busy, onChoose }: { choices: NonNullable<Session["choices"]>; busy: boolean; onChoose: (id: "a" | "b", says: string) => void }) {
  return (
    <div role="group" aria-label={vi.learn.choose} className="flex flex-col gap-3">
      <p className="text-center font-display text-xl font-bold">{vi.learn.choose}</p>
      {choices.map((c) => (
        <button key={c.id} type="button" disabled={busy} onClick={() => onChoose(c.id, c.text)} className="flex min-h-14 flex-col gap-2 rounded-card border-[3px] border-ink bg-white px-4 py-3 text-left text-xl font-bold shadow-press active:not-disabled:translate-y-1 active:not-disabled:shadow-none disabled:opacity-60">
          <span><MathText>{c.text}</MathText></span>
        </button>
      ))}
    </div>
  );
}

/** Mưa vụn giấy lúc Bơ thi đỗ: một lần rồi hết, trình đọc màn hình bỏ qua. */
export const Party = () => (
  <div aria-hidden className="party">
    {Array.from({ length: 22 }, (_, i) => <i key={i} style={{ left: `${(i * 37) % 100}%`, animationDelay: `${(i * 53) % 600}ms` }} />)}
  </div>
);

export function LevelBadge({ level }: { level: number }) {
  const { level: label, levels } = vi.exam;
  const name = label(level, levels[level - 1] ?? levels.at(-1)!);
  return (
    <div className="flex w-full max-w-xs flex-col items-center gap-2">
      <p className="font-display text-xl font-bold">{name}</p>
      <StaticBar n={Math.min(level, levels.length)} d={levels.length} tone="bg-seed-600" label={name} />
    </div>
  );
}

/** Kết quả thi. Chưa đỗ thì là chuyện của Bơ, và lối đi tiếp nằm ngay dưới. */
export function ExamResult({ exam, quiz }: { exam: Exam; quiz: Summary["quiz"] }) {
  const t = vi.exam;
  return (
    <>
      {exam.passed && <Party />}
      <section className={cx("flex animate-rise flex-col items-center gap-3 rounded-card border-[3px] bg-white p-5 text-center text-kid", exam.passed ? "border-bo-600" : "border-detective-600")}>
        <h2 className="flex items-center gap-2 text-3xl">{exam.passed && <Icon name="star" className="stamp size-8 text-seed-600" />}{exam.passed ? t.passed : t.again}</h2>
        {quiz.total > 0 && <p className="text-xl font-semibold">{t.score(quiz.bo_correct, quiz.total)}</p>}
        {!exam.passed && <p className="text-balance">{exam.can_retake ? t.retakeLead : t.later}</p>}
        {exam.level_up && <p className="stamp font-display text-2xl font-bold text-bo-600">{t.levelUp}</p>}
        {exam.passed && <LevelBadge level={exam.bo_level} />}
      </section>
    </>
  );
}
