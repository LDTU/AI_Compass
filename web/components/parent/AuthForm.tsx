"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { post } from "@/lib/api";
import { setAuth } from "@/lib/auth";
import { auth } from "@/lib/schemas";
import { Button } from "../ui/ui";
import { Field, Page, Problem } from "./ui";

const form = z.object({
  role: z.enum(["parent", "teacher"]),
  login_id: z.string().trim().refine((v) => /.@./.test(v) || /^[\d\s+.-]{9,16}$/.test(v), "Nhập email hoặc số điện thoại."),
  password: z.string().min(8, "Mật khẩu cần ít nhất 8 ký tự."),
  nickname: z.string().trim().min(1, "Nhập tên muốn hiển thị.").max(40),
  teacher_invite_code: z.string().trim(),
});
type Values = z.infer<typeof form>;

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [failure, setFailure] = useState<unknown>(null);
  const signup = mode === "register";
  const { register, handleSubmit, control, formState } = useForm<Values>({
    resolver: zodResolver(signup ? form : form.extend({ nickname: z.string() })),
    defaultValues: { role: "parent", login_id: "", password: "", nickname: "", teacher_invite_code: "" },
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
      const result = await post(auth, signup ? "/auth/register" : "/auth/login", body);
      setAuth(result);
      router.push(result.role === "teacher" ? "/teacher/" : "/family/");
    } catch (error) {
      setFailure(error);
    }
  }

  return (
    <Page title={signup ? "Tạo tài khoản" : "Đăng nhập"}>
      <form noValidate onSubmit={handleSubmit(submit)} className="flex flex-col gap-5">
        {signup && (
          <Field id="role" label="Bạn là" {...register("role")}>
            <option value="parent">Bố, mẹ hoặc người giám hộ</option>
            <option value="teacher">Giáo viên</option>
          </Field>
        )}
        {signup && <Field id="nickname" label="Tên hiển thị" hint={teacher ? "Phụ huynh sẽ thấy tên này khi được hỏi chia sẻ dữ liệu, ví dụ “Cô Hoa”." : "Ví dụ “Mẹ Mun”."} error={errors.nickname?.message} autoComplete="nickname" {...register("nickname")} />}
        <Field id="login_id" label="Email hoặc số điện thoại" error={errors.login_id?.message} autoComplete="username" {...register("login_id")} />
        <Field id="password" type="password" label="Mật khẩu" hint={signup ? "Ít nhất 8 ký tự." : undefined} error={errors.password?.message} autoComplete={signup ? "new-password" : "current-password"} {...register("password")} />
        {teacher && <Field id="teacher_invite_code" label="Mã mời giáo viên" hint="Mã do đội Học Trò AI gửi." {...register("teacher_invite_code")} />}
        <Problem error={failure} />
        <Button type="submit" isDisabled={isSubmitting}>{signup ? "Tạo tài khoản" : "Đăng nhập"}</Button>
      </form>
      <p>
        {signup ? "Đã có tài khoản? " : "Chưa có tài khoản? "}
        <Link className="inline-block py-3 font-bold underline underline-offset-4" href={signup ? "/login/" : "/register/"}>{signup ? "Đăng nhập" : "Tạo tài khoản"}</Link>
      </p>
    </Page>
  );
}
