"use client";

import { useState } from "react";
import { teacher } from "@/copy/teacher";
import { Button, ButtonLink } from "../ui/ui";
import { Problem } from "../parent/ui";
import { useClasses, useEditClass } from "./classes";

const t = teacher.give;

/** Bài vừa phát hành: giao luôn cho lớp, khỏi quay lại trang lớp để tìm. */
export function GiveToClass({ lesson }: { lesson: string }) {
  const { data } = useClasses();
  const edit = useEditClass();
  const [failure, setFailure] = useState<unknown>(null);
  if (!data) return null;
  if (!data.length) return <ButtonLink tone="paper" href="/teacher/">{t.noClass}</ButtonLink>;
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-xl">{t.lead}</h2>
      {data.map((c) => c.assigned_concept_code === lesson
        ? <p key={c.class_id} role="status" className="font-semibold">{t.done(c.name)}</p>
        : <Button key={c.class_id} tone="paper" size="sm" className="self-start" onPress={() => { setFailure(null); edit(c.class_id, { assigned_concept_code: lesson }).catch(setFailure); }}>{t.to(c.name)}</Button>)}
      <Problem error={failure} />
    </section>
  );
}
