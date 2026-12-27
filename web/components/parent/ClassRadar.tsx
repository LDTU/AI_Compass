"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import * as z from "zod/mini";
import { adult } from "@/copy/parent";
import { get } from "@/lib/api";
import { Button, MathText } from "../ui/ui";
import { Problem } from "./ui";

const t = adult.classRadar;
const classRadar = z.object({
  days: z.number(),
  small_group: z.number(),
  members: z.number(),
  students: z.nullable(z.number()),
  lessons: z.array(z.object({
    code: z.string(),
    name: z.string(),
    students: z.nullable(z.number()),
    has_small_groups: z.boolean(),
    parts: z.array(z.object({ title: z.string(), students: z.number(), still_mixed: z.nullable(z.number()), heard: z.nullable(z.string()), truth: z.nullable(z.string()) })),
  })),
});
export type ClassRadarData = z.infer<typeof classRadar>;

/** Radar của lớp (§11.8.4): chỉ có số đếm, không tên, không lời của em nào. */
export function ClassRadar({ classId }: { classId: string }) {
  const [open, setOpen] = useState(false);
  const { data, error } = useQuery({ queryKey: ["radar", classId], queryFn: () => get(classRadar, `/classes/${classId}/radar`), enabled: open, staleTime: 0 });
  return (
    <div className="flex flex-col gap-3">
      <Button tone="paper" onPress={() => setOpen(!open)}>{open ? t.close : t.open}</Button>
      {open && <Problem error={error} />}
      {open && !data && !error && <p role="status">{t.loading}</p>}
      {open && data && <ClassRadarView data={data} />}
    </div>
  );
}

export function ClassRadarView({ data }: { data: ClassRadarData }) {
  if (data.students === null) return <p>{t.few(data.small_group)}</p>;
  return (
    <section aria-label={t.title} className="flex flex-col gap-4">
      <h3 className="text-xl">{t.title}</h3>
      <p>{t.lead(data.days, data.students, data.members)}</p>
      {data.lessons.map((lesson) => (
        <div key={lesson.code} className="flex flex-col gap-3 border-t-2 border-line pt-3">
          <h4 className="font-display text-lg font-bold">{lesson.students === null ? t.lessonFew(lesson.name) : t.lesson(lesson.name, lesson.students)}</h4>
          {lesson.students !== null && lesson.parts.length === 0 && <p>{t.clear}</p>}
          {lesson.parts.map((p) => (
            <div key={p.title} className="flex flex-col gap-1">
              <p className="font-bold">{p.title}</p>
              <div aria-hidden className="h-4 overflow-hidden rounded-bar border-2 border-ink bg-white">
                <div className="h-full bg-truth-600" style={{ width: `${(100 * p.students) / lesson.students!}%` }} />
              </div>
              <p>{t.part(p.students, lesson.students!)}, {t.still(p.still_mixed, data.small_group)}.</p>
              {p.heard && <p>{adult.radar.heard} <MathText>{p.heard}</MathText></p>}
              {p.truth && <p>{adult.radar.truth} <MathText>{p.truth}</MathText></p>}
            </div>
          ))}
          {lesson.has_small_groups && <p className="text-ink-soft">{t.small}</p>}
        </div>
      ))}
    </section>
  );
}
