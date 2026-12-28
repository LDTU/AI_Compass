"use client";

import { useState } from "react";
import { teacher } from "@/copy/teacher";
import type { SchoolClass } from "@/lib/schemas";
import { Button } from "../ui/ui";
import { Field, goTo, Problem } from "../parent/ui";

const t = teacher.form;

/** Tên và khối của lớp, dùng cho cả tạo lẫn sửa. */
export function ClassForm({ room, onSave }: { room?: SchoolClass; onSave: (v: { name: string; grade: number }) => Promise<void> }) {
  const [name, setName] = useState(room?.name ?? "");
  const [grade, setGrade] = useState(String(room?.grade ?? 4));
  const [wrong, setWrong] = useState("");
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  async function submit() {
    if (!name.trim()) {
      setWrong(t.needName);
      return goTo("class-name");
    }
    setFailure(null);
    setBusy(true);
    await onSave({ name: name.trim(), grade: Number(grade) }).catch(setFailure);
    setBusy(false);
  }
  return (
    <form noValidate className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (!busy) void submit(); }}>
      <Field id="class-name" label={t.name} hint={t.nameHint} error={wrong} value={name} maxLength={80} onChange={(e) => { setName(e.target.value); setWrong(""); }} />
      <Field id="class-grade" label={t.grade} value={grade} onChange={(e) => setGrade(e.target.value)}>
        {t.grades.map((g) => <option key={g.value} value={g.value}>{g.name}</option>)}
      </Field>
      <Problem error={failure} />
      <Button type="submit" isBusy={busy}>{room ? t.save : t.create}</Button>
    </form>
  );
}
