"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { adult } from "@/copy/parent";
import { signIn } from "@/lib/home";
import { Button } from "../ui/ui";
import { Field, Page, Problem } from "./ui";

const t = adult.auth;
const form = z.object({
  role: z.enum(["parent", "teacher"]),
  login_id: z.string().trim().refine((v) => /.@./.test(v) || /^[\d\s+.-]{9,16}$/.test(v), t.needLoginId),
  password: z.string().min(8, t.needPassword),
  nickname: z.string().trim().min(1, t.needNickname).max(40),
  teacher_invite_code: z.string().trim(),
  remember: z.boolean(),
});
type Values = z.infer<typeof form>;

/** Vào được thì `Door` tự chuyển sang trang chính của vai đó. */
export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const [failure, setFailure] = useState<unknown>(null);
  const signup = mode === "register";
  const { register, handleSubmit, control, formState } = useForm<Values>({
    resolver: zodResolver(signup ? form : form.extend({ nickname: z.string() })),
    defaultValues: { role: "parent", login_id: "", password: "", nickname: "", teacher_invite_code: "", remember: true },
  });
  const { errors, isSubmitting } = formState;
  const role = useWatch({ control, name: "role" });
  const teacher = signup && role === "teacher";

  async function submit(v: Values) {
    setFailure(null);
    try {
      const body = signup
        ? { role: v.role, login_id: v.login_id, password: v.password, nickname: v.nickname, teacher_invite_code: teacher ? v.teacher_invite_code : undefined }
        : { grant_type: "password", login_id: v.login_id, password: v.password };
      await signIn(signup ? "/auth/register" : "/auth/login", body, v.remember);
    } catch (error) {
      setFailure(error);
    }
  }

  return (
    <Page title={signup ? t.register : t.login} bo="talking" says={signup ? t.registerLead : t.loginLead}>
      <form noValidate onSubmit={handleSubmit(submit)} className="flex flex-col gap-5">
        {signup && (
          <Field id="role" label={t.role} {...register("role")}>
            <option value="parent">{t.parent}</option>
            <option value="teacher">{t.teacher}</option>
          </Field>
        )}
        {signup && <Field id="nickname" label={t.nickname} hint={teacher ? t.nicknameTeacher : t.nicknameParent} error={errors.nickname?.message} autoComplete="nickname" {...register("nickname")} />}
        <Field id="login_id" label={t.loginId} error={errors.login_id?.message} autoComplete="username" {...register("login_id")} />
        <Field id="password" type="password" label={t.password} hint={signup ? t.passwordHint : undefined} error={errors.password?.message} autoComplete={signup ? "new-password" : "current-password"} {...register("password")} />
        {teacher && <Field id="teacher_invite_code" label={t.inviteCode} hint={t.inviteCodeHint} {...register("teacher_invite_code")} />}
        <label className="flex min-h-touch cursor-pointer items-start gap-3">
          <input type="checkbox" className="mt-0.5 size-6 shrink-0 accent-bo-600" {...register("remember")} />
          <span>
            <span className="block font-bold">{t.remember}</span>
            <span className="block text-ink-soft">{t.rememberHint}</span>
          </span>
        </label>
        <Problem error={failure} />
        <Button type="submit" isBusy={isSubmitting}>{signup ? t.register : t.login}</Button>
      </form>
      <p>
        {signup ? t.hasAccount : t.noAccount}{" "}
        <Link className="inline-block py-3 font-bold underline underline-offset-4" href={signup ? "/login/" : "/register/"}>{signup ? t.login : t.register}</Link>
      </p>
    </Page>
  );
}
