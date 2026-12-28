"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { adult } from "@/copy/parent";
import { signIn } from "@/lib/home";
import { Button, cx } from "../ui/ui";
import { Field, Page, Problem } from "./ui";

const t = adult.auth;
const form = z.object({
  role: z.enum(["parent", "teacher"]),
  login_id: z.string().trim().refine((v) => /.@./.test(v) || /^[\d\s+.-]{9,16}$/.test(v), t.needLoginId),
  password: z.string().min(8, t.needPassword),
  nickname: z.string().trim().min(1, t.needNickname).max(40),
  remember: z.boolean(),
});
// Đăng nhập thì máy chủ tự đối chiếu: tài khoản quản trị dùng tên thường, không theo mẫu email hay số điện thoại
const entry = form.extend({ login_id: z.string().trim().min(1, t.needLoginId), password: z.string().min(1, t.needPasswordLogin), nickname: z.string() });
type Values = z.infer<typeof form>;

/** Vào được thì `Door` tự chuyển sang trang chính của vai đó. */
export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const [failure, setFailure] = useState<unknown>(null);
  const signup = mode === "register";
  const asked = useSearchParams().get("role"); // trang đầu có lối riêng cho giáo viên
  const { register, handleSubmit, control, formState } = useForm<Values>({
    resolver: zodResolver(signup ? form : entry),
    defaultValues: { role: asked === "teacher" ? "teacher" : "parent", login_id: "", password: "", nickname: "", remember: true },
  });
  const { errors, isSubmitting } = formState;
  const role = useWatch({ control, name: "role" });
  const teacher = signup && role === "teacher";

  async function submit(v: Values) {
    setFailure(null);
    try {
      const body = signup
        ? { role: v.role, login_id: v.login_id, password: v.password, nickname: v.nickname }
        : { grant_type: "password", login_id: v.login_id, password: v.password };
      await signIn(signup ? "/auth/register" : "/auth/login", body, v.remember);
    } catch (error) {
      setFailure(error);
    }
  }

  return (
    <Page title={signup ? t.register : t.login} bo="talking" says={!signup ? t.loginLead : teacher ? t.registerLeadTeacher : t.registerLead}>
      <form noValidate onSubmit={handleSubmit(submit)} className="flex flex-col gap-5">
        {signup && (
          <fieldset>
            <legend className="mb-1 font-bold">{t.role}</legend>
            <div className="grid grid-cols-2 gap-3">
              {([["parent", t.parent, t.parentHint], ["teacher", t.teacher, t.teacherHint]] as const).map(([value, name, hint]) => (
                <label key={value} className={cx("flex cursor-pointer items-start gap-2 rounded-panel border-2 p-3", role === value ? "border-bo-600 bg-bo-100" : "border-line-strong bg-white")}>
                  <input type="radio" value={value} className="mt-1 size-5 shrink-0 accent-bo-600" {...register("role")} />
                  <span><span className="block font-display text-lg leading-tight font-bold">{name}</span><span className="block leading-snug">{hint}</span></span>
                </label>
              ))}
            </div>
          </fieldset>
        )}
        {signup && <Field id="nickname" label={t.nickname} hint={teacher ? t.nicknameTeacher : t.nicknameParent} error={errors.nickname?.message} autoComplete="nickname" {...register("nickname")} />}
        <Field id="login_id" label={t.loginId} error={errors.login_id?.message} autoComplete="username" {...register("login_id")} />
        <Field id="password" type="password" label={t.password} hint={signup ? t.passwordHint : undefined} error={errors.password?.message} autoComplete={signup ? "new-password" : "current-password"} {...register("password")} />
        <label className="flex min-h-touch cursor-pointer items-start gap-3">
          <input type="checkbox" className="mt-0.5 size-6 shrink-0 accent-bo-600" {...register("remember")} />
          <span>
            <span className="block font-bold">{t.remember}</span>
            <span className="block text-ink-soft">{teacher ? t.rememberHintTeacher : t.rememberHint}</span>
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
