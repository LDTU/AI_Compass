"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import * as z from "zod/mini";
import { adult } from "@/copy/parent";
import { get } from "@/lib/api";
import { child as childSchema, type Child } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button, ButtonLink, Notice, Sheet } from "../ui/ui";
import { ChildForm } from "./ChildForm";
import { ChildClasses, Invitation } from "./Classes";
import { Avatar, useKidDoor } from "./Profiles";
import { Card, day, Page, Problem } from "./ui";

const t = adult.family;
export const students = z.object({ students: z.array(childSchema) });

export function Family() {
  const me = useRole("parent");
  const [adding, setAdding] = useState(false);
  const { data, error } = useQuery({ queryKey: ["students"], queryFn: () => get(students, "/students"), enabled: !!me });
  if (!me) return null;
  const kids = data?.students;
  return (
    <Page title={t.hello(me.profile.nickname)} bo="talking" says={kids?.some((k) => k.consents_active.includes("app_use") && !k.deletion_due_at) ? t.ready : undefined} signOut>
      <Problem error={error} />
      {kids && <Invitation kids={kids} />}
      {kids?.length === 0 && (
        <Card><p>{t.empty}</p></Card>
      )}
      {kids?.map((k) => <ChildCard key={k.student_id} child={k} />)}
      {kids && <Button tone={kids.length ? "paper" : "bo"} size={kids.length ? "sm" : "md"} icon="plus" className={kids.length ? "self-start" : undefined} onPress={() => setAdding(true)}>{t.add}</Button>}
      <Sheet title={t.add} open={adding} onClose={() => setAdding(false)}>
        <ChildForm onDone={() => setAdding(false)} />
      </Sheet>
    </Page>
  );
}

const FOOT = "inline-flex min-h-touch items-center underline underline-offset-4";

/** Việc hay làm nhất (đưa máy) là nút duy nhất tô màu; báo cáo và dữ liệu là chữ nhỏ ở chân thẻ. */
function ChildCard({ child }: { child: Child }) {
  const router = useRouter();
  const door = useKidDoor(child, () => router.push("/pick/"));
  const [editing, setEditing] = useState(false);
  const ready = child.consents_active.includes("app_use");
  const q = `?student=${child.student_id}`;
  return (
    <Card className="flex flex-col gap-4 pb-2">
      <div className="flex items-center gap-3">
        <Avatar name={child.nickname} />
        <div className="min-w-0 flex-1">
          <h2 className="text-2xl break-words">{child.nickname}</h2>
          {child.birth_year && <p className="text-ink-soft">{t.born(child.birth_year)}</p>}
        </div>
        {!child.deletion_due_at && <Button tone="quiet" size="flush" icon="edit" aria-label={t.editOf(child.nickname)} className="shrink-0" onPress={() => setEditing(true)}>{t.edit}</Button>}
      </div>
      {child.safety_notice && (
        <div role="alert" className="rounded-field border-[3px] border-fix-700 p-4">
          <p>{child.safety_notice.text}</p>
          <p className="mt-1 font-bold">{child.safety_notice.helpline}</p>
        </div>
      )}
      {child.deletion_due_at ? (
        <Notice>{adult.deletionDue(day(child.deletion_due_at))}</Notice>
      ) : ready ? (
        <Button isBusy={door.busy} onPress={door.open}>{t.handOver(child.nickname)}</Button>
      ) : (
        <>
          <p>{t.needConsent}</p>
          <ButtonLink href={`/consent/${q}`}>{t.seeConsent}</ButtonLink>
        </>
      )}
      {door.problem}
      {!child.deletion_due_at && <ChildClasses child={child} />}
      <p className="flex flex-wrap gap-x-5 border-t-2 border-line pt-1 text-base text-ink-soft">
        {ready && !child.deletion_due_at && !child.consents_active.includes("voice_stt") && <Link href={`/consent/${q}`} className={FOOT}>{t.voice}</Link>}
        <Link href={`/report/${q}`} className={FOOT}>{t.report}</Link>
        <Link href={`/data/${q}`} className={FOOT}>{t.data}</Link>
      </p>
      {door.sheet}
      <Sheet title={adult.child.editTitle(child.nickname)} open={editing} onClose={() => setEditing(false)}>
        <ChildForm child={child} onDone={() => setEditing(false)} />
      </Sheet>
    </Card>
  );
}
