"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { adult } from "@/copy/parent";
import { get, post } from "@/lib/api";
import { child as childSchema, type Child } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button, ButtonLink, Notice, Sheet } from "../ui/ui";
import { Avatar, useKidDoor } from "./Profiles";
import { Card, day, Field, Page, Problem, TileLink } from "./ui";

const t = adult.family;
const list = z.object({ students: z.array(childSchema) });

export function Family() {
  const me = useRole("parent");
  const [adding, setAdding] = useState(false);
  const { data, error } = useQuery({ queryKey: ["students"], queryFn: () => get(list, "/students"), enabled: !!me });
  if (!me) return null;
  const kids = data?.students;
  return (
    <Page title={t.hello(me.profile.nickname)} bo="talking" says={kids?.some((k) => k.consents_active.includes("app_use") && !k.deletion_due_at) ? t.ready : undefined} signOut>
      <Problem error={error} />
      {kids?.length === 0 && (
        <Card><p>{t.empty}</p></Card>
      )}
      {kids?.map((k) => <ChildCard key={k.student_id} child={k} />)}
      {kids && <Button tone={kids.length ? "paper" : "bo"} icon="plus" onPress={() => setAdding(true)}>{t.add}</Button>}
      <Sheet title={t.add} open={adding} onClose={() => setAdding(false)}>
        <AddChild onDone={() => setAdding(false)} />
      </Sheet>
    </Page>
  );
}

function ChildCard({ child }: { child: Child }) {
  const router = useRouter();
  const door = useKidDoor(child, () => router.push("/pick/"));
  const ready = child.consents_active.includes("app_use");
  const q = `?student=${child.student_id}`;
  return (
    <Card className="flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <Avatar name={child.nickname} />
        <div className="min-w-0">
          <h2 className="text-2xl break-words">{child.nickname}</h2>
          {child.classes.length > 0 && <p className="text-ink-soft">{t.inClass(child.classes.map((c) => c.name).join(", "))}</p>}
        </div>
      </div>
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
      <div className="grid grid-cols-2 gap-3">
        <TileLink icon="report" href={`/report/${q}`}>{t.report}</TileLink>
        <TileLink icon="lock" href={`/data/${q}`}>{t.data}</TileLink>
      </div>
      {door.problem}
      {door.sheet}
    </Card>
  );
}

const c = adult.child;
const YEAR = new Date().getFullYear();
const schema = z.object({
  nickname: z.string().trim().min(1, c.needNickname).max(20, c.longNickname),
  birth_year: z.coerce.number<string>().min(YEAR - 16, c.badYear).max(YEAR - 5, c.badYear),
  relationship: z.enum(["mother", "father", "guardian", "other"]),
  real_name: z.string().trim().max(80),
  pin: z.string().regex(/^(\d{4})?$/, c.badPin),
});

function AddChild({ onDone }: { onDone: () => void }) {
  const client = useQueryClient();
  const router = useRouter();
  const [failure, setFailure] = useState<unknown>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { nickname: "", birth_year: "", relationship: "mother" as const, real_name: "", pin: "" },
  });
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={handleSubmit(async (v) => {
        setFailure(null);
        try {
          const made = await post(childSchema, "/students", { ...v, real_name: v.real_name || undefined, pin: v.pin || undefined });
          await client.invalidateQueries({ queryKey: ["students"] });
          onDone();
          router.push(`/consent/?student=${made.student_id}`);
        } catch (error) {
          setFailure(error);
        }
      })}
    >
      <Field id="kid-nickname" label={c.nickname} hint={c.nicknameHint} error={errors.nickname?.message} {...register("nickname")} />
      <Field id="kid-year" label={c.year} inputMode="numeric" maxLength={4} error={errors.birth_year?.message} {...register("birth_year")} />
      <Field id="kid-rel" label={c.relation} {...register("relationship")}>
        {Object.entries(c.relations).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </Field>
      <Field id="kid-real" label={c.realName} hint={c.realNameHint} autoComplete="off" {...register("real_name")} />
      <Field id="kid-pin" label={c.pin} hint={c.pinHint} inputMode="numeric" maxLength={4} autoComplete="off" error={errors.pin?.message} {...register("pin")} />
      <Problem error={failure} />
      <Button type="submit" isBusy={isSubmitting}>{c.save}</Button>
    </form>
  );
}
