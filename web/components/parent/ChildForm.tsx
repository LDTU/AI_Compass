"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm, type UseFormRegisterReturn } from "react-hook-form";
import { z } from "zod";
import { adult } from "@/copy/parent";
import { ApiError, patch, post } from "@/lib/api";
import { forgetInvite, useInvite } from "@/lib/invite";
import { child as childSchema, type Child } from "@/lib/schemas";
import { Button } from "../ui/ui";
import { findClass, joinClass } from "./Classes";
import { Field, Problem } from "./ui";

const c = adult.child;
const YEAR = new Date().getFullYear();
const schema = z.object({
  nickname: z.string().trim().min(1, c.needNickname).max(20, c.longNickname),
  birth_year: z.coerce.number<string>().min(YEAR - 16, c.badYear).max(YEAR - 5, c.badYear),
  relationship: z.enum(["mother", "father", "guardian", "other"]),
  real_name: z.string().trim().max(80),
  drop_name: z.boolean(),
  pin: z.string().regex(/^(\d{4})?$/, c.badPin),
  drop_pin: z.boolean(),
  class_code: z.string().trim().regex(/^([A-Za-z0-9]{6,10})?$/, adult.join.needCode),
});

/** Mục đang lưu mà không hiện lại được: gõ mới là thay, tích là bỏ, để trống là giữ. */
const secret = <K extends string>(key: K, value: string, drop: boolean) => (value ? { [key]: value } : drop ? { [key]: null } : {});

/** Thêm hồ sơ con, hoặc sửa hồ sơ `child`. */
export function ChildForm({ child, onDone }: { child?: Child; onDone: () => void }) {
  const client = useQueryClient();
  const router = useRouter();
  const invited = useInvite();
  const [failure, setFailure] = useState<unknown>(null);
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm({
    resolver: zodResolver(schema),
    defaultValues: {
      nickname: child?.nickname ?? "", birth_year: String(child?.birth_year ?? ""), relationship: child?.relationship ?? ("mother" as const),
      real_name: "", drop_name: false, pin: "", drop_pin: false, class_code: child ? "" : (invited ?? ""),
    },
  });

  async function save(v: z.output<typeof schema>) {
    const about = { nickname: v.nickname, birth_year: v.birth_year, relationship: v.relationship };
    if (child) {
      await patch(childSchema, `/students/${child.student_id}`, { ...about, ...secret("real_name", v.real_name, v.drop_name), ...secret("pin", v.pin, v.drop_pin) });
      await client.invalidateQueries({ queryKey: ["students"] });
      return onDone();
    }
    // Hỏi mã lớp trước: mã sai thì sửa ngay ở đây, chưa tạo hồ sơ nào
    if (v.class_code) await findClass(v.class_code);
    const made = await post(childSchema, "/students", { ...about, real_name: v.real_name || undefined, pin: v.pin || undefined });
    // Hồ sơ đã có rồi: vào lớp hỏng (mất mạng) thì vẫn đi tiếp, trang gia đình còn nút vào lớp
    if (v.class_code) await joinClass(made.student_id, v.class_code).then(forgetInvite, () => undefined);
    await client.invalidateQueries({ queryKey: ["students"] });
    onDone();
    router.push(`/consent/?student=${made.student_id}`);
  }

  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={handleSubmit(async (v) => {
        setFailure(null);
        try {
          await save(v);
        } catch (error) {
          if (error instanceof ApiError && error.details.field === "invite_code") setError("class_code", { message: adult.join.badCode }, { shouldFocus: true });
          else setFailure(error);
        }
      })}
    >
      <Field id="kid-nickname" label={c.nickname} hint={c.nicknameHint} error={errors.nickname?.message} {...register("nickname")} />
      <Field id="kid-year" label={c.year} inputMode="numeric" maxLength={4} error={errors.birth_year?.message} {...register("birth_year")} />
      <Field id="kid-rel" label={c.relation} {...register("relationship")}>
        {Object.entries(c.relations).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </Field>
      {!child && <Field id="kid-class" label={c.classCode} hint={c.classCodeHint} autoComplete="off" autoCapitalize="characters" error={errors.class_code?.message} {...register("class_code")} />}
      <Field id="kid-real" label={child?.has_real_name ? c.newRealName : c.realName} hint={child?.has_real_name ? c.newRealNameHint : c.realNameHint} autoComplete="off" {...register("real_name")} />
      {child?.has_real_name && <Drop label={c.dropRealName} {...register("drop_name")} />}
      <Field id="kid-pin" label={child?.has_pin ? c.newPin : c.pin} hint={child?.has_pin ? c.newPinHint : c.pinHint} inputMode="numeric" maxLength={4} autoComplete="off" error={errors.pin?.message} {...register("pin")} />
      {child?.has_pin && <Drop label={c.dropPin} {...register("drop_pin")} />}
      <Problem error={failure} />
      <Button type="submit" isBusy={isSubmitting}>{child ? c.saveEdit : c.save}</Button>
      {child && <Link href={`/data/?student=${child.student_id}`} className="inline-flex min-h-touch items-center self-start text-ink-soft underline underline-offset-4">{c.delete}</Link>}
    </form>
  );
}

const Drop = ({ label, ...input }: { label: string } & UseFormRegisterReturn) => (
  <label className="-mt-3 flex min-h-touch cursor-pointer items-center gap-3">
    <input type="checkbox" className="size-6 shrink-0 accent-bo-600" {...input} />
    {label}
  </label>
);
