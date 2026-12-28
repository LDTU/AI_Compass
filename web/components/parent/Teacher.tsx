"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import * as z from "zod/mini";
import { lessons as uploads } from "@/copy/lessons";
import { adult } from "@/copy/parent";
import { get, post } from "@/lib/api";
import { lessonLink } from "@/lib/assigned";
import { schoolClass, topics as topicsSchema } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button, ButtonLink, Notice } from "../ui/ui";
import { ClassRadar } from "./ClassRadar";
import { Card, Field, goTo, Page, Problem } from "./ui";

const t = adult.teacher;

export function Teacher() {
  const me = useRole("teacher");
  const client = useQueryClient();
  const [name, setName] = useState("");
  const [nameProblem, setNameProblem] = useState("");
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const { data, error } = useQuery({ queryKey: ["classes"], queryFn: () => get(z.object({ classes: z.array(schoolClass) }), "/classes"), enabled: !!me });
  // Tải lỗi thì chỉ thiếu ô chọn bài, tin nhắn vẫn chép được
  const { data: content } = useQuery({ queryKey: ["topics", me?.profile.user_id], queryFn: () => get(topicsSchema, "/topics"), enabled: !!me });
  const lessons = content?.topics.flatMap((topic) => topic.concepts) ?? [];
  if (!me) return null;
  return (
    <Page title={t.title} signOut>
      <Problem error={error ?? failure} />
      {data?.classes.length === 0 && <p>{t.empty}</p>}
      {data?.classes.map((c) => (
        <Card key={c.class_id} className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-2xl">{c.name}</h2>
              <p>{t.students(c.student_count)}</p>
            </div>
            <p>{t.code} <strong className="ml-1 font-display text-3xl tracking-wider">{c.invite_code}</strong></p>
          </div>
          <Invite className={c.name} code={c.invite_code} teacher={me.profile.nickname} lessons={lessons} />
          <ClassRadar classId={c.class_id} />
        </Card>
      ))}
      <Card className="flex flex-col gap-3">
        <h2 className="text-2xl">{uploads.title}</h2>
        <p>{uploads.linkLead}</p>
        <ButtonLink tone="paper" href="/teacher/lessons/">{uploads.link}</ButtonLink>
      </Card>
      <Card>
        <form noValidate className="flex flex-col gap-4" onSubmit={(e) => {
          e.preventDefault();
          if (!name.trim()) {
            setNameProblem(t.needName);
            return goTo("class-name");
          }
          setFailure(null);
          setBusy(true);
          post(schoolClass, "/classes", { name: name.trim() })
            .then(() => { setName(""); return client.invalidateQueries({ queryKey: ["classes"] }); })
            .catch(setFailure)
            .finally(() => setBusy(false));
        }}>
          <Field id="class-name" label={t.add} hint={t.addHint} error={nameProblem} value={name} maxLength={80} onChange={(e) => { setName(e.target.value); setNameProblem(""); }} />
          <Button type="submit" isBusy={busy}>{t.create}</Button>
        </form>
      </Card>
      <p>{t.note}</p>
    </Page>
  );
}

/** Tin nhắn soạn sẵn để dán vào nhóm lớp. Luôn cho xem lại nguyên văn: giáo viên đứng tên gửi. */
function Invite({ lessons, ...about }: { className: string; code: string; teacher: string; lessons: { code: string; name: string }[] }) {
  const [lesson, setLesson] = useState("");
  const [text, setText] = useState("");
  const [copied, setCopied] = useState(false);
  async function copy() {
    const message = t.invite({ ...about, lesson: lessons.find((l) => l.code === lesson)?.name, link: lessonLink(location.origin, lesson) });
    const ok = await (navigator.clipboard?.writeText(message) ?? Promise.reject()).then(() => true, () => false);
    setCopied(ok);
    setText(message);
  }
  return (
    <>
      {lessons.length > 0 && (
        <Field id={`lesson-${about.code}`} label={t.lesson} hint={t.lessonHint} value={lesson} onChange={(e) => { setLesson(e.target.value); setText(""); }}>
          <option value="">{t.anyLesson}</option>
          {lessons.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
        </Field>
      )}
      <Button tone="paper" onPress={() => void copy()}>{t.copy}</Button>
      {text && (
        <>
          <Notice tone={copied ? "done" : "info"}>{copied ? t.copied : t.notCopied}</Notice>
          <blockquote aria-label={t.message} className="rounded-field border-2 border-line bg-paper px-4 py-3 break-words whitespace-pre-line select-all">{text}</blockquote>
        </>
      )}
    </>
  );
}
