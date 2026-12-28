"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import * as z from "zod/mini";
import { adult, SCOPES } from "@/copy/parent";
import { ApiError, get, post } from "@/lib/api";
import { consentList, type Scope } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Bo } from "../bo/Bo";
import { Button, Notice } from "../ui/ui";
import { Card, day, Dock, Field, goTo, Page, Problem, toFamily } from "./ui";

const t = adult.consent;

const ORDER = Object.keys(SCOPES) as Scope[];
const lookup = z.object({ class_name: z.string(), recipient_name: z.string() });

/** Hai bước tách rời: bố mẹ chọn từng mục, rồi đưa máy để con tự trả lời từng mục. */
export function Consent() {
  const me = useRole("parent");
  const router = useRouter();
  const client = useQueryClient();
  const student = useSearchParams().get("student") ?? "";
  const { data, error } = useQuery({ queryKey: ["consents", student], queryFn: () => get(consentList, `/consents?student_id=${student}`), enabled: !!me && !!student });
  const [chosen, setChosen] = useState<Scope[]>([]);
  const [code, setCode] = useState("");
  const [recipient, setRecipient] = useState<{ code: string; name: string } | null>(null);
  const [step, setStep] = useState(-1); // -1: phần bố mẹ, 0..n: câu hỏi cho con
  const [agreed, setAgreed] = useState<Scope[]>([]);
  const [failure, setFailure] = useState<unknown>(null);
  const [codeProblem, setCodeProblem] = useState("");
  const [todo, setTodo] = useState(""); // còn thiếu gì trước khi đưa máy cho con
  const [saving, setSaving] = useState(false);
  if (!me) return null;

  const active = new Set(data?.consents.filter((c) => c.policy_version === data.policy_version).map((c) => c.scope));
  const offered = ORDER.filter((s) => !active.has(s));
  const picked = offered.filter((s) => chosen.includes(s));

  function needCode() {
    setCodeProblem(t.needCode);
    goTo("class-code");
  }
  async function find() {
    setFailure(null);
    setCodeProblem("");
    if (code.trim().length < 6) return needCode();
    try {
      const found = await get(lookup, `/classes/lookup?invite_code=${encodeURIComponent(code.trim())}`);
      setRecipient({ code: code.trim(), name: found.recipient_name });
      setTodo(t.checkRecipient(found.recipient_name));
    } catch (e) {
      setRecipient(null);
      if (e instanceof ApiError && e.code === "NOT_FOUND") setCodeProblem(t.badCode);
      else setFailure(e);
    }
  }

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
    // Bố mẹ phải thấy tên người nhận trước khi đồng ý chia sẻ (§13.3)
    if (picked.includes("teacher_csv_share") && !recipient) return void find();
    setStep(0);
  }

  async function save(yes: Scope[]) {
    if (!yes.length) return router.push("/family/");
    setSaving(true);
    try {
      if (yes.includes("teacher_csv_share")) await post(z.unknown(), "/classes/join", { student_id: student, invite_code: recipient!.code });
      await post(z.unknown(), "/consents", {
        action: "grant",
        student_id: student,
        policy_version: data!.policy_version,
        scopes: yes.map((scope) => ({ scope, child_assent: { assented: true }, class_invite_code: scope === "teacher_csv_share" ? recipient!.code : undefined })),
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
      {data && offered.length === 0 && <p>{t.allDone}</p>}
      {data && !leaving && offered.map((s) => {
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
            {s === "teacher_csv_share" && on && (
              <div className="flex flex-col gap-3 pl-9">
                <div className="flex items-end gap-3">
                  <div className="flex-1"><Field id="class-code" label={t.code} value={code} error={codeProblem} autoCapitalize="characters" onChange={(e) => { setCode(e.target.value.toUpperCase()); setRecipient(null); setCodeProblem(""); setTodo(""); }} /></div>
                  <Button tone="paper" size="sm" onPress={() => void find()}>{t.find}</Button>
                </div>
                {recipient && <p className="font-semibold">{t.recipient(recipient.name)}</p>}
              </div>
            )}
          </Card>
        );
      })}
      {data && !leaving && offered.length > 0 && (
        <Dock>
          {todo && <Notice tone={recipient && todo === t.checkRecipient(recipient.name) ? "info" : "warn"}>{todo}</Notice>}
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
