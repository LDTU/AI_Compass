"use client";

import { adult, CHALLENGE_TEXT, LEVEL_TEXT } from "@/copy/parent";
import type { Change } from "@/lib/report";
import type { Report } from "@/lib/schemas";
import { NoteBadge } from "../learn/Notebook";
import { MathText, Notice } from "../ui/ui";
import { Radar } from "./Radar";
import { Card, shortDay } from "./ui";

const t = adult.report;

/** Đọc trong một phút: kết luận trước, chi tiết sau. `when` in lại ngày học vì ô chọn buổi có thể không hiện hoặc bị tên bài dài che. */
export function ReportView({ content: c, disclaimer, when, change }: { content: NonNullable<Report["content"]>; disclaimer: string; when?: string; change?: Change | null }) {
  const { accurate, total } = c.ai_check_skill.quiz_verification;
  // Báo cáo cũ chưa có radar: vẫn hiện hai mục trước đây
  const radar = c.radar ?? [];
  const [fixed, mixUps] = radar.length ? [[], []] : [c.fixed_in_session ?? [], c.mix_ups ?? []];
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
          <p className="text-ink-soft">{t.duration(c.duration_minutes, c.completed, when)}</p>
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
        {change && <p>{t.change({ ...change, day: shortDay(change.since) })}</p>}
        {fixed.length > 0 && <p>{t.fixed(fixed)}</p>}
        {mixUps.length > 0 && (
          <div className="flex flex-col gap-2">
            <h3 className="text-lg">{t.mixUps}</h3>
            {mixUps.map((m) => (
              <div key={m.title} className="border-l-4 border-truth-600 pl-3">
                <p className="font-bold">{m.title}</p>
                <p><MathText>{m.heard ? t.heard(m.heard) : t.heardUnclear}</MathText></p>
                {m.truth && <p><MathText>{t.truth(m.truth)}</MathText></p>}
              </div>
            ))}
            <p className="text-ink-soft">{t.maybe}</p>
          </div>
        )}
        <p className="font-semibold"><MathText>{c.suggested_next}</MathText></p>
      </Card>
      {radar.length > 0 && (
        <Card className="flex flex-col gap-3">
          <h2 className="text-xl">{adult.radar.title}</h2>
          <Radar spots={radar} />
          <p className="text-ink-soft">{t.maybe}</p>
        </Card>
      )}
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
