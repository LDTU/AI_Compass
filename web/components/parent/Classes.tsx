"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import * as z from "zod/mini";
import { adult } from "@/copy/parent";
import { ApiError, get, post, request } from "@/lib/api";
import { forgetInvite, useInvite } from "@/lib/invite";
import type { Child } from "@/lib/schemas";
import { Button, Notice, Sheet } from "../ui/ui";
import { Card, Field, goTo, Problem, Sure } from "./ui";

const t = adult.join;
const found = z.object({ class_id: z.string(), class_name: z.string(), teacher_name: z.string() });

export const findClass = (code: string) => get(found, `/classes/lookup?invite_code=${encodeURIComponent(code)}`);
export const joinClass = (student_id: string, invite_code: string) => post(z.unknown(), "/classes/join", { student_id, invite_code });

/** Con vào lớp nào, ai dạy, người đó đang thấy gì. */
export function ChildClasses({ child }: { child: Child }) {
  const client = useQueryClient();
  const [joining, setJoining] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  const f = adult.family;
  const leave = (id: string) => {
    setFailure(null);
    request(`/classes/${id}/leave`, { method: "POST", body: JSON.stringify({ student_id: child.student_id }) })
      .then(() => client.invalidateQueries()).catch(setFailure);
  };
  return (
    <div className="flex flex-col gap-2">
      {child.classes.map((c) => (
        <div key={c.class_id} className="rounded-field bg-bg px-4 pt-3 pb-1">
          <h3 className="text-lg break-words">{f.className(c.name)}</h3>
          <p>{c.shared ? f.teacherSeesProgress(c.teacher_name) : f.teacherSees(c.teacher_name)}</p>
          <p className="flex flex-wrap items-center gap-x-6">
            {!c.shared && child.consents_active.includes("app_use") && (
              <Link href={`/consent/?student=${child.student_id}&class=${c.class_id}`} className="inline-flex min-h-touch items-center font-bold underline underline-offset-4">{f.share}</Link>
            )}
            <Sure label={f.leave} sure={f.leaveSure} onPress={() => leave(c.class_id)} />
          </p>
        </div>
      ))}
      <Problem error={failure} />
      <Button tone="quiet" size="flush" icon="plus" className="self-start" onPress={() => setJoining(true)}>{t.open}</Button>
      <Sheet title={t.title(child.nickname)} open={joining} onClose={() => setJoining(false)}>
        <JoinForm child={child} onDone={() => setJoining(false)} />
      </Sheet>
    </div>
  );
}

/** Gõ mã → thấy tên lớp và giáo viên → mới cho vào. */
function JoinForm({ child, onDone }: { child: Child; onDone: () => void }) {
  const client = useQueryClient();
  const [code, setCode] = useState("");
  const [wrong, setWrong] = useState("");
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [target, setTarget] = useState<z.infer<typeof found> | null>(null);

  async function submit() {
    setFailure(null);
    setWrong("");
    if (code.trim().length < 6) {
      setWrong(t.needCode);
      return goTo("join-code");
    }
    setBusy(true);
    try {
      if (!target) setTarget(await findClass(code.trim()));
      else {
        await joinClass(child.student_id, code.trim());
        await client.invalidateQueries({ queryKey: ["students"] });
        return onDone();
      }
    } catch (e) {
      if (e instanceof ApiError && e.code === "NOT_FOUND") {
        setTarget(null);
        setWrong(t.badCode);
      } else setFailure(e);
    }
    setBusy(false);
  }
  return (
    <form noValidate className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (!busy) void submit(); }}>
      <Field id="join-code" label={t.code} hint={t.codeHint} error={wrong} value={code} maxLength={10} autoComplete="off" autoCapitalize="characters" onChange={(e) => { setCode(e.target.value.toUpperCase()); setTarget(null); setWrong(""); }} />
      {target && (
        <div role="status" className="rounded-field border-l-4 border-truth-600 bg-truth-50 px-4 py-3">
          <p className="font-display text-xl font-bold break-words">{t.found(target.class_name, target.teacher_name)}</p>
          <p>{t.check}</p>
        </div>
      )}
      <Problem error={failure} />
      <Button type="submit" isBusy={busy}>{target ? t.go(child.nickname) : t.find}</Button>
    </form>
  );
}

/** Máy còn nhớ link mời của giáo viên: con nào chưa ở lớp đó thì vào bằng một nút. */
export function Invitation({ kids }: { kids: Child[] }) {
  const code = useInvite();
  const client = useQueryClient();
  const [busy, setBusy] = useState("");
  const [failure, setFailure] = useState<unknown>(null);
  const { data, error } = useQuery({ queryKey: ["lookup", code], queryFn: () => findClass(code!), enabled: !!code, retry: false });
  if (!code) return null;
  if (error) {
    return error instanceof ApiError && error.code === "NOT_FOUND"
      ? <div><Notice tone="warn">{t.dead}</Notice><Button tone="quiet" size="flush" onPress={forgetInvite}>{t.skip}</Button></div>
      : <Problem error={error} />;
  }
  const outside = kids.filter((k) => !k.deletion_due_at && !k.classes.some((c) => c.class_id === data?.class_id));
  if (!data || (kids.length > 0 && !outside.length)) return null;

  async function join(id: string) {
    setFailure(null);
    setBusy(id);
    try {
      await joinClass(id, code!);
      await client.invalidateQueries({ queryKey: ["students"] });
      if (outside.length === 1) forgetInvite();
    } catch (e) {
      setFailure(e);
    }
    setBusy("");
  }
  return (
    <Card chosen className="flex flex-col gap-3 pb-2">
      <h2 className="text-2xl break-words">{t.invited(data.class_name, data.teacher_name)}</h2>
      <p>{outside.length ? t.check : t.addFirst}</p>
      {outside.map((k) => <Button key={k.student_id} size="sm" isBusy={busy === k.student_id} onPress={() => void join(k.student_id)}>{t.go(k.nickname)}</Button>)}
      <Problem error={failure} />
      <Button tone="quiet" size="flush" className="self-start" onPress={forgetInvite}>{t.skip}</Button>
    </Card>
  );
}
