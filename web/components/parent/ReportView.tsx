"use client";

import { adult, CHALLENGE_TEXT, LEVEL_TEXT } from "@/copy/parent";
import type { Report } from "@/lib/schemas";
import { NoteBadge } from "../learn/Notebook";
import { MathText, Notice } from "../ui/ui";
import { Card } from "./ui";

const t = adult.report;

/** Đọc trong một phút: kết luận trước, chi tiết sau. */
export function ReportView({ content: c, disclaimer }: { content: NonNullable<Report["content"]>; disclaimer: string }) {
  const { accurate, total } = c.ai_check_skill.quiz_verification;
  return (
    <article className="flex flex-col gap-5">
      {c.safety_notice && (
        <section role="alert" className="rounded-panel border-[3px] border-fix-700 bg-white p-5">
          <h2 className="text-xl">{t.alert}</h2>
          <p className="mt-1">{c.safety_notice.text}</p>
          <p className="mt-2 font-bold">{c.safety_notice.helpline}</p>
        </section>
      )}
      <Card className="flex flex-col gap-4">
        <div>
          <h2 className="text-2xl">{t.heading(c.nickname, c.concept.name)}</h2>
          <p className="text-ink-soft">{t.duration(c.duration_minutes, c.completed)}</p>
        </div>
        <p className="text-lg font-bold">{LEVEL_TEXT[c.practice_signal.level]}</p>
        <ul className="flex flex-col divide-y-2 divide-line">
          {c.practice_signal.units.map((u) => (
            <li key={u.title} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <span className="min-w-0 flex-1 basis-48">{u.title}</span>
              <NoteBadge display={u.display} />
            </li>
          ))}
        </ul>
        <p className="font-semibold"><MathText>{c.suggested_next}</MathText></p>
      </Card>
      <Card className="flex flex-col gap-2">
        <h2 className="text-xl">{t.aiCheck}</h2>
        <p>{CHALLENGE_TEXT[c.ai_check_skill.challenge] ?? CHALLENGE_TEXT.na}</p>
        {total > 0 && <p>{t.judged(accurate, total)}</p>}
        {c.ai_lesson && <p className="text-ink-soft">{t.lesson(c.ai_lesson.text)}</p>}
      </Card>
      {c.evidence_notes.length > 0 && (
        <Card className="flex flex-col gap-2">
          <h2 className="text-xl">{t.quotes}</h2>
          <ul className="flex flex-col gap-2">{c.evidence_notes.map((n) => <li key={n} className="border-l-4 border-bo-600 pl-3"><MathText>{n}</MathText></li>)}</ul>
        </Card>
      )}
      <Notice>{c.uncertainty_note} {disclaimer}</Notice>
    </article>
  );
}
