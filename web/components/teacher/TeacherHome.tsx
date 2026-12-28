"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { teacher as t } from "@/copy/teacher";
import { get, post } from "@/lib/api";
import { shelf } from "@/lib/lessons";
import { schoolClass } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button, ButtonLink, cx, HOVER, Sheet } from "../ui/ui";
import { Icon } from "../ui/Icon";
import { Card, Page, Problem } from "../parent/ui";
import { ClassForm } from "./ClassForm";
import { useClasses, useLessons } from "./classes";
import { Status } from "./LessonsPage";

const SHOWN = 4;

export function TeacherHome() {
  const me = useRole("teacher");
  const router = useRouter();
  const client = useQueryClient();
  const [adding, setAdding] = useState(false);
  const { data: classes, error } = useClasses(!!me);
  const { data: topics } = useLessons(!!me);
  const { data: mine } = useQuery({ queryKey: ["shelf"], queryFn: () => get(shelf, "/documents"), enabled: !!me, staleTime: 0 });
  if (!me) return null;
  const nameOf = (code: string | null) => topics?.flatMap((x) => x.concepts).find((c) => c.code === code)?.name;
  const add = () => setAdding(true);
  return (
    <Page title={t.hello(me.profile.nickname)} signOut>
      <Problem error={error} />
      {classes?.length === 0 && (
        <Card className="flex flex-col gap-4">
          <h2 className="text-2xl">{t.start.title}</h2>
          <ol className="flex flex-col gap-3">
            {t.start.steps.map(([name, body], i) => (
              <li key={name} className="flex gap-3">
                <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full border-2 border-ink font-display text-lg font-bold">{i + 1}</span>
                <span><strong className="block">{name}</strong>{body}</span>
              </li>
            ))}
          </ol>
          <Button onPress={add}>{t.start.go}</Button>
        </Card>
      )}
      {!!classes?.length && (
        <section className="flex flex-col gap-3">
          <Head title={t.classes}><Button tone="paper" size="sm" icon="plus" onPress={add}>{t.add}</Button></Head>
          <ul className="flex flex-col gap-3">
            {classes.map((c) => {
              const lesson = nameOf(c.assigned_concept_code);
              return (
                <li key={c.class_id}>
                  <RowLink href={`/teacher/class/?id=${c.class_id}`} title={c.name}>
                    <span className="block">{t.students(c.student_count)}</span>
                    <span className="block break-words text-ink-soft">{lesson ? t.assigned(lesson) : t.noneAssigned}</span>
                  </RowLink>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      {mine && (
        <section className="flex flex-col gap-3">
          <Head title={t.uploads}><ButtonLink tone="paper" size="sm" href="/teacher/lessons/">{t.upload}</ButtonLink></Head>
          {mine.drafts.length === 0 && <p>{t.noUploads}</p>}
          <ul className="flex flex-col gap-3">
            {mine.drafts.slice(0, SHOWN).map((d) => (
              <li key={d.draft_id}><RowLink href={`/teacher/lessons/?draft=${d.draft_id}`} title={d.title ?? t.untitled}><Status status={d.status} /></RowLink></li>
            ))}
          </ul>
          {(mine.drafts.length > 0 || mine.documents.length > 0) && <Link href="/teacher/lessons/" className="inline-flex min-h-touch items-center self-start font-bold underline underline-offset-4">{t.allUploads}</Link>}
        </section>
      )}
      <Sheet title={t.add} open={adding} onClose={() => setAdding(false)}>
        <ClassForm onSave={async (v) => {
          const made = await post(schoolClass, "/classes", v);
          await client.invalidateQueries({ queryKey: ["classes"] });
          router.push(`/teacher/class/?id=${made.class_id}`);
        }} />
      </Sheet>
    </Page>
  );
}

const Head = ({ title, children }: { title: string; children: ReactNode }) => (
  <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-2xl">{title}</h2>{children}</div>
);

const RowLink = ({ href, title, children }: { href: string; title: string; children: ReactNode }) => (
  <Link href={href} className={cx("flex items-center gap-3 rounded-panel border-2 border-line-strong bg-white p-4 shadow-press active:translate-y-1 active:shadow-none", HOVER)}>
    <span className="flex min-w-0 flex-1 flex-col items-start gap-1">
      <span className="font-display text-xl font-bold break-words">{title}</span>
      {children}
    </span>
    <Icon name="back" className="size-6 rotate-180" />
  </Link>
);
