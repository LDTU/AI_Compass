"use client";

import { useState } from "react";
import { lessons as copy } from "@/copy/lessons";
import { request } from "@/lib/api";
import { REPORT_KINDS } from "@/lib/lessons";
import { Button } from "../ui/ui";
import { Field, goTo, Problem } from "../parent/ui";
import { Area } from "./Area";

const t = copy.report;

/** Giáo viên báo chỗ hỏng cho đội làm chương trình. Chỉ gửi đi, không đổi gì ở bài. `part` 0 là cả bài. */
export function ReportProblem({ draft, part }: { draft: string; part: number }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<{ kind: string; note: string }>({ kind: REPORT_KINDS[0], note: "" });
  const [state, setState] = useState<"idle" | "busy" | "sent">("idle");
  const [failure, setFailure] = useState<unknown>(null);
  const id = `report-${part}`;

  function send() {
    setFailure(null);
    setState("busy");
    request(`/drafts/${draft}/reports`, { method: "POST", body: JSON.stringify({ part, kind: form.kind, note: form.note.trim() || null }) })
      .then(() => { setState("sent"); setOpen(false); setForm({ kind: REPORT_KINDS[0], note: "" }); })
      .catch((e) => { setFailure(e); setState("idle"); });
  }
  if (!open) {
    return (
      <div className="flex flex-col gap-1">
        {state === "sent" && <p role="status">{t.sent}</p>}
        <Button tone="quiet" size="flush" className="self-start" aria-label={t.openAt(part)} onPress={() => { setState("idle"); setOpen(true); requestAnimationFrame(() => goTo(id)); }}>{t.open}</Button>
      </div>
    );
  }
  return (
    <form noValidate aria-label={t.openAt(part)} className="flex flex-col gap-3 border-t-2 border-line pt-4" onSubmit={(e) => { e.preventDefault(); if (state !== "busy") send(); }}>
      <Field id={id} label={t.kind} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
        {REPORT_KINDS.map((k) => <option key={k} value={k}>{t.kinds[k]}</option>)}
      </Field>
      <Area id={`${id}-note`} label={t.note} hint={t.hint} max={500} rows={2} value={form.note} onChange={(note) => setForm({ ...form, note })} />
      <Problem error={failure} />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" tone="paper" size="sm" isBusy={state === "busy"}>{t.send}</Button>
        <Button tone="quiet" size="sm" onPress={() => setOpen(false)}>{t.close}</Button>
      </div>
    </form>
  );
}
