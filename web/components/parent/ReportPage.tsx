"use client";

import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import * as z from "zod/mini";
import { CHALLENGE_TEXT, LEVEL_TEXT } from "@/copy/parent";
import { get } from "@/lib/api";
import { report as reportSchema, type Report } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { NoteBadge } from "../learn/Notebook";
import { MathText, Notice } from "../ui/ui";
import { Card, Field, Page, Problem } from "./ui";

const when = (iso: string) => new Date(iso).toLocaleString("vi-VN", { dateStyle: "long", timeStyle: "short" });

export function ReportPage() {
  const me = useRole("parent");
  const student = useSearchParams().get("student") ?? "";
  const [chosen, setChosen] = useState("");
  const { data, error } = useQuery({
    queryKey: ["reports", student],
    queryFn: () => get(z.object({ reports: z.array(reportSchema) }), `/students/${student}/reports`),
    enabled: !!me && !!student,
    staleTime: 0,
    // Báo cáo viết xong sau buổi học vài giây: tự hỏi lại trong khoảng một phút
    refetchInterval: ({ state }) => (state.dataUpdateCount < 20 && !state.data?.reports[0]?.content ? 3000 : false),
  });
  if (!me) return null;
  const list = data?.reports ?? [];
  const shown = list.find((r) => r.report_id === chosen) ?? list[0];
  return (
    <Page title="Báo cáo buổi học" back={{ href: "/family/", label: "Về hồ sơ gia đình" }}>
      <Problem error={error} />
      {data && !shown && <p>Chưa có báo cáo. Báo cáo xuất hiện ở đây vài giây sau khi con học xong một buổi.</p>}
      {list.length > 1 && (
        <Field id="which" label="Buổi học" value={shown?.report_id} onChange={(e) => setChosen((e.target as unknown as HTMLSelectElement).value)}>
          {list.map((r) => <option key={r.report_id} value={r.report_id}>{when(r.created_at)}{r.content && `, ${r.content.concept.name}`}</option>)}
        </Field>
      )}
      {shown && !shown.content && <p role="status">Đang viết báo cáo của buổi này…</p>}
      {shown?.content && <ReportView content={shown.content} disclaimer={shown.disclaimer} />}
    </Page>
  );
}

/** Đọc trong một phút: kết luận trước, chi tiết sau. */
export function ReportView({ content: c, disclaimer }: { content: NonNullable<Report["content"]>; disclaimer: string }) {
  const { accurate, total } = c.ai_check_skill.quiz_verification;
  return (
    <article className="flex flex-col gap-5">
      {c.safety_notice && (
        <section role="alert" className="rounded-2xl border-[3px] border-fix-700 bg-white p-5">
          <h2 className="text-xl">Bố mẹ dành thời gian cho con hôm nay nhé</h2>
          <p className="mt-1">{c.safety_notice.text}</p>
          <p className="mt-2 font-bold">{c.safety_notice.helpline}</p>
        </section>
      )}
      <Card className="flex flex-col gap-4">
        <div>
          <h2 className="text-2xl">{c.nickname} dạy Bơ bài {c.concept.name}</h2>
          <p className="text-ink-soft">Khoảng {c.duration_minutes} phút{!c.completed && ", con nghỉ giữa chừng"}</p>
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
        <p><strong>Lần sau: </strong><MathText>{c.suggested_next}</MathText></p>
      </Card>
      <Card className="flex flex-col gap-2">
        <h2 className="text-xl">Con kiểm tra lời AI thế nào</h2>
        <p>{CHALLENGE_TEXT[c.ai_check_skill.challenge] ?? CHALLENGE_TEXT.na}</p>
        {total > 0 && <p>Khi chấm bài của Bơ, con nhận xét đúng {accurate} trong {total} câu.</p>}
        {c.ai_lesson && <p className="text-ink-soft">Điều con mang về: {c.ai_lesson.text}</p>}
      </Card>
      {c.evidence_notes.length > 0 && (
        <Card className="flex flex-col gap-2">
          <h2 className="text-xl">Lời con giảng cho Bơ</h2>
          <ul className="flex flex-col gap-2">{c.evidence_notes.map((n) => <li key={n} className="border-l-4 border-bo-600 pl-3"><MathText>{n}</MathText></li>)}</ul>
        </Card>
      )}
      <Notice>{c.uncertainty_note} {disclaimer}</Notice>
    </article>
  );
}
