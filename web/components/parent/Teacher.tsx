"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import * as z from "zod/mini";
import { adult } from "@/copy/parent";
import { get, post } from "@/lib/api";
import { schoolClass } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button } from "../ui/ui";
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
  if (!me) return null;
  return (
    <Page title={t.title} signOut>
      <Problem error={error ?? failure} />
      {data?.classes.length === 0 && <p>{t.empty}</p>}
      {data?.classes.map((c) => (
        <Card key={c.class_id} className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-2xl">{c.name}</h2>
            <p>{t.students(c.student_count)}</p>
          </div>
          <p>{t.code} <strong className="ml-1 font-display text-3xl tracking-wider">{c.invite_code}</strong></p>
        </Card>
      ))}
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
          <Button type="submit" isDisabled={busy}>{t.create}</Button>
        </form>
      </Card>
      <p>{t.note}</p>
    </Page>
  );
}
