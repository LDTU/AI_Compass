"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import * as z from "zod/mini";
import { adult, SCOPES } from "@/copy/parent";
import { get, post } from "@/lib/api";
import { consentList, type Scope } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Bo } from "../bo/Bo";
import { Button, Notice } from "../ui/ui";
import { students } from "./Family";
import { Card, day, Dock, Field, goTo, Page, Problem, toFamily } from "./ui";

const t = adult.consent;

const ORDER = Object.keys(SCOPES) as Scope[];

/** Hai bước tách rời: bố mẹ chọn từng mục, rồi đưa máy để con tự trả lời từng mục. */
export function Consent() {
  const me = useRole("parent");
  const router = useRouter();
  const client = useQueryClient();
  const query = useSearchParams();
  const student = query.get("student") ?? "";
  const wanted = query.get("class"); // tới từ nút “Cho xem tiến độ” của một lớp
  const { data, error } = useQuery({ queryKey: ["consents", student], queryFn: () => get(consentList, `/consents?student_id=${student}`), enabled: !!me && !!student });
  const { data: family } = useQuery({ queryKey: ["students"], queryFn: () => get(students, "/students"), enabled: !!me });
  const [chosen, setChosen] = useState<Scope[]>(wanted ? ["teacher_csv_share"] : []);
  const [classId, setClassId] = useState(wanted);
  const [step, setStep] = useState(-1); // -1: phần bố mẹ, 0..n: câu hỏi cho con
  const [agreed, setAgreed] = useState<Scope[]>([]);
  const [failure, setFailure] = useState<unknown>(null);
  const [todo, setTodo] = useState(""); // còn thiếu gì trước khi đưa máy cho con
  const [saving, setSaving] = useState(false);
  if (!me) return null;

  const active = new Set(data?.consents.filter((c) => c.policy_version === data.policy_version).map((c) => c.scope));
  // Chia sẻ là theo từng giáo viên: chỉ hỏi khi con đang ở lớp của người chưa được xem
  const joined = family?.students.find((k) => k.student_id === student)?.classes ?? [];
  const classes = joined.filter((c) => !c.shared);
  const recipient = classes.find((c) => c.class_id === classId) ?? classes[0];
  const offered = ORDER.filter((s) => (s === "teacher_csv_share" ? recipient : !active.has(s)));
  const picked = offered.filter((s) => chosen.includes(s));

  /** Nút luôn bấm được; còn thiếu gì thì nói rõ và đưa con trỏ tới đó. */
  function proceed() {
    setAgreed([]);
    setFailure(null);
    setTodo("");
    if (!active.has("app_use") && !chosen.includes("app_use")) {
      setTodo(t.needUse);
      return goTo("scope-app_use");
    }
    if (!picked.length) return setTodo(t.needAny);
    setStep(0);
  }

  async function save(yes: Scope[]) {
    if (!yes.length) return router.push("/family/");
    setSaving(true);
    try {
      await post(z.unknown(), "/consents", {
        action: "grant",
        student_id: student,
        policy_version: data!.policy_version,
        scopes: yes.map((scope) => ({ scope, child_assent: { assented: true }, class_invite_code: scope === "teacher_csv_share" ? recipient!.invite_code : undefined })),
      });
      await client.invalidateQueries();
      router.push("/family/");
    } catch (e) {
      setFailure(e);
      setSaving(false);
      setStep(-1);
    }
  }

  const asking = picked[step];
  if (asking) {
    const answer = (yes: boolean) => {
      const next = yes ? [...agreed, asking] : agreed;
      setAgreed(next);
      // Con không muốn dùng thì dừng ở đây, không hỏi tiếp các mục khác
      if (step + 1 < picked.length && (yes || asking !== "app_use")) setStep(step + 1);
      else void save(asking === "app_use" && !yes ? [] : next);
    };
    return <AskKid key={asking} scope={asking} saving={saving} onAnswer={answer} />;
  }

  const leaving = data?.deletion_due_at;
  return (
    <Page title={t.title} back={toFamily}>
      <p>
        {t.lead}{" "}
        <a href="/privacy/" className="font-bold underline underline-offset-4">{t.more}</a>
      </p>
      <Problem error={error ?? failure} />
      {leaving && <Notice>{adult.deletionDue(day(leaving))} {t.noMore}</Notice>}
      {data && family && offered.length === 0 && <p>{t.allDone}</p>}
      {data && family && !leaving && offered.map((s) => {
        const on = chosen.includes(s);
        return (
          <Card key={s} chosen={on} className="flex flex-col gap-3">
            <label className="flex min-h-touch cursor-pointer items-start gap-3">
              <input id={`scope-${s}`} type="checkbox" checked={on} onChange={() => { setChosen(on ? chosen.filter((x) => x !== s) : [...chosen, s]); setTodo(""); }} className="mt-1 size-6 shrink-0 scroll-mb-44 accent-bo-600" />
              <span>
                <span className="block text-lg font-bold">{SCOPES[s].title}{SCOPES[s].required && ` ${t.required}`}</span>
                <span className="block">{SCOPES[s].body}</span>
              </span>
            </label>
            {/* Bố mẹ phải thấy tên người nhận trước khi đồng ý chia sẻ (§13.3) */}
            {s === "teacher_csv_share" && recipient && (
              <div className="pl-9">
                {classes.length > 1 ? (
                  <Field id="share-with" label={t.whichClass} value={recipient.class_id} onChange={(e) => setClassId(e.target.value)}>
                    {classes.map((c) => <option key={c.class_id} value={c.class_id}>{c.recipient_name}</option>)}
                  </Field>
                ) : <p className="font-semibold break-words">{t.recipient(recipient.recipient_name)}</p>}
              </div>
            )}
          </Card>
        );
      })}
      {family && !leaving && !joined.length && <p className="text-ink-soft">{t.noClass}</p>}
      {data && family && !leaving && offered.length > 0 && (
        <Dock>
          {todo && <Notice tone="warn">{todo}</Notice>}
          <Button onPress={proceed}>{t.submit}</Button>
        </Dock>
      )}
    </Page>
  );
}

/** Một câu hỏi cho con. Nút mở sau nửa giây: chạm đúp ở câu trước không được tính là con đồng ý câu này. */
function AskKid({ scope, saving, onAnswer }: { scope: Scope; saving: boolean; onAnswer: (yes: boolean) => void }) {
  const [ready, setReady] = useState(false);
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    title.current?.focus();
    const timer = setTimeout(() => setReady(true), 500);
    return () => clearTimeout(timer);
  }, []);
  const locked = !ready || saving;
  return (
    <main className="paper-grid grid min-h-dvh place-items-center p-5">
      <div className="flex w-full max-w-md flex-col items-center gap-5 text-center text-kid">
        <Bo mood="talking" className="h-52" />
        <h1 ref={title} tabIndex={-1} className="text-3xl outline-none">{t.askKid}</h1>
        <p className="text-bubble font-semibold">{SCOPES[scope].kid}</p>
        <p>{t.kidFree}</p>
        <Button wide isDisabled={locked} onPress={() => onAnswer(true)}>{SCOPES[scope].kidYes}</Button>
        <Button wide tone="paper" isDisabled={locked} onPress={() => onAnswer(false)}>{t.kidNo}</Button>
      </div>
    </main>
  );
}
