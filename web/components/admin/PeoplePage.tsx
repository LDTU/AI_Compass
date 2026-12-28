"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { admin, money, people as t } from "@/copy/admin";
import { lessonCounts, lockState, parents, teachers, type Child, type Parent, type Teacher } from "@/lib/admin";
import { patch, post } from "@/lib/api";
import { useRole } from "@/lib/use-auth";
import { day, Field, Page, Problem, Sure } from "../parent/ui";
import { Icon } from "../ui/Icon";
import { Button, cx } from "../ui/ui";
import { Tabs } from "./Tabs";

export function TeachersPage() {
  return <People role="teacher" load={(find) => post(teachers, "/admin/people", { role: "teacher", find })} brief={teaching}>{(p) => <Teaching teacher={p} />}</People>;
}

export function FamiliesPage() {
  return <People role="parent" load={(find) => post(parents, "/admin/people", { role: "parent", find })} brief={raising}>{(p) => <Raising parent={p} />}</People>;
}

const sum = (list: number[]) => list.reduce((a, b) => a + b, 0);
const teaching = (p: Teacher) => {
  const { live, waiting } = lessonCounts(p.lessons);
  return [t.teacher.classes(p.classes.length), p.classes.length > 0 && t.teacher.students(sum(p.classes.map((c) => c.students))), live > 0 && t.teacher.lessons(live), waiting > 0 && t.teacher.waiting(waiting)];
};
const raising = (p: Parent) => [t.parent.children(p.children.length), p.children.length > 0 && t.parent.sessions(sum(p.children.map((c) => c.sessions)))];

type Account = Teacher | Parent;
function People<P extends Account>({ role, load, brief, children }: { role: "teacher" | "parent"; load: (find: string) => Promise<{ total: number; people: P[] }>; brief: (person: P) => (string | false)[]; children: (person: P) => ReactNode }) {
  const me = useRole("admin");
  const client = useQueryClient();
  const [find, setFind] = useState("");
  const { data, error, isPlaceholderData } = useQuery({ queryKey: ["people", role, find], queryFn: () => load(find), enabled: !!me, placeholderData: keepPreviousData, staleTime: 0 });
  if (!me) return null;
  const words = t[role];

  function search(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setFind(String(new FormData(e.currentTarget).get("find")).trim());
  }

  return (
    <Page title={admin.title} signOut wide>
      <Tabs at={role === "teacher" ? "teachers" : "families"} />
      <form role="search" onSubmit={search} onReset={() => setFind("")} className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1 basis-64"><Field id="find" name="find" label={t.find} hint={t.findHint} maxLength={120} autoComplete="off" /></div>
        <Button type="submit" size="sm" icon="search" className="min-h-touch">{t.go}</Button>
        {find && <button type="reset" className="min-h-touch px-2 font-semibold underline underline-offset-4">{t.clear}</button>}
      </form>
      <Problem error={error} />
      {!data && !error && <p role="status">{t.loading}</p>}
      {data && (
        <section className={cx("flex flex-col gap-3 transition-opacity", isPlaceholderData && "opacity-50")}>
          <div role="status">
            <h2 className="text-2xl">{words.count(data.total)}</h2>
            <p className="text-ink-soft">{words.lead}</p>
          </div>
          {data.people.length === 0 && <p>{find ? t.none : words.empty}</p>}
          {data.people.length < data.total && <p>{t.capped(data.people.length, data.total)}</p>}
          {data.people.length > 0 && (
            <ul className="divide-y-2 divide-line overflow-hidden rounded-panel border-2 border-line bg-white">
              {data.people.map((p) => (
                <li key={p.user_id}>
                  <Row person={p} brief={brief(p)} lockNote={words.lockNote} onChanged={() => client.invalidateQueries({ queryKey: ["people"] })}>{children(p)}</Row>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </Page>
  );
}

function Row({ person: p, brief, lockNote, onChanged, children }: { person: Account; brief: (string | false)[]; lockNote: string; onChanged: () => Promise<unknown>; children: ReactNode }) {
  const [failure, setFailure] = useState<unknown>(null);
  async function lock(locked: boolean) {
    setFailure(null);
    try {
      await patch(lockState, `/admin/people/${p.user_id}`, { locked });
      await onChanged();
    } catch (error) {
      setFailure(error);
    }
  }
  return (
    <details className="group">
      <summary className="flex cursor-pointer list-none items-center gap-3 p-4 -outline-offset-4 hover:bg-bg [&::-webkit-details-marker]:hidden">
        <span className="grid min-w-0 flex-1 gap-x-6 gap-y-1 md:grid-cols-2 md:items-center">
          <span className="min-w-0">
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <strong className="font-display text-xl break-words">{p.name}</strong>
              {p.locked && <span className="flex items-center gap-1 rounded-full bg-fuzzy-bg px-3 py-0.5 font-bold text-fuzzy"><Icon name="lock" className="size-4" />{t.locked}</span>}
            </span>
            <span className="block break-all text-ink-soft">{p.contact}</span>
          </span>
          <span className="flex flex-wrap gap-x-4">{brief.filter(Boolean).map((x) => <span key={String(x)}>{x}</span>)}</span>
        </span>
        <Icon name="back" className="size-6 shrink-0 -rotate-90 transition-transform group-open:rotate-90" />
      </summary>
      <div className="flex flex-col gap-4 border-t border-line px-4 pt-3 pb-2">
        <p className="text-ink-soft">{t.joined(day(p.joined_at))}</p>
        {children}
        <Problem error={failure} />
        <div className="flex flex-col border-t border-line pt-2">
          {p.locked ? <Button tone="quiet" size="flush" className="self-start" onPress={() => void lock(false)}>{t.unlock}</Button> : <><p className="text-ink-soft">{lockNote}</p><Sure label={t.lock} sure={t.lockSure} onPress={() => void lock(true)} /></>}
        </div>
      </div>
    </details>
  );
}

const Teaching = ({ teacher: { classes, lessons } }: { teacher: Teacher }) => {
  const { live, waiting } = lessonCounts(lessons);
  return (
    <>
      {classes.length > 0 && (
        <ul className="flex flex-col gap-1">
          {classes.map((c, i) => <li key={i} className="flex flex-wrap gap-x-4"><strong className="break-words">{c.name}</strong><span>{t.teacher.grade(c.grade)}</span><span>{t.teacher.students(c.students)}</span></li>)}
        </ul>
      )}
      <p>{live + waiting ? `${t.teacher.lessonsTitle}: ${[t.teacher.lessons(live), t.teacher.waiting(waiting)].join(", ")}` : t.teacher.noLessons}</p>
    </>
  );
};

const Raising = ({ parent: { code, month_vnd, children } }: { parent: Parent }) => (
  <>
    <p className="flex flex-wrap gap-x-4"><strong>{t.parent.code(code)}</strong><span>{t.parent.cost(money(month_vnd))}</span></p>
    {children.length > 0 && <ol className="flex flex-col gap-3">{children.map((c, i) => <Kid key={i} child={c} at={i + 1} />)}</ol>}
  </>
);

const Kid = ({ child: c, at }: { child: Child; at: number }) => (
  <li>
    <p className="flex flex-wrap gap-x-4"><strong>{t.parent.child(at)}</strong><span>{t.parent.sessions(c.sessions)}{c.last_at && `, ${t.parent.last(day(c.last_at))}`}</span></p>
    <p className="break-words text-ink-soft">{c.classes.length ? t.parent.classes(c.classes.join(", ")) : t.parent.noClass}</p>
    {!c.agreed && <p className="font-semibold text-fuzzy">{t.parent.notAgreed}</p>}
    {c.deletion_due_at && <p className="font-semibold text-fuzzy">{t.parent.deleting(day(c.deletion_due_at))}</p>}
  </li>
);
